from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse

from .security_utils import (
    obtener_ip_cliente,
    registrar_evento_auditoria,
    registrar_sondeo_bot_ip,
)


class PrimerAccesoMiddleware:
    """
    1) Aislamiento estricto del Superusuario: el superusuario (is_superuser=True)
       NO tiene acceso a ningún módulo operativo municipal; su único espacio permitido
       es el Centro de Administración Integral (/administracion/).
    2) Obliga a todo funcionario con credencial temporal (debe_cambiar_clave=True)
       a definir su contraseña definitiva antes de poder navegar por el SGR.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            # 1. Aislamiento estricto del Superusuario únicamente al Panel Admin (/administracion/)
            if request.user.is_superuser:
                admin_home_url = reverse('admin_sgr_home')
                rutas_exactas_super = {
                    reverse('logout'),
                    reverse('cambiar_clave_obligatorio'),
                    reverse('politica_privacidad'),
                    reverse('terminos_condiciones'),
                }
                path = request.path
                permitido_super = (
                    path.startswith(admin_home_url)
                    or path.startswith('/static/')
                    or path.startswith('/api/tutorial/')
                    or path.startswith('/api/sesion/')
                    or path in rutas_exactas_super
                )
                if not permitido_super:
                    if path not in ('/', ''):
                        messages.warning(
                            request,
                            "Acceso restringido: la cuenta de Superusuario opera exclusivamente en el Panel de Administración."
                        )
                    return redirect('admin_sgr_home')
                return self.get_response(request)

            # 2. Control de primer acceso obligatorio para funcionarios municipales:
            #    Paso 1: Aceptación obligatoria de Términos y Condiciones (si aún no los acepta)
            #    Paso 2: Creación obligatoria de contraseña personal definitiva
            func = getattr(request.user, 'funcionario', None)
            if func and not func.acepto_confidencialidad:
                rutas_permitidas_terminos = [
                    reverse('aceptar_terminos_obligatorio'),
                    reverse('terminos_condiciones'),
                    reverse('politica_privacidad'),
                    reverse('logout'),
                ]
                if request.path not in rutas_permitidas_terminos and not request.path.startswith(('/static/', '/api/sesion/')):
                    return redirect('aceptar_terminos_obligatorio')
            elif func and func.debe_cambiar_clave:
                rutas_permitidas_clave = [
                    reverse('cambiar_clave_obligatorio'),
                    reverse('terminos_condiciones'),
                    reverse('politica_privacidad'),
                    reverse('logout'),
                ]
                if request.path not in rutas_permitidas_clave and not request.path.startswith(('/static/', '/api/sesion/')):
                    return redirect('cambiar_clave_obligatorio')

        return self.get_response(request)


class SeguridadSesionNoCacheMiddleware:
    """
    Impide que el navegador almacene en caché páginas autenticadas del SGR,
    evitando que al cerrar la ventana o usar el botón 'Atrás' tras cerrar sesión
    se muestre información sensible almacenada en memoria del navegador.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if getattr(request, 'user', None) and request.user.is_authenticated:
            if not request.path.startswith('/static/'):
                response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0, private'
                response['Pragma'] = 'no-cache'
                response['Expires'] = '0'
        return response


class CabecerasSeguridadSGRMiddleware:
    """
    Inyecta cabeceras HTTP de endurecimiento OWASP y Norma Técnica DS N° 7/2023:
    - Content-Security-Policy (anti-XSS permitiendo recursos institucionales y CDNs verificados)
    - X-Content-Type-Options: nosniff (anti MIME-sniffing)
    - Referrer-Policy: strict-origin-when-cross-origin
    - Permissions-Policy (bloqueo de cámara, micrófono, geolocalización y pagos)
    """
    CSP_POLICY = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com; "
        "img-src 'self' data: blob:; "
        "frame-src 'self' blob:; "
        "object-src 'self'; "
        "connect-src 'self' https://cdn.jsdelivr.net; "
        "frame-ancestors 'self'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    RUTAS_ESCANEO_BOTS = (
        '/.env', '/.git', '/.svn', '/.htaccess', '/.htpasswd', '/.aws',
        '/wp-login', '/wp-admin', '/wp-content', '/wp-includes', '/xmlrpc.php',
        '/phpmyadmin', '/pma', '/adminer', '/cgi-bin', '/vendor/phpunit',
        '/actuator', '/config.php', '/shell.php', '/eval-stdin.php',
    )

    def _es_sondeo_bot(self, path):
        p = (path or '').lower()
        if p.endswith(('.php', '.asp', '.aspx', '.jsp', '.env', '.sql', '.bak')):
            return True
        return any(p.startswith(pref) or pref in p for pref in self.RUTAS_ESCANEO_BOTS)

    def __call__(self, request):
        # Escudo anti-escáneres/bots: bloquea sondeos automatizados antes de llegar a Django
        if self._es_sondeo_bot(request.path):
            ip = obtener_ip_cliente(request)
            bloqueada = registrar_sondeo_bot_ip(ip)
            try:
                registrar_evento_auditoria(
                    request,
                    modulo='Seguridad / Perímetro',
                    accion='IP Bloqueada por Escaneo Automatizado' if bloqueada else 'Sondeo de Bot Bloqueado',
                    detalle=f"Petición maliciosa bloqueada hacia '{request.path[:120]}' desde IP {ip or 'desconocida'}.",
                    usuario=None,
                    nivel='ALERTA',
                )
            except Exception:
                pass
            resp_403 = HttpResponseForbidden("Acceso denegado.")
            resp_403['X-Content-Type-Options'] = 'nosniff'
            return resp_403

        response = self.get_response(request)
        response.setdefault('X-Content-Type-Options', 'nosniff')
        response.setdefault('X-Permitted-Cross-Domain-Policies', 'none')
        response.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.setdefault(
            'Permissions-Policy',
            'camera=(), microphone=(), geolocation=(), payment=(), usb=()'
        )
        content_type = (response.get('Content-Type') or '').lower()
        if 'text/html' in content_type:
            response.setdefault('Content-Security-Policy', self.CSP_POLICY)
        return response


