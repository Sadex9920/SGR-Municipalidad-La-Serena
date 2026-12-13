"""
Utilidades de Seguridad Institucional y Cumplimiento Legal SGR
Ilustre Municipalidad de La Serena

Marco Legal de Referencia:
- Ley N° 19.628 y Ley N° 21.719 / Ley N° 21.855 (Protección de Datos Personales y Derechos ARCOPB)
- Ley N° 21.663 (Ley Marco de Ciberseguridad - ANCI / CSIRT Nacional)
- Ley N° 21.180 y Decreto Supremo N° 7/2023 (Transformación Digital y Norma Técnica de Seguridad)
- Ley N° 21.459 (Delitos Informáticos)
"""

import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import string
import uuid
from django.core.cache import cache
from django.core.exceptions import ValidationError


MAGIC_BYTES_MAP = {
    '.pdf': (b'%PDF-',),
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.docx': (b'PK\x03\x04', b'PK\x05\x06'),
    '.xlsx': (b'PK\x03\x04', b'PK\x05\x06'),
    '.doc': (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',),
    '.xls': (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',),
}

EXTENSIONES_EVIDENCIA = ('.jpg', '.jpeg', '.png', '.pdf', '.doc', '.docx', '.xls', '.xlsx')
EXTENSIONES_PDF = ('.pdf',)


def _validar_ip_texto(ip_raw):
    if not ip_raw:
        return None
    candidato = ip_raw.strip().strip('[]')
    if not candidato:
        return None
    try:
        return str(ipaddress.ip_address(candidato))[:45]
    except ValueError:
        return None


def obtener_ip_cliente(request):
    """
    Obtiene la dirección IP real del cliente de forma resistente a spoofing de X-Forwarded-For:
    prioriza HTTP_X_REAL_IP (sobrescrito por Nginx), luego el último salto de X-Forwarded-For
    (añadido por el proxy inverso) y finalmente REMOTE_ADDR, validando formato con ipaddress.
    """
    if not request:
        return None

    x_real_ip = _validar_ip_texto(request.META.get('HTTP_X_REAL_IP', ''))
    if x_real_ip:
        return x_real_ip

    x_forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
    if x_forwarded:
        saltos = [s.strip() for s in x_forwarded.split(',') if s.strip()]
        for salto in reversed(saltos):
            ip_val = _validar_ip_texto(salto)
            if ip_val:
                return ip_val

    return _validar_ip_texto(request.META.get('REMOTE_ADDR', ''))


def generar_codigo_numerico_seguro(digitos=6):
    """Genera un código OTP numérico criptográficamente seguro (CSPRNG)."""
    return ''.join(secrets.choice(string.digits) for _ in range(digitos))


def generar_clave_temporal_segura(longitud=12):
    """Genera una contraseña temporal criptográficamente segura con al menos mayúscula, minúscula y dígito."""
    alfabeto = string.ascii_letters + string.digits
    base = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
    ] + [secrets.choice(alfabeto) for _ in range(max(longitud - 3, 5))]
    secrets.SystemRandom().shuffle(base)
    return ''.join(base)


def comparar_codigo_seguro(codigo_a, codigo_b):
    """Compara códigos en tiempo constante para evitar ataques de temporización (timing attacks)."""
    if not codigo_a or not codigo_b:
        return False
    return hmac.compare_digest(str(codigo_a).strip(), str(codigo_b).strip())


def obtener_user_agent(request):
    """Obtiene el User-Agent del navegador truncado de forma segura."""
    if not request:
        return ''
    return (request.META.get('HTTP_USER_AGENT') or '')[:255]


def _resolver_etiqueta_actor(request, usuario=None):
    """Construye una etiqueta inequívoca del actor (incluyendo siempre al Superusuario)."""
    req_user = getattr(request, 'user', None) if request is not None else None
    if req_user is not None and getattr(req_user, 'is_authenticated', False):
        if req_user.is_superuser:
            if usuario is not None:
                return f"{usuario.nombre_completo} (Superusuario · @{req_user.username})"
            nombre_u = req_user.get_full_name().strip()
            if nombre_u:
                return f"{nombre_u} (Superusuario · @{req_user.username})"
            return f"Superusuario (@{req_user.username})"
        if usuario is not None:
            return usuario.nombre_completo
        nombre_u = req_user.get_full_name().strip()
        return nombre_u or f"@{req_user.username}"

    if usuario is not None:
        try:
            if usuario.user.is_superuser:
                return f"{usuario.nombre_completo} (Superusuario · @{usuario.user.username})"
        except Exception:
            pass
        return usuario.nombre_completo
    return 'Sistema'


def registrar_evento_auditoria(request, modulo, accion, detalle, usuario=None, nivel='INFO', actor_etiqueta=None):
    """
    Registra un evento forense inmutable en BitacoraAuditoria incluyendo actor explícito
    (incluyendo Superusuario), IP de origen, User-Agent y nivel de severidad (Ley N° 21.663 / Ley N° 21.459).
    """
    from .models import BitacoraAuditoria

    if usuario is None and request is not None and getattr(request, 'user', None) and request.user.is_authenticated:
        usuario = getattr(request.user, 'funcionario', None)

    etiqueta = (actor_etiqueta or _resolver_etiqueta_actor(request, usuario=usuario) or 'Sistema')[:160]

    return BitacoraAuditoria.objects.create(
        usuario=usuario,
        actor_etiqueta=etiqueta,
        modulo=modulo[:80],
        accion=accion[:120],
        detalle=detalle,
        ip_origen=obtener_ip_cliente(request),
        user_agent=obtener_user_agent(request),
        nivel=nivel,
    )


CAMPOS_SENSIBLES_AUDITORIA = {
    'password', 'nueva_contrasena', 'codigo_recuperacion', 'codigo_mfa',
    'tutoriales_vistos', 'last_login',
}


def _formatear_valor_auditoria(val):
    if val is None or val == '':
        return 'vacío'
    if isinstance(val, bool):
        return 'Sí' if val else 'No'
    if hasattr(val, 'strftime'):
        try:
            if hasattr(val, 'hour'):
                return val.strftime('%d/%m/%Y %H:%M')
            return val.strftime('%d/%m/%Y')
        except Exception:
            pass
    txt = str(val).strip()
    if len(txt) > 65:
        txt = txt[:62] + '...'
    return txt


def capturar_estado_objeto(obj, campos=None):
    """Captura un snapshot seguro de los valores actuales de un modelo antes de editarlo."""
    snapshot = {}
    if obj is None or obj.pk is None:
        return snapshot
    meta = obj._meta
    nombres_campos = list(campos) if campos is not None else [
        f.name for f in meta.concrete_fields
    ] + [f.name for f in meta.many_to_many]

    for nombre in nombres_campos:
        if nombre in CAMPOS_SENSIBLES_AUDITORIA:
            continue
        try:
            field = meta.get_field(nombre)
        except Exception:
            continue
        if getattr(field, 'many_to_many', False):
            try:
                vals = sorted(str(x) for x in getattr(obj, nombre).all())
                snapshot[nombre] = ', '.join(vals) if vals else 'ninguno'
            except Exception:
                snapshot[nombre] = ''
        else:
            display_fn = getattr(obj, f'get_{nombre}_display', None)
            try:
                val = display_fn() if callable(display_fn) else getattr(obj, nombre, None)
            except Exception:
                val = getattr(obj, f'{nombre}_id', None)
            snapshot[nombre] = _formatear_valor_auditoria(val)
    return snapshot


def generar_resumen_cambios(snapshot_antes, obj_despues, campos=None, clave_modificada=False):
    """Compara el snapshot previo con el objeto guardado y retorna un resumen legible de cambios."""
    snapshot_despues = capturar_estado_objeto(obj_despues, campos=campos)
    diffs = []
    for campo, val_antes in snapshot_antes.items():
        val_desp = snapshot_despues.get(campo, 'vacío')
        if val_antes != val_desp:
            diffs.append(f"{campo}: '{val_antes}' → '{val_desp}'")
    if clave_modificada:
        diffs.append("contraseña: [actualizada]")
    if not diffs:
        return "Sin cambios en valores de campos."
    return "Cambios: " + "; ".join(diffs)


MAX_INTENTOS_IP = 10
VENTANA_BLOQUEO_IP_SEG = 900  # 15 minutos


def ip_esta_bloqueada(ip):
    if not ip:
        return False
    return bool(cache.get(f'sgr_ip_lock:{ip}'))


def registrar_fallo_ip(ip):
    if not ip:
        return False
    key_cnt = f'sgr_ip_fail:{ip}'
    key_lock = f'sgr_ip_lock:{ip}'
    actual = cache.get(key_cnt, 0) + 1
    cache.set(key_cnt, actual, VENTANA_BLOQUEO_IP_SEG)
    if actual >= MAX_INTENTOS_IP:
        cache.set(key_lock, True, VENTANA_BLOQUEO_IP_SEG)
        return True
    return False


def limpiar_fallos_ip(ip):
    if not ip:
        return
    cache.delete(f'sgr_ip_fail:{ip}')
    cache.delete(f'sgr_ip_lock:{ip}')


MAX_SOLICITUDES_RECUPERACION_IP = 5
VENTANA_RECUPERACION_SEG = 900  # 15 minutos


def recuperacion_ip_excedida(ip):
    if not ip:
        return False
    return (cache.get(f'sgr_reset_req:{ip}', 0) >= MAX_SOLICITUDES_RECUPERACION_IP)


def registrar_solicitud_recuperacion_ip(ip):
    if not ip:
        return 0
    key = f'sgr_reset_req:{ip}'
    actual = cache.get(key, 0) + 1
    cache.set(key, actual, VENTANA_RECUPERACION_SEG)
    return actual


MAX_SONDEOS_BOT_IP = 3


def registrar_sondeo_bot_ip(ip):
    """Bloquea una IP por 15 minutos tras 3 sondeos a rutas de escaneo (.env, .git, wp-login, etc.)."""
    if not ip:
        return False
    key = f'sgr_bot_probe:{ip}'
    actual = cache.get(key, 0) + 1
    cache.set(key, actual, VENTANA_BLOQUEO_IP_SEG)
    if actual >= MAX_SONDEOS_BOT_IP:
        cache.set(f'sgr_ip_lock:{ip}', True, VENTANA_BLOQUEO_IP_SEG)
        return True
    return False


CLAVES_PROHIBIDAS = {
    'muni2026', 'municipalidad', 'laserena2026', '12345678', '1234567890',
    'password123', 'admin12345', 'qwerty1234', 'sgr2026!'
}


def validar_fortaleza_clave(clave):
    errores = []
    if not clave or len(clave) < 10:
        errores.append("Debe tener al menos 10 caracteres.")
    if not re.search(r'[A-ZÁÉÍÓÚÑ]', clave or ''):
        errores.append("Debe incluir al menos una letra mayúscula.")
    if not re.search(r'[a-záéíóúñ]', clave or ''):
        errores.append("Debe incluir al menos una letra minúscula.")
    if not re.search(r'\d', clave or ''):
        errores.append("Debe incluir al menos un número.")
    if not re.search(r'[^A-Za-z0-9ÁÉÍÓÚáéíóúÑñ\s]', clave or ''):
        errores.append("Debe incluir al menos un símbolo especial (ej: ! @ # $ % * _ -).")
    if (clave or '').strip().lower() in CLAVES_PROHIBIDAS:
        errores.append("No puede utilizar una contraseña genérica o de demostración.")
    return errores


def calcular_sha256_archivo(file_obj):
    if not file_obj:
        return ''
    hasher = hashlib.sha256()
    pos = None
    try:
        pos = file_obj.tell()
    except Exception:
        pos = None

    try:
        if hasattr(file_obj, 'seek'):
            file_obj.seek(0)
        if hasattr(file_obj, 'chunks'):
            for chunk in file_obj.chunks():
                hasher.update(chunk)
        else:
            while True:
                bloque = file_obj.read(65536)
                if not bloque:
                    break
                hasher.update(bloque)
        return hasher.hexdigest()
    except Exception:
        return ''
    finally:
        if pos is not None and hasattr(file_obj, 'seek'):
            try:
                file_obj.seek(pos)
            except Exception:
                pass


def verificar_integridad_campo_archivo(file_field, hash_guardado):
    if not file_field or not getattr(file_field, 'name', ''):
        return {'estado': 'ARCHIVO_FALTANTE', 'coincide': False, 'hash_actual': '', 'hash_guardado': hash_guardado or ''}

    try:
        ruta = file_field.path
    except Exception:
        ruta = None

    if not ruta or not os.path.isfile(ruta):
        return {'estado': 'ARCHIVO_FALTANTE', 'coincide': False, 'hash_actual': '', 'hash_guardado': hash_guardado or ''}

    hasher = hashlib.sha256()
    with open(ruta, 'rb') as fh:
        for bloque in iter(lambda: fh.read(65536), b''):
            hasher.update(bloque)
    hash_actual = hasher.hexdigest()

    if not hash_guardado:
        return {'estado': 'SIN_HASH', 'coincide': True, 'hash_actual': hash_actual, 'hash_guardado': ''}

    coincide = (hash_actual.lower() == hash_guardado.lower())
    return {
        'estado': 'INTEGRO' if coincide else 'ALTERADO',
        'coincide': coincide,
        'hash_actual': hash_actual,
        'hash_guardado': hash_guardado,
    }


def validar_archivo_seguro(archivo, extensiones_permitidas=EXTENSIONES_EVIDENCIA, max_mb=15):
    if not archivo:
        return archivo

    nombre_orig = getattr(archivo, 'name', '') or ''
    ext = os.path.splitext(nombre_orig)[1].lower()
    if ext not in extensiones_permitidas:
        lista_str = ', '.join(e.upper().lstrip('.') for e in extensiones_permitidas)
        raise ValidationError(f"Formato no permitido ({ext or 'sin extensión'}). Solo se aceptan: {lista_str}.")

    tamano = getattr(archivo, 'size', 0)
    if tamano <= 0:
        raise ValidationError("El archivo seleccionado está vacío (0 bytes) y no es válido.")

    max_bytes = max_mb * 1024 * 1024
    if tamano > max_bytes:
        raise ValidationError(f"El archivo supera el límite máximo permitido de {max_mb} MB.")

    firmas = MAGIC_BYTES_MAP.get(ext)
    if firmas:
        pos = None
        try:
            pos = archivo.tell()
            archivo.seek(0)
            cabecera = archivo.read(16)
        except Exception:
            cabecera = b''
        finally:
            if pos is not None:
                try:
                    archivo.seek(pos)
                except Exception:
                    pass
        if not cabecera or not any(cabecera.startswith(f) for f in firmas):
            raise ValidationError(
                f"El contenido binario del archivo no corresponde a un documento {ext.upper().lstrip('.')} legítimo."
            )

    return archivo


def sanitizar_nombre_archivo_uuid(file_field, prefijo='doc'):
    if not file_field or not getattr(file_field, 'name', ''):
        return
    base = os.path.basename(file_field.name)
    if re.match(rf'^{re.escape(prefijo)}_[0-9a-f]{{32}}\.[a-z0-9]+$', base):
        return
    ext = os.path.splitext(base)[1].lower()
    if not re.match(r'^\.[a-z0-9]{2,5}$', ext):
        ext = '.bin'
    file_field.name = f"{prefijo}_{uuid.uuid4().hex}{ext}"


def sanear_celda_csv(valor):
    if valor is None:
        return ''
    texto = str(valor)
    if texto and texto[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + texto
    return texto


def sanear_fila_csv(fila):
    return [sanear_celda_csv(celda) for celda in fila]

