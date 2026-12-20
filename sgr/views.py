import csv
import re
import unicodedata
import json
import mimetypes
import uuid
import os
import random
import string
from functools import wraps
from decouple import config
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db.models import Q, Sum
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.generic import ListView, CreateView, UpdateView

from .security_utils import (
    obtener_ip_cliente,
    registrar_evento_auditoria,
    ip_esta_bloqueada,
    registrar_fallo_ip,
    limpiar_fallos_ip,
    generar_codigo_numerico_seguro,
    generar_clave_temporal_segura,
    comparar_codigo_seguro,
    recuperacion_ip_excedida,
    registrar_solicitud_recuperacion_ip,
    validar_fortaleza_clave,
    validar_archivo_seguro,
    verificar_integridad_campo_archivo,
    sanear_fila_csv,
    capturar_estado_objeto,
    generar_resumen_cambios,
    EXTENSIONES_EVIDENCIA,
)
from .models import (
    Delegacion, Funcionario, Trimestre, Territorio, AsignacionMeta, Actividad,
    TuboCarta, BitacoraAuditoria, HistorialTubo, Vecino, JuntaVecinos,
    Hito, Evidencia, GestionSocial
)
from .forms import (
    AsignacionMetaForm, CompromisoTuboForm, TuboCartaForm,
    VecinoForm, JuntaVecinosForm, HitoForm, FuncionarioCreateForm,
    FuncionarioUpdateForm, ActividadRegistroForm, ActividadEditarForm,
    SubirEvidenciaForm
)


# ==============================================================================
# CONTROL DE PROPIEDAD / ASIGNACIÓN ESTRICTA (INDEPENDIENTE DEL ROL)
# ==============================================================================
def _es_responsable_actividad(act, func_actual):
    """
    Retorna True solo si func_actual es el responsable/titular actualmente asignado
    a la actividad. Independiente del rol (Admin, Delegado, Verificador o Funcionario),
    ningún usuario puede subir evidencias ni operar etapas 1-4 en trabajo ajeno.
    """
    if not func_actual:
        return False
    if act.ingresa_al_tubo and act.responsable_tubo_id:
        return act.responsable_tubo_id == func_actual.id
    if act.meta_asignada_id and act.meta_asignada.funcionario_id:
        return act.meta_asignada.funcionario_id == func_actual.id
    return act.funcionario_autor_id == func_actual.id


def _nombre_responsable_actividad(act):
    if act.ingresa_al_tubo and act.responsable_tubo_id:
        return act.responsable_tubo.nombre_completo
    if act.meta_asignada_id and act.meta_asignada.funcionario_id:
        return act.meta_asignada.funcionario.nombre_completo
    return act.funcionario_autor.nombre_completo


def _sincronizar_vencidos_tubo():
    """
    Sincroniza bidireccionalmente estado_tubo='VENCIDO' contra fecha_compromiso (hora local Chile):
    - Marca VENCIDO si la fecha de compromiso ya pasó.
    - Reactiva a EN_PROCESO (etapa >= 3) o PENDIENTE (etapa < 3) si la fecha fue actualizada a hoy o futuro.
    """
    hoy = timezone.localdate()
    estados_cerrados = ['APROBADA_PONDERA', 'APROBADA_NO_PONDERA', 'RECHAZADA', 'ANULADA']

    Actividad.objects.filter(
        ingresa_al_tubo=True,
        estado_tubo__in=['PENDIENTE', 'EN_PROCESO'],
        fecha_compromiso__lt=hoy,
    ).exclude(estado_verificacion__in=estados_cerrados).update(estado_tubo='VENCIDO')

    Actividad.objects.filter(
        ingresa_al_tubo=True,
        estado_tubo='VENCIDO',
        fecha_compromiso__gte=hoy,
        etapa_seguimiento__gte=3,
    ).exclude(estado_verificacion__in=estados_cerrados).update(estado_tubo='EN_PROCESO')

    Actividad.objects.filter(
        ingresa_al_tubo=True,
        estado_tubo='VENCIDO',
        fecha_compromiso__gte=hoy,
        etapa_seguimiento__lt=3,
    ).exclude(estado_verificacion__in=estados_cerrados).update(estado_tubo='PENDIENTE')


# ==============================================================================
# CONTROL DE PERMISOS POR ROL (RBAC)
# ==============================================================================
def usuario_tiene_algun_rol(user, roles_permitidos):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    func = getattr(user, 'funcionario', None)
    if not func:
        return False
    if func.tiene_rol('ADMIN'):
        return True
    return func.roles.filter(nombre__in=roles_permitidos, activo=True).exists()


def roles_requeridos(*roles_permitidos):
    def decorator(view_func):
        @wraps(view_func)
        @login_required(login_url='login')
        def _wrapped_view(request, *args, **kwargs):
            if not usuario_tiene_algun_rol(request.user, roles_permitidos):
                messages.error(
                    request,
                    "Acceso denegado: su perfil de usuario no tiene permisos para ingresar a ese módulo."
                )
                return redirect('dashboard_inicio')
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


class RolesRequeridosMixin(LoginRequiredMixin):
    roles_permitidos = []
    login_url = 'login'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.roles_permitidos and not usuario_tiene_algun_rol(request.user, self.roles_permitidos):
            messages.error(
                request,
                "Acceso denegado: su perfil de usuario no tiene permisos para ingresar a ese módulo."
            )
            return redirect('dashboard_inicio')
        return super().dispatch(request, *args, **kwargs)


def enviar_correo_institucional(destinatario, asunto, cuerpo, **kwargs):
    from .email_utils import enviar_correo_institucional_html
    return enviar_correo_institucional_html(destinatario, asunto, cuerpo, **kwargs)


def _completar_login_sesion(request, user, func, detalle_extra='Ingreso exitoso al SGR'):
    ip = obtener_ip_cliente(request)
    limpiar_fallos_ip(ip)
    if func:
        func.intentos_fallidos = 0
        func.bloqueado_hasta = None
        func.ultimo_acceso = timezone.now()
        func.save(update_fields=['intentos_fallidos', 'bloqueado_hasta', 'ultimo_acceso'])
    registrar_evento_auditoria(
        request,
        modulo='Seguridad',
        accion='Inicio de Sesión',
        detalle=f"{detalle_extra} (usuario: {user.username})",
        usuario=func,
        nivel='INFO',
    )
    login(request, user)
    request.session['sgr_window_token'] = uuid.uuid4().hex
    request.session['sgr_window_ack'] = False


def login_institucional(request):
    if request.user.is_authenticated:
        return redirect('admin_sgr_home' if request.user.is_superuser else 'dashboard_inicio')

    if request.method == 'POST':
        ip = obtener_ip_cliente(request)
        identificador = request.POST.get('username', '').strip()
        clave = request.POST.get('password', '')

        # Rate Limiting por IP (Ley N° 21.663 / ANCI)
        if ip_esta_bloqueada(ip):
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Bloqueo por Fuerza Bruta (IP)',
                detalle=f"Intento bloqueado desde IP restringida ({ip}) para identificador '{identificador[:60]}'.",
                usuario=None,
                nivel='ALERTA',
            )
            messages.error(
                request,
                "Demasiados intentos fallidos desde esta dirección de red. Por seguridad, espere 15 minutos antes de reintentar."
            )
            return render(request, 'login.html')

        func = Funcionario.objects.filter(
            Q(user__username__iexact=identificador) | Q(correo__iexact=identificador)
        ).select_related('user').first()

        if func and func.bloqueado_hasta and func.bloqueado_hasta > timezone.now():
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Acceso Denegado (Cuenta Bloqueada)',
                detalle=f"Intento de acceso sobre cuenta bloqueada: {func.user.username}.",
                usuario=func,
                nivel='ADVERTENCIA',
            )
            messages.error(request, "Cuenta bloqueada temporalmente por múltiples intentos fallidos. Intente más tarde.")
            return render(request, 'login.html')

        username_real = func.user.username if func else identificador
        user = authenticate(request, username=username_real, password=clave)

        if user is not None:
            # Doble Factor de Autenticación (MFA opcional activado en la cuenta)
            if func and func.mfa_habilitado and func.correo:
                codigo = generar_codigo_numerico_seguro(6)
                func.codigo_mfa = codigo
                func.codigo_mfa_expiracion = timezone.now() + timezone.timedelta(minutes=5)
                func.save(update_fields=['codigo_mfa', 'codigo_mfa_expiracion'])

                asunto = "Código de Verificación MFA (2FA) | SGR Municipalidad de La Serena"
                cuerpo = (
                    f"Hola {func.nombre_completo},\n\n"
                    f"Se ha iniciado sesión con sus credenciales en el Sistema de Gestión de Resultados (SGR).\n\n"
                    f"Su código de verificación en dos pasos (MFA) es: {codigo}\n\n"
                    f"Este código expira en 5 minutos. Si usted no solicitó este acceso, cambie su contraseña de inmediato y reporte al encargado de seguridad.\n\n"
                    f"Dirección IP detectada: {ip or 'No disponible'}\n"
                    f"Ilustre Municipalidad de La Serena"
                )
                try:
                    enviar_correo_institucional(
                        func.correo,
                        asunto,
                        cuerpo,
                        tipo='mfa',
                        titulo='Código de Verificación en Dos Pasos (MFA)',
                        codigo_destacado=codigo,
                        etiqueta_codigo='Código de Acceso Temporal (2FA)',
                        vigencia_codigo='Válido por 5 minutos (máximo 3 intentos).',
                        detalles=[
                            {'etiqueta': 'Cuenta institucional', 'valor': func.user.username, 'mono': True},
                            {'etiqueta': 'Dirección IP detectada', 'valor': ip or 'No disponible', 'mono': True},
                        ],
                        titulo_detalles='Detalles del Inicio de Sesión',
                    )
                    request.session['mfa_pending_user_id'] = user.id
                    request.session['mfa_pending_intentos'] = 0
                    registrar_evento_auditoria(
                        request,
                        modulo='Seguridad',
                        accion='Desafío MFA Enviado',
                        detalle=f"Código 2FA enviado al correo institucional de {func.user.username}.",
                        usuario=func,
                        nivel='INFO',
                    )
                    messages.info(request, f"Se envió un código de verificación (MFA) a su correo registrado ({func.correo}).")
                    return redirect('verificar_mfa')
                except Exception as exc:
                    registrar_evento_auditoria(
                        request,
                        modulo='Seguridad',
                        accion='Error Envío MFA',
                        detalle=f"No se pudo enviar código MFA a {func.correo}: {str(exc)[:180]}",
                        usuario=func,
                        nivel='ALERTA',
                    )
                    messages.error(request, "No se pudo enviar el código MFA por correo. Verifique la configuración SMTP o contacte al administrador.")
                    return render(request, 'login.html')

            _completar_login_sesion(request, user, func)
            if user.is_superuser:
                return redirect('admin_sgr_home')
            if func and not func.acepto_confidencialidad:
                messages.info(request, "Antes de continuar, debe leer y aceptar los Términos y Condiciones de Uso y Confidencialidad del SGR.")
                return redirect('aceptar_terminos_obligatorio')
            if func and func.debe_cambiar_clave:
                messages.warning(request, "Por seguridad institucional, debe definir su contraseña personal definitiva antes de continuar.")
                return redirect('cambiar_clave_obligatorio')
            return redirect('dashboard_inicio')
        else:
            ip_bloqueada_ahora = registrar_fallo_ip(ip)
            nivel_evento = 'ALERTA' if ip_bloqueada_ahora else 'ADVERTENCIA'
            accion_evento = 'Bloqueo de IP por Intentos Fallidos' if ip_bloqueada_ahora else 'Intento de Acceso Fallido'

            if func:
                func.intentos_fallidos += 1
                bloqueo_recien_activado = False
                if func.intentos_fallidos >= 5:
                    func.bloqueado_hasta = timezone.now() + timezone.timedelta(minutes=15)
                    nivel_evento = 'ALERTA'
                    accion_evento = 'Cuenta Bloqueada por Fuerza Bruta'
                    bloqueo_recien_activado = (func.intentos_fallidos == 5)
                func.save(update_fields=['intentos_fallidos', 'bloqueado_hasta'])

                if bloqueo_recien_activado and func.correo:
                    asunto_alerta = "Alerta de Seguridad: Cuenta Bloqueada Temporalmente | SGR La Serena"
                    cuerpo_alerta = (
                        f"Hola {func.nombre_completo},\n\n"
                        f"Por protección de su cuenta institucional, el Sistema de Gestión de Resultados (SGR) "
                        f"ha activado un bloqueo temporal de 15 minutos tras detectarse 5 intentos fallidos consecutivos de inicio de sesión.\n\n"
                        f"Cuenta: {func.user.username}\n"
                        f"Dirección IP detectada: {ip or 'No disponible'}\n\n"
                        f"Si usted no realizó estos intentos, restablezca su contraseña apenas expire el bloqueo y notifique a la Coordinación de Delegaciones.\n\n"
                        f"Ilustre Municipalidad de La Serena"
                    )
                    try:
                        enviar_correo_institucional(
                            func.correo,
                            asunto_alerta,
                            cuerpo_alerta,
                            tipo='alerta',
                            titulo='Alerta: Bloqueo Temporal de Cuenta',
                            detalles=[
                                {'etiqueta': 'Cuenta protegida', 'valor': func.user.username, 'mono': True},
                                {'etiqueta': 'Motivo', 'valor': '5 intentos fallidos consecutivos', 'mono': False},
                                {'etiqueta': 'Duración del bloqueo', 'valor': '15 minutos', 'mono': False},
                                {'etiqueta': 'Dirección IP detectada', 'valor': ip or 'No disponible', 'mono': True},
                            ],
                            titulo_detalles='Detalle del Incidente Preventivo (Ley N° 21.663)',
                            boton_texto='Recuperar Contraseña en SGR',
                        )
                    except Exception:
                        pass

            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion=accion_evento,
                detalle=f"Credenciales inválidas para identificador '{identificador[:60]}' desde IP {ip or 'desconocida'}.",
                usuario=func,
                nivel=nivel_evento,
            )
            messages.error(request, "Credenciales incorrectas. Verifique su usuario y contraseña.")

    return render(request, 'login.html')


def verificar_mfa_view(request):
    user_id = request.session.get('mfa_pending_user_id')
    if not user_id:
        messages.error(request, "No existe una verificación MFA activa. Inicie sesión nuevamente.")
        return redirect('login')

    user = get_object_or_404(User, id=user_id)
    func = getattr(user, 'funcionario', None)
    if not func:
        request.session.pop('mfa_pending_user_id', None)
        return redirect('login')

    if request.method == 'POST':
        codigo_ingresado = request.POST.get('codigo', '').strip()
        if not func.codigo_mfa or not func.codigo_mfa_expiracion or func.codigo_mfa_expiracion < timezone.now():
            request.session.pop('mfa_pending_user_id', None)
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Código MFA Expirado',
                detalle=f"El código 2FA de {user.username} expiró antes de completarse.",
                usuario=func,
                nivel='ADVERTENCIA',
            )
            messages.error(request, "El código MFA expiró. Inicie sesión nuevamente para recibir uno nuevo.")
            return redirect('login')

        if comparar_codigo_seguro(codigo_ingresado, func.codigo_mfa):
            func.codigo_mfa = None
            func.codigo_mfa_expiracion = None
            func.save(update_fields=['codigo_mfa', 'codigo_mfa_expiracion'])
            request.session.pop('mfa_pending_user_id', None)
            request.session.pop('mfa_pending_intentos', None)

            _completar_login_sesion(request, user, func, detalle_extra='Ingreso exitoso con Doble Factor (MFA)')
            if user.is_superuser:
                return redirect('admin_sgr_home')
            if not func.acepto_confidencialidad:
                messages.info(request, "Antes de continuar, debe leer y aceptar los Términos y Condiciones de Uso y Confidencialidad del SGR.")
                return redirect('aceptar_terminos_obligatorio')
            if func.debe_cambiar_clave:
                messages.warning(request, "Por seguridad institucional, debe definir su contraseña personal definitiva.")
                return redirect('cambiar_clave_obligatorio')
            return redirect('dashboard_inicio')
        else:
            intentos = int(request.session.get('mfa_pending_intentos', 0)) + 1
            request.session['mfa_pending_intentos'] = intentos
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Código MFA Incorrecto',
                detalle=f"Intento fallido #{intentos} de verificación 2FA para {user.username}.",
                usuario=func,
                nivel='ALERTA' if intentos >= 3 else 'ADVERTENCIA',
            )
            if intentos >= 3:
                func.codigo_mfa = None
                func.codigo_mfa_expiracion = None
                func.save(update_fields=['codigo_mfa', 'codigo_mfa_expiracion'])
                request.session.pop('mfa_pending_user_id', None)
                request.session.pop('mfa_pending_intentos', None)
                messages.error(request, "Demasiados intentos fallidos de código MFA. Inicie sesión nuevamente.")
                return redirect('login')
            messages.error(request, "Código MFA incorrecto. Verifique el correo e intente nuevamente.")

    return render(request, 'verificar_mfa.html', {'funcionario': func})


def cerrar_sesion(request):
    razon = request.GET.get('razon', '').strip()
    if request.user.is_authenticated:
        func = getattr(request.user, 'funcionario', None)
        motivo = 'Cierre automático al cerrar ventana' if razon == 'ventana_cerrada' else 'Cierre manual de sesión'
        registrar_evento_auditoria(
            request,
            modulo='Seguridad',
            accion='Cierre de Sesión',
            detalle=f"{motivo} (usuario: {request.user.username}).",
            usuario=func,
            nivel='INFO',
        )
        logout(request)
    if razon == 'ventana_cerrada':
        messages.info(request, "Por seguridad, su sesión se cerró automáticamente al cerrar la ventana. Inicie sesión nuevamente.")
    else:
        messages.info(request, "Ha cerrado su sesión institucional correctamente.")
    return redirect('login')


# ==============================================================================
# DASHBOARD DIFERENCIADO POR ROL CON FILTRO POR DELEGACIÓN Y GRÁFICOS REALES
# ==============================================================================
@login_required(login_url='login')
def dashboard_inicio(request):
    trimestres = Trimestre.objects.all().order_by('-anio', '-numero')
    trimestre_id = request.GET.get('trimestre')
    trimestre_activo = trimestres.filter(id=trimestre_id).first() if trimestre_id else trimestres.first()

    func_actual = getattr(request.user, 'funcionario', None)
    delegacion_actual = func_actual.delegacion if func_actual else None

    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado and not es_admin)
    es_verificador = bool(func_actual and func_actual.es_verificador and not es_admin and not es_delegado)
    es_vista_personal = bool(func_actual and func_actual.es_solo_funcionario)
    puede_filtrar_delegacion = bool(es_admin or es_verificador)

    filtro_delegacion = request.GET.get('delegacion', '').strip()
    filtro_funcionario = request.GET.get('funcionario', '').strip()
    filtro_q = request.GET.get('q', '').strip()

    _sincronizar_vencidos_tubo()

    actividades_qs = Actividad.objects.select_related(
        'funcionario_autor', 'responsable_tubo', 'territorio', 'meta_asignada__meta', 'junta_solicitante'
    )
    asignaciones_qs = AsignacionMeta.objects.filter(activa=True).select_related('funcionario', 'meta')
    cartas_qs = TuboCarta.objects.select_related('responsable_seguimiento', 'delegacion')

    if trimestre_activo:
        asignaciones_qs = asignaciones_qs.filter(trimestre=trimestre_activo)
        actividades_qs = actividades_qs.filter(meta_asignada__trimestre=trimestre_activo)

    delegaciones_lista = Delegacion.objects.filter(activa=True).order_by('nombre')

    # Alcance automático según Rol
    if es_vista_personal and func_actual:
        modo_dashboard = 'PERSONAL'
        titulo_dashboard = f"Mi Panel de Gestión Personal · {func_actual.nombre_completo}"
        funcionarios_lista = Funcionario.objects.filter(id=func_actual.id).select_related('cargo', 'delegacion')
        delegaciones_lista = Delegacion.objects.filter(id=delegacion_actual.id) if delegacion_actual else Delegacion.objects.none()

        actividades_qs = actividades_qs.filter(
            Q(funcionario_autor=func_actual) | Q(responsable_tubo=func_actual)
        )
        asignaciones_qs = asignaciones_qs.filter(funcionario=func_actual)
        cartas_qs = cartas_qs.filter(responsable_seguimiento=func_actual)
        filtro_delegacion = str(delegacion_actual.id) if delegacion_actual else ''
        filtro_funcionario = str(func_actual.id)
    elif es_delegado and delegacion_actual:
        modo_dashboard = 'DELEGACION'
        titulo_dashboard = f"Panel de Delegación {delegacion_actual.nombre}"
        funcionarios_lista = Funcionario.objects.filter(delegacion=delegacion_actual, user__is_superuser=False).select_related('cargo', 'delegacion').order_by('nombres')
        delegaciones_lista = Delegacion.objects.filter(id=delegacion_actual.id)
        filtro_delegacion = str(delegacion_actual.id)

        actividades_qs = actividades_qs.filter(
            Q(territorio__delegacion=delegacion_actual) |
            Q(funcionario_autor__delegacion=delegacion_actual) |
            Q(responsable_tubo__delegacion=delegacion_actual)
        )
        asignaciones_qs = asignaciones_qs.filter(funcionario__delegacion=delegacion_actual)
        cartas_qs = cartas_qs.filter(delegacion=delegacion_actual)
    elif es_verificador:
        modo_dashboard = 'VERIFICACION'
        titulo_dashboard = "Panel de Verificación y Control de Evidencias"
        funcionarios_lista = Funcionario.objects.filter(user__is_superuser=False).select_related('cargo', 'delegacion').order_by('nombres')
    else:
        modo_dashboard = 'GLOBAL'
        titulo_dashboard = "Panel Global · Coordinación de Delegaciones La Serena"
        funcionarios_lista = Funcionario.objects.filter(user__is_superuser=False).select_related('cargo', 'delegacion').order_by('nombres')

    # Filtro por Delegación (Admin y Verificador)
    if puede_filtrar_delegacion and filtro_delegacion:
        delegacion_filtrada = delegaciones_lista.filter(id=filtro_delegacion).first()
        if delegacion_filtrada:
            delegacion_actual = delegacion_filtrada
            titulo_dashboard = f"Panel de Delegación {delegacion_filtrada.nombre}"
            funcionarios_lista = funcionarios_lista.filter(delegacion=delegacion_filtrada)
            actividades_qs = actividades_qs.filter(
                Q(funcionario_autor__delegacion=delegacion_filtrada) |
                Q(responsable_tubo__delegacion=delegacion_filtrada) |
                Q(territorio__delegacion=delegacion_filtrada)
            )
            asignaciones_qs = asignaciones_qs.filter(funcionario__delegacion=delegacion_filtrada)
            cartas_qs = cartas_qs.filter(delegacion=delegacion_filtrada)
        else:
            filtro_delegacion = ''

    # Si el funcionario seleccionado no pertenece a la delegación filtrada, limpiar selección
    if filtro_funcionario and not es_vista_personal:
        if not funcionarios_lista.filter(id=filtro_funcionario).exists():
            filtro_funcionario = ''

    # Filtro por Funcionario
    if filtro_funcionario and not es_vista_personal:
        actividades_qs = actividades_qs.filter(
            Q(funcionario_autor_id=filtro_funcionario) | Q(responsable_tubo_id=filtro_funcionario)
        )
        asignaciones_qs = asignaciones_qs.filter(funcionario_id=filtro_funcionario)
        cartas_qs = cartas_qs.filter(responsable_seguimiento_id=filtro_funcionario)

    if filtro_q:
        actividades_qs = actividades_qs.filter(
            Q(codigo__icontains=filtro_q) |
            Q(solicitante_nombre__icontains=filtro_q) |
            Q(solicitante_rut__icontains=filtro_q) |
            Q(junta_solicitante__nombre__icontains=filtro_q)
        )

    # KPIs Reales
    if es_vista_personal and func_actual:
        actividades_propias = actividades_qs.filter(funcionario_autor=func_actual)
        total_aprobadas = actividades_propias.filter(estado_verificacion='APROBADA_PONDERA').count()
        total_pendientes_verif = actividades_propias.filter(estado_verificacion='PENDIENTE').count()
        total_vencidos = actividades_qs.filter(
            ingresa_al_tubo=True, responsable_tubo=func_actual, estado_tubo='VENCIDO'
        ).count()
    else:
        total_aprobadas = actividades_qs.filter(estado_verificacion='APROBADA_PONDERA').count()
        total_pendientes_verif = actividades_qs.filter(estado_verificacion='PENDIENTE').count()
        total_vencidos = actividades_qs.filter(ingresa_al_tubo=True, estado_tubo='VENCIDO').count()

    # Semáforo real por funcionario (normalizado en base al 100% del usuario)
    semaforo_funcionarios = []
    suma_cumplimientos = 0.0
    funcionarios_para_semaforo = funcionarios_lista
    if filtro_funcionario and not es_vista_personal:
        funcionarios_para_semaforo = funcionarios_lista.filter(id=filtro_funcionario)

    for f in funcionarios_para_semaforo:
        metas_f = AsignacionMeta.objects.filter(funcionario=f, trimestre=trimestre_activo, activa=True)
        if not metas_f.exists():
            continue

        total_ponderacion_f = sum(float(m.ponderacion) for m in metas_f)
        cumplimiento_pond_total = sum(m.resultado_ponderado for m in metas_f)

        if total_ponderacion_f > 0:
            cumplimiento_base_100 = min(round((cumplimiento_pond_total / total_ponderacion_f) * 100.0, 1), 100.0)
        else:
            cumplimiento_base_100 = 0.0

        ingresos_f = Actividad.objects.filter(
            funcionario_autor=f, meta_asignada__trimestre=trimestre_activo
        ).count() if trimestre_activo else Actividad.objects.filter(funcionario_autor=f).count()

        if cumplimiento_base_100 >= 80:
            color = 'verde'
        elif cumplimiento_base_100 >= 55:
            color = 'amarillo'
        else:
            color = 'rojo'

        semaforo_funcionarios.append({
            'funcionario': f,
            'cumplimiento_ponderado': cumplimiento_base_100,
            'ponderacion_asignada': round(total_ponderacion_f, 1),
            'total_ingresos': ingresos_f,
            'color_semaforo': color,
        })
        suma_cumplimientos += cumplimiento_base_100

    cumplimiento_general = round(suma_cumplimientos / len(semaforo_funcionarios), 1) if semaforo_funcionarios else 0.0
    meta_esperada_hoy = trimestre_activo.porcentaje_esperado_hoy if trimestre_activo else 0.0

    # ==========================================================================
    # DATOS REALES PARA LOS 3 GRÁFICOS (CHART.JS)
    # ==========================================================================
    tubo_qs = actividades_qs.filter(ingresa_al_tubo=True)

    # Gráfico 1: Estado del Tubo de Compromisos
    chart_tubo_data = {
        'labels': ['Pendiente', 'En Proceso', 'Realizado', 'Cerrado', 'Vencido'],
        'values': [
            tubo_qs.filter(estado_tubo='PENDIENTE').count(),
            tubo_qs.filter(estado_tubo='EN_PROCESO').count(),
            tubo_qs.filter(estado_tubo='REALIZADO').count(),
            tubo_qs.filter(estado_tubo='CERRADO').count(),
            tubo_qs.filter(estado_tubo='VENCIDO').count(),
        ]
    }

    # Gráfico 2: Cumplimiento de Metas (Esperado a hoy vs Real con Tope 120%)
    metas_labels = []
    metas_reales = []
    metas_esperadas = []
    for asig in asignaciones_qs[:10]:
        etiqueta = f"{asig.meta.codigo} ({asig.funcionario.nombres.split()[0]})" if not es_vista_personal else f"{asig.meta.codigo} · {asig.meta.nombre[:22]}"
        metas_labels.append(etiqueta)
        metas_reales.append(float(asig.porcentaje_cumplimiento_aplicable))
        metas_esperadas.append(float(meta_esperada_hoy))

    chart_metas_data = {
        'labels': metas_labels,
        'reales': metas_reales,
        'esperadas': metas_esperadas,
    }

    # Gráfico 3: Carga por Funcionario (Equipo) o Estado de Mis Actividades (Personal)
    if es_vista_personal and func_actual:
        acts_verif = actividades_qs.filter(funcionario_autor=func_actual)
        chart_tercero_data = {
            'tipo': 'dona_verificacion',
            'labels': ['Aprobada y Pondera', 'Aprobada No Pondera', 'Pendiente Revisión', 'Solicita Antecedentes', 'Rechazada'],
            'values': [
                acts_verif.filter(estado_verificacion='APROBADA_PONDERA').count(),
                acts_verif.filter(estado_verificacion='APROBADA_NO_PONDERA').count(),
                acts_verif.filter(estado_verificacion='PENDIENTE').count(),
                acts_verif.filter(estado_verificacion='SOLICITUD_ANTECEDENTES').count(),
                acts_verif.filter(estado_verificacion='RECHAZADA').count(),
            ]
        }
    else:
        carga_labels = []
        carga_pendiente = []
        carga_proceso = []
        carga_cerrado = []
        carga_vencido = []

        for f in funcionarios_para_semaforo:
            tubo_f = tubo_qs.filter(responsable_tubo=f)
            if not tubo_f.exists():
                continue
            carga_labels.append(f.nombre_completo)
            carga_pendiente.append(tubo_f.filter(estado_tubo='PENDIENTE').count())
            carga_proceso.append(tubo_f.filter(estado_tubo='EN_PROCESO').count())
            carga_cerrado.append(tubo_f.filter(estado_tubo__in=['REALIZADO', 'CERRADO']).count())
            carga_vencido.append(tubo_f.filter(estado_tubo='VENCIDO').count())

        chart_tercero_data = {
            'tipo': 'carga_funcionarios',
            'labels': carga_labels,
            'pendientes': carga_pendiente,
            'en_proceso': carga_proceso,
            'cerrados': carga_cerrado,
            'vencidos': carga_vencido,
        }

    # Tabla resumen del Tubo (paginación visual en cliente: máx. 6 + Mostrar más)
    items_tubo = []
    mapa_badges = {
        'PENDIENTE': 'estado-pendiente',
        'EN_PROCESO': 'estado-proceso',
        'REALIZADO': 'estado-realizado',
        'CERRADO': 'estado-realizado',
        'VENCIDO': 'estado-vencido',
        'NO_APLICA': 'estado-vencido',
    }
    mapa_badges_cartas = {
        'INGRESADA': 'estado-pendiente',
        'DERIVADA': 'estado-proceso',
        'EN_PROCESO': 'estado-proceso',
        'APROBADA': 'estado-realizado',
        'FINALIZADA': 'estado-realizado',
        'NO_APLICA': 'estado-vencido',
    }
    for act in tubo_qs.order_by('fecha_compromiso')[:60]:
        items_tubo.append({
            'codigo': act.codigo,
            'solicitante': act.solicitante_nombre,
            'responsable': act.responsable_tubo.nombre_completo,
            'fecha_compromiso': act.fecha_compromiso,
            'estado_label': act.get_estado_tubo_display(),
            'clase_badge': mapa_badges.get(act.estado_tubo, 'estado-proceso')
        })

    for carta in cartas_qs.order_by('-fecha_ingreso')[:40]:
        items_tubo.append({
            'codigo': carta.codigo,
            'solicitante': f"{carta.remitente} (Carta)",
            'responsable': carta.responsable_seguimiento.nombre_completo,
            'fecha_compromiso': carta.fecha_respuesta_compromiso,
            'estado_label': carta.get_estado_display(),
            'clase_badge': mapa_badges_cartas.get(carta.estado, 'estado-proceso')
        })

    params_filtros = []
    if trimestre_activo:
        params_filtros.append(f"trimestre={trimestre_activo.id}")
    if filtro_delegacion and puede_filtrar_delegacion:
        params_filtros.append(f"delegacion={filtro_delegacion}")
    if filtro_funcionario and not es_vista_personal:
        params_filtros.append(f"funcionario={filtro_funcionario}")
    query_filtros = f"?{'&'.join(params_filtros)}" if params_filtros else ""

    context = {
        'modo_dashboard': modo_dashboard,
        'titulo_dashboard': titulo_dashboard,
        'es_vista_personal': es_vista_personal,
        'puede_filtrar_delegacion': puede_filtrar_delegacion,
        'delegacion_actual': delegacion_actual,
        'trimestres': trimestres,
        'trimestre_activo': trimestre_activo,
        'meta_esperada_hoy': meta_esperada_hoy,
        'delegaciones_lista': delegaciones_lista,
        'funcionarios_lista': funcionarios_lista,
        'filtro_delegacion': filtro_delegacion,
        'filtro_funcionario': filtro_funcionario,
        'filtro_q': filtro_q,
        'query_filtros': query_filtros,
        'cumplimiento_general': cumplimiento_general,
        'total_aprobadas': total_aprobadas,
        'total_pendientes_verif': total_pendientes_verif,
        'total_vencidos': total_vencidos,
        'asignaciones_metas': asignaciones_qs,
        'semaforo_funcionarios': semaforo_funcionarios,
        'items_tubo': items_tubo,
        'chart_tubo_data': chart_tubo_data,
        'chart_metas_data': chart_metas_data,
        'chart_tercero_data': chart_tercero_data,
    }
    return render(request, 'dashboard_preview.html', context)


# ==============================================================================
# SUB-DASHBOARDS DEDICADOS POR KPI (DRILL-DOWN DE PANTALLA COMPLETA)
# ==============================================================================
def _obtener_base_dashboard(request):
    trimestres = Trimestre.objects.all().order_by('-anio', '-numero')
    trimestre_id = request.GET.get('trimestre')
    trimestre_activo = trimestres.filter(id=trimestre_id).first() if trimestre_id else trimestres.first()

    func_actual = getattr(request.user, 'funcionario', None)
    delegacion_actual = func_actual.delegacion if func_actual else None

    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado and not es_admin)
    es_verificador = bool(func_actual and func_actual.es_verificador and not es_admin and not es_delegado)
    es_vista_personal = bool(func_actual and func_actual.es_solo_funcionario)
    puede_filtrar_delegacion = bool(es_admin or es_verificador)

    filtro_delegacion = request.GET.get('delegacion', '').strip()
    filtro_funcionario = request.GET.get('funcionario', '').strip()

    _sincronizar_vencidos_tubo()

    actividades_qs = Actividad.objects.select_related(
        'funcionario_autor', 'funcionario_autor__delegacion', 'funcionario_autor__cargo',
        'responsable_tubo', 'responsable_tubo__delegacion',
        'territorio', 'territorio__delegacion',
        'meta_asignada__meta', 'verificado_por', 'junta_solicitante'
    ).prefetch_related('evidencias')

    asignaciones_qs = AsignacionMeta.objects.filter(activa=True).select_related(
        'funcionario', 'funcionario__cargo', 'funcionario__delegacion', 'meta', 'trimestre'
    )

    if trimestre_activo:
        asignaciones_qs = asignaciones_qs.filter(trimestre=trimestre_activo)
        actividades_qs = actividades_qs.filter(meta_asignada__trimestre=trimestre_activo)

    delegaciones_lista = Delegacion.objects.filter(activa=True).order_by('nombre')

    if es_vista_personal and func_actual:
        funcionarios_lista = Funcionario.objects.filter(id=func_actual.id).select_related('cargo', 'delegacion')
        delegaciones_lista = Delegacion.objects.filter(id=delegacion_actual.id) if delegacion_actual else Delegacion.objects.none()
        actividades_qs = actividades_qs.filter(Q(funcionario_autor=func_actual) | Q(responsable_tubo=func_actual))
        asignaciones_qs = asignaciones_qs.filter(funcionario=func_actual)
        filtro_delegacion = str(delegacion_actual.id) if delegacion_actual else ''
        filtro_funcionario = str(func_actual.id)
    elif es_delegado and delegacion_actual:
        funcionarios_lista = Funcionario.objects.filter(delegacion=delegacion_actual, user__is_superuser=False).select_related('cargo', 'delegacion').order_by('nombres')
        delegaciones_lista = Delegacion.objects.filter(id=delegacion_actual.id)
        filtro_delegacion = str(delegacion_actual.id)
        actividades_qs = actividades_qs.filter(
            Q(territorio__delegacion=delegacion_actual) |
            Q(funcionario_autor__delegacion=delegacion_actual) |
            Q(responsable_tubo__delegacion=delegacion_actual)
        )
        asignaciones_qs = asignaciones_qs.filter(funcionario__delegacion=delegacion_actual)
    else:
        funcionarios_lista = Funcionario.objects.filter(user__is_superuser=False).select_related('cargo', 'delegacion').order_by('nombres')

    if puede_filtrar_delegacion and filtro_delegacion:
        delegacion_filtrada = delegaciones_lista.filter(id=filtro_delegacion).first()
        if delegacion_filtrada:
            delegacion_actual = delegacion_filtrada
            funcionarios_lista = funcionarios_lista.filter(delegacion=delegacion_filtrada)
            actividades_qs = actividades_qs.filter(
                Q(funcionario_autor__delegacion=delegacion_filtrada) |
                Q(responsable_tubo__delegacion=delegacion_filtrada) |
                Q(territorio__delegacion=delegacion_filtrada)
            )
            asignaciones_qs = asignaciones_qs.filter(funcionario__delegacion=delegacion_filtrada)
        else:
            filtro_delegacion = ''

    if filtro_funcionario and not es_vista_personal:
        if not funcionarios_lista.filter(id=filtro_funcionario).exists():
            filtro_funcionario = ''

    if filtro_funcionario and not es_vista_personal:
        actividades_qs = actividades_qs.filter(
            Q(funcionario_autor_id=filtro_funcionario) | Q(responsable_tubo_id=filtro_funcionario)
        )
        asignaciones_qs = asignaciones_qs.filter(funcionario_id=filtro_funcionario)

    params = []
    if trimestre_activo:
        params.append(f"trimestre={trimestre_activo.id}")
    if filtro_delegacion and puede_filtrar_delegacion:
        params.append(f"delegacion={filtro_delegacion}")
    if filtro_funcionario and not es_vista_personal:
        params.append(f"funcionario={filtro_funcionario}")
    query_filtros = f"?{'&'.join(params)}" if params else ""

    meta_esperada_hoy = trimestre_activo.porcentaje_esperado_hoy if trimestre_activo else 0.0

    return {
        'func_actual': func_actual,
        'es_admin': es_admin,
        'es_verificador': es_verificador,
        'es_vista_personal': es_vista_personal,
        'puede_filtrar_delegacion': puede_filtrar_delegacion,
        'delegacion_actual': delegacion_actual,
        'trimestres': trimestres,
        'trimestre_activo': trimestre_activo,
        'meta_esperada_hoy': meta_esperada_hoy,
        'delegaciones_lista': delegaciones_lista,
        'funcionarios_lista': funcionarios_lista,
        'filtro_delegacion': filtro_delegacion,
        'filtro_funcionario': filtro_funcionario,
        'query_filtros': query_filtros,
        'actividades_qs': actividades_qs,
        'asignaciones_qs': asignaciones_qs,
    }


@login_required(login_url='login')
def dashboard_cumplimiento_view(request):
    base = _obtener_base_dashboard(request)
    funcionarios_scope = base['funcionarios_lista']
    if base['filtro_funcionario'] and not base['es_vista_personal']:
        funcionarios_scope = funcionarios_scope.filter(id=base['filtro_funcionario'])

    semaforo_funcionarios = []
    suma_cumplimientos = 0.0

    for f in funcionarios_scope:
        metas_f = AsignacionMeta.objects.filter(
            funcionario=f, trimestre=base['trimestre_activo'], activa=True
        ).select_related('meta')
        if not metas_f.exists():
            continue

        total_pond = sum(float(m.ponderacion) for m in metas_f)
        pond_obtenida = sum(m.resultado_ponderado for m in metas_f)
        cumpl_base_100 = min(round((pond_obtenida / total_pond) * 100.0, 1), 100.0) if total_pond > 0 else 0.0
        brecha_f = round(cumpl_base_100 - float(base['meta_esperada_hoy']), 1)

        color = 'verde' if cumpl_base_100 >= 80 else ('amarillo' if cumpl_base_100 >= 55 else 'rojo')
        semaforo_funcionarios.append({
            'funcionario': f,
            'cumplimiento': cumpl_base_100,
            'ponderacion_asignada': round(total_pond, 1),
            'cantidad_metas': metas_f.count(),
            'brecha': brecha_f,
            'color_semaforo': color,
        })
        suma_cumplimientos += cumpl_base_100

    semaforo_funcionarios.sort(key=lambda x: x['cumplimiento'], reverse=True)
    cumplimiento_general = round(suma_cumplimientos / len(semaforo_funcionarios), 1) if semaforo_funcionarios else 0.0
    brecha_general = round(cumplimiento_general - float(base['meta_esperada_hoy']), 1)

    chart_cumplimiento = {
        'labels': [item['funcionario'].nombre_completo for item in semaforo_funcionarios],
        'reales': [item['cumplimiento'] for item in semaforo_funcionarios],
        'esperado': [float(base['meta_esperada_hoy']) for _ in semaforo_funcionarios],
    }

    context = {
        **base,
        'seccion_activa': 'cumplimiento',
        'cumplimiento_general': cumplimiento_general,
        'brecha_general': brecha_general,
        'semaforo_funcionarios': semaforo_funcionarios,
        'asignaciones_metas': base['asignaciones_qs'].order_by('funcionario__nombres', 'meta__codigo'),
        'chart_cumplimiento': chart_cumplimiento,
    }
    return render(request, 'dashboards/cumplimiento.html', context)


@login_required(login_url='login')
def dashboard_aprobadas_view(request):
    base = _obtener_base_dashboard(request)
    qs = base['actividades_qs']
    if base['es_vista_personal'] and base['func_actual']:
        qs = qs.filter(funcionario_autor=base['func_actual'])

    aprobadas_qs = qs.filter(estado_verificacion='APROBADA_PONDERA').order_by('-fecha_verificacion', '-id')
    no_ponderan_count = qs.filter(estado_verificacion='APROBADA_NO_PONDERA').count()
    con_evidencia_count = aprobadas_qs.filter(evidencias__isnull=False).distinct().count()

    conteo_por_func = {}
    for act in aprobadas_qs:
        nombre = act.funcionario_autor.nombre_completo
        conteo_por_func[nombre] = conteo_por_func.get(nombre, 0) + 1

    ordenado = sorted(conteo_por_func.items(), key=lambda x: x[1], reverse=True)
    chart_aprobadas = {
        'labels': [x[0] for x in ordenado],
        'values': [x[1] for x in ordenado],
    }

    context = {
        **base,
        'seccion_activa': 'aprobadas',
        'actividades_aprobadas': aprobadas_qs,
        'total_aprobadas': aprobadas_qs.count(),
        'no_ponderan_count': no_ponderan_count,
        'con_evidencia_count': con_evidencia_count,
        'chart_aprobadas': chart_aprobadas,
    }
    return render(request, 'dashboards/aprobadas.html', context)


@login_required(login_url='login')
def dashboard_pendientes_view(request):
    base = _obtener_base_dashboard(request)
    qs = base['actividades_qs']
    if base['es_vista_personal'] and base['func_actual']:
        qs = qs.filter(funcionario_autor=base['func_actual'])

    pendientes_qs = qs.filter(estado_verificacion='PENDIENTE').order_by('fecha_registro', 'id')
    hoy = timezone.localdate()

    pendientes_lista = []
    conteo_por_func = {}
    con_evidencia = 0
    max_espera = 0

    for act in pendientes_qs:
        fecha_base = act.fecha_registro.date() if act.fecha_registro else act.fecha_actividad
        dias_espera = max((hoy - fecha_base).days, 0) if fecha_base else 0
        if dias_espera > max_espera:
            max_espera = dias_espera
        evidencias_list = list(act.evidencias.all())
        if evidencias_list:
            con_evidencia += 1

        nombre = act.funcionario_autor.nombre_completo
        conteo_por_func[nombre] = conteo_por_func.get(nombre, 0) + 1
        pendientes_lista.append({
            'actividad': act,
            'dias_espera': dias_espera,
            'evidencias': evidencias_list,
        })

    ordenado = sorted(conteo_por_func.items(), key=lambda x: x[1], reverse=True)
    chart_pendientes = {
        'labels': [x[0] for x in ordenado],
        'values': [x[1] for x in ordenado],
    }

    context = {
        **base,
        'seccion_activa': 'pendientes',
        'pendientes_lista': pendientes_lista,
        'total_pendientes': len(pendientes_lista),
        'con_evidencia': con_evidencia,
        'max_espera': max_espera,
        'chart_pendientes': chart_pendientes,
    }
    return render(request, 'dashboards/pendientes.html', context)


@login_required(login_url='login')
def dashboard_vencidos_view(request):
    base = _obtener_base_dashboard(request)
    tubo_qs = base['actividades_qs'].filter(ingresa_al_tubo=True)
    if base['es_vista_personal'] and base['func_actual']:
        tubo_qs = tubo_qs.filter(responsable_tubo=base['func_actual'])

    vencidos_qs = tubo_qs.filter(estado_tubo='VENCIDO').order_by('fecha_compromiso', 'id')
    activos_tubo_count = tubo_qs.filter(estado_tubo__in=['PENDIENTE', 'EN_PROCESO']).count()
    hoy = timezone.localdate()

    vencidos_lista = []
    conteo_por_resp = {}
    max_atraso = 0

    for act in vencidos_qs:
        dias_atraso = max((hoy - act.fecha_compromiso).days, 0) if act.fecha_compromiso else 0
        if dias_atraso > max_atraso:
            max_atraso = dias_atraso
        resp_nombre = act.responsable_tubo.nombre_completo
        conteo_por_resp[resp_nombre] = conteo_por_resp.get(resp_nombre, 0) + 1
        vencidos_lista.append({
            'actividad': act,
            'dias_atraso': dias_atraso,
        })

    ordenado = sorted(conteo_por_resp.items(), key=lambda x: x[1], reverse=True)
    chart_vencidos = {
        'labels': [x[0] for x in ordenado],
        'values': [x[1] for x in ordenado],
    }

    context = {
        **base,
        'seccion_activa': 'vencidos',
        'vencidos_lista': vencidos_lista,
        'total_vencidos': len(vencidos_lista),
        'max_atraso': max_atraso,
        'activos_tubo_count': activos_tubo_count,
        'chart_vencidos': chart_vencidos,
    }
    return render(request, 'dashboards/vencidos.html', context)


# ==============================================================================
# GESTIÓN INTERNA DE FUNCIONARIOS (SOLO ADMIN - SIN ACCESO AL PANEL TÉCNICO)
# ==============================================================================
@roles_requeridos('ADMIN')
def funcionarios_list_view(request):
    q = request.GET.get('q', '').strip()
    funcionario_filtro = request.GET.get('funcionario', '').strip()
    delegacion_id = request.GET.get('delegacion', '').strip()
    estado_filtro = request.GET.get('estado', '').strip()

    funcionarios_todos = Funcionario.objects.filter(
        user__is_superuser=False
    ).select_related('user', 'cargo', 'delegacion').prefetch_related('roles').order_by('nombres', 'apellidos')

    funcionarios = funcionarios_todos
    if funcionario_filtro.isdigit():
        funcionarios = funcionarios.filter(id=int(funcionario_filtro))
    else:
        funcionario_filtro = ''
    if q:
        funcionarios = funcionarios.filter(
            Q(nombres__icontains=q) |
            Q(apellidos__icontains=q) |
            Q(rut__icontains=q) |
            Q(correo__icontains=q) |
            Q(user__username__icontains=q)
        )
    if delegacion_id:
        funcionarios = funcionarios.filter(delegacion_id=delegacion_id)
    if estado_filtro:
        funcionarios = funcionarios.filter(estado=estado_filtro)

    return render(request, 'crud/funcionarios_list.html', {
        'funcionarios': funcionarios,
        'funcionarios_filtro': funcionarios_todos,
        'delegaciones': Delegacion.objects.filter(activa=True).order_by('nombre'),
        'estados_cuenta': Funcionario.ESTADOS_CUENTA,
        'q': q,
        'funcionario_filtro': funcionario_filtro,
        'delegacion_filtro': delegacion_id,
        'estado_filtro': estado_filtro,
    })


@roles_requeridos('ADMIN')
def funcionario_editar_view(request, pk):
    func_obj = get_object_or_404(Funcionario.objects.select_related('user'), pk=pk)
    func_autor = getattr(request.user, 'funcionario', None)

    # Regla de seguridad estricta: los datos de funcionarios solo pueden ser editados por el Superusuario técnico
    if not request.user.is_superuser:
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Usuarios',
            accion='Acceso Denegado (Solo Superusuario)',
            detalle=f"Intento bloqueado de editar al funcionario {func_obj.nombre_completo} ({func_obj.rut}) desde cuenta no-Superusuario.",
            usuario=func_autor,
            nivel='ALERTA',
        )
        messages.error(
            request,
            "Por seguridad institucional, los datos de funcionarios no pueden ser modificados desde el módulo operativo; solo el Superusuario puede editarlos."
        )
        return redirect('funcionarios_list')

    return redirect('admin_sgr_editar', slug='funcionarios', pk=pk)


# ==============================================================================
# MÓDULO 1: ASIGNACIÓN Y EDICIÓN DE METAS A FUNCIONARIOS (ADMIN Y DELEGADO)
# ==============================================================================
@roles_requeridos('ADMIN', 'DELEGADO')
def asignacion_metas_view(request):
    trimestres = Trimestre.objects.all().order_by('-anio', '-numero')
    trimestre_activo = trimestres.first()
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)

    funcionarios_scope = Funcionario.objects.filter(user__is_superuser=False).select_related('cargo', 'delegacion')
    if not es_admin and func_actual:
        funcionarios_scope = funcionarios_scope.filter(delegacion=func_actual.delegacion)

    if request.method == 'POST':
        form = AsignacionMetaForm(request.POST)
        form.fields['funcionario'].queryset = funcionarios_scope
        if form.is_valid():
            asig = form.save()
            registrar_evento_auditoria(
                request,
                modulo='Metas e Indicadores',
                accion='Asignación de Meta',
                detalle=f"Meta {asig.meta.codigo} ({asig.meta.nombre}) asignada a {asig.funcionario.nombre_completo} en {asig.trimestre.nombre} (Obj: {asig.cantidad_objetivo}, Pond: {asig.ponderacion}%).",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(
                request,
                f"Meta '{asig.meta.nombre}' asignada a {asig.funcionario.nombre_completo} ({asig.ponderacion}%)."
            )
            return redirect('asignacion_metas')
        else:
            messages.error(request, "No se pudo asignar la meta. Revise las validaciones del formulario.")
    else:
        form = AsignacionMetaForm(initial={'trimestre': trimestre_activo, 'activa': True})
        form.fields['funcionario'].queryset = funcionarios_scope

    resumen_funcionarios = []
    for f in funcionarios_scope:
        metas_f = AsignacionMeta.objects.filter(
            funcionario=f, trimestre=trimestre_activo
        ).select_related('meta').order_by('-activa', 'meta__codigo')
        # Ocultar del resumen a usuarios sin metas asignadas en el trimestre (ej: superusuario o verificador)
        if not metas_f.exists():
            continue
        total_pond = metas_f.filter(activa=True).aggregate(total=Sum('ponderacion'))['total'] or 0
        resumen_funcionarios.append({
            'funcionario': f,
            'metas': metas_f,
            'total_ponderacion': round(float(total_pond), 1),
            'disponible': round(100.0 - float(total_pond), 1),
        })

    return render(request, 'asignacion_metas.html', {
        'form': form,
        'resumen_funcionarios': resumen_funcionarios,
        'trimestre_activo': trimestre_activo,
    })


@roles_requeridos('ADMIN')
def asignacion_meta_editar_view(request, pk):
    asig = get_object_or_404(AsignacionMeta.objects.select_related('funcionario', 'meta', 'trimestre'), pk=pk)
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)

    if not es_admin and func_actual and asig.funcionario.delegacion != func_actual.delegacion:
        messages.error(request, "No tiene permisos para editar metas de otra delegación.")
        return redirect('asignacion_metas')

    funcionarios_scope = Funcionario.objects.filter(user__is_superuser=False).select_related('cargo')
    if not es_admin and func_actual:
        funcionarios_scope = funcionarios_scope.filter(delegacion=func_actual.delegacion)

    if request.method == 'POST':
        form = AsignacionMetaForm(request.POST, instance=asig)
        form.fields['funcionario'].queryset = funcionarios_scope
        if form.is_valid():
            campos_meta = list(form.fields.keys())
            snap_antes = capturar_estado_objeto(asig, campos=campos_meta)
            asig_editada = form.save()
            resumen_diff = generar_resumen_cambios(snap_antes, asig_editada, campos=campos_meta)
            registrar_evento_auditoria(
                request,
                modulo='Metas e Indicadores',
                accion='Edición de Meta Asignada',
                detalle=f"Meta {asig_editada.meta.codigo} de {asig_editada.funcionario.nombre_completo} modificada. {resumen_diff}",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Meta {asig_editada.meta.codigo} actualizada correctamente.")
            return redirect('asignacion_metas')
        else:
            messages.error(request, "No se pudo actualizar la meta. Revise las validaciones.")
    else:
        form = AsignacionMetaForm(instance=asig)
        form.fields['funcionario'].queryset = funcionarios_scope

    return render(request, 'crud/form_base.html', {
        'form': form,
        'titulo': f"Editar Meta Asignada · {asig.meta.codigo} ({asig.funcionario.nombre_completo})",
        'url_cancelar': 'asignacion_metas',
    })


@roles_requeridos('ADMIN')
def asignacion_meta_toggle_view(request, pk):
    if request.method == 'POST':
        asig = get_object_or_404(AsignacionMeta.objects.select_related('funcionario', 'meta', 'trimestre'), pk=pk)
        func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
        es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)

        if not es_admin and func_actual and asig.funcionario.delegacion != func_actual.delegacion:
            messages.error(request, "No tiene permisos para modificar metas de otra delegación.")
            return redirect('asignacion_metas')

        asig.activa = not asig.activa
        try:
            asig.full_clean()
            asig.save()
            estado_txt = "activada" if asig.activa else "desactivada"
            registrar_evento_auditoria(
                request,
                modulo='Metas e Indicadores',
                accion=f"Meta {estado_txt.capitalize()}",
                detalle=f"Meta {asig.meta.codigo} de {asig.funcionario.nombre_completo} fue {estado_txt} (activa: '{'No' if asig.activa else 'Sí'}' → '{'Sí' if asig.activa else 'No'}').",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Meta {asig.meta.codigo} de {asig.funcionario.nombre_completo} {estado_txt} correctamente.")
        except ValidationError as e:
            texto_error = "; ".join(e.messages)
            messages.error(request, f"No se pudo cambiar el estado de la meta: {texto_error}")

    return redirect('asignacion_metas')


# ==============================================================================
# MÓDULO NUEVO: SEGUIMIENTO DE SOLICITUDES (FLUJO DE 5 ETAPAS)
# ==============================================================================
@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO', 'VERIFICADOR')
def seguimiento_list_view(request):
    _sincronizar_vencidos_tubo()
    func_actual = getattr(request.user, 'funcionario', None)
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado and not es_admin)
    es_verificador = bool(func_actual and func_actual.es_verificador and not es_admin and not es_delegado)
    es_solo_funcionario = bool(func_actual and func_actual.es_solo_funcionario)
    puede_filtrar_delegacion = bool(es_admin or es_verificador)

    q = (request.GET.get('q') or request.GET.get('codigo') or '').strip()
    etapa_filtro = request.GET.get('etapa', '').strip()
    funcionario_filtro = request.GET.get('funcionario', '').strip()
    tipo_sol_filtro = request.GET.get('tipo_solicitante', '').strip()
    delegacion_filtro = request.GET.get('delegacion', '').strip()

    qs_base = Actividad.objects.select_related(
        'funcionario_autor', 'funcionario_autor__delegacion', 'funcionario_autor__cargo',
        'responsable_tubo', 'responsable_tubo__cargo', 'territorio', 'territorio__delegacion',
        'meta_asignada__meta', 'vecino_solicitante', 'junta_solicitante'
    ).prefetch_related('evidencias').order_by('-id')

    if es_solo_funcionario and func_actual:
        qs_base = qs_base.filter(Q(funcionario_autor=func_actual) | Q(responsable_tubo=func_actual))
    elif es_delegado and func_actual:
        qs_base = qs_base.filter(
            Q(territorio__delegacion=func_actual.delegacion) |
            Q(funcionario_autor__delegacion=func_actual.delegacion) |
            Q(responsable_tubo__delegacion=func_actual.delegacion)
        )

    if puede_filtrar_delegacion and delegacion_filtro:
        qs_base = qs_base.filter(
            Q(territorio__delegacion_id=delegacion_filtro) |
            Q(funcionario_autor__delegacion_id=delegacion_filtro)
        )

    c_e1 = qs_base.filter(etapa_seguimiento=1).count()
    c_e2 = qs_base.filter(etapa_seguimiento=2).count()
    c_e3 = qs_base.filter(etapa_seguimiento=3).count()
    c_e4 = qs_base.filter(etapa_seguimiento=4).count()
    c_e5 = qs_base.filter(etapa_seguimiento=5).count()
    resumen_etapas = {
        'e1': c_e1, 'e2': c_e2, 'e3': c_e3, 'e4': c_e4, 'e5': c_e5,
        'etapa_1': c_e1, 'etapa_2': c_e2, 'etapa_3': c_e3, 'etapa_4': c_e4, 'etapa_5': c_e5,
    }

    actividades = qs_base
    if etapa_filtro.isdigit():
        actividades = actividades.filter(etapa_seguimiento=int(etapa_filtro))
    else:
        etapa_filtro = ''
    if funcionario_filtro.isdigit():
        actividades = actividades.filter(
            Q(funcionario_autor_id=int(funcionario_filtro)) |
            Q(responsable_tubo_id=int(funcionario_filtro))
        )
    else:
        funcionario_filtro = ''
    if tipo_sol_filtro:
        actividades = actividades.filter(tipo_solicitante=tipo_sol_filtro)
    if q:
        if tipo_sol_filtro:
            # Enlace directo desde Vecinos o Juntas de Vecinos ("Solicitudes")
            actividades = actividades.filter(
                Q(codigo__icontains=q) |
                Q(solicitante_nombre__icontains=q) |
                Q(solicitante_rut__icontains=q) |
                Q(junta_solicitante__nombre__icontains=q)
            )
        else:
            actividades = actividades.filter(codigo__icontains=q)

    funcionarios_filtro = Funcionario.objects.filter(
        user__is_superuser=False
    ).select_related('cargo').order_by('nombres', 'apellidos')
    if es_solo_funcionario and func_actual:
        funcionarios_filtro = funcionarios_filtro.filter(id=func_actual.id)
    elif es_delegado and func_actual:
        funcionarios_filtro = funcionarios_filtro.filter(delegacion=func_actual.delegacion)

    return render(request, 'seguimiento_list.html', {
        'actividades': actividades,
        'resumen_etapas': resumen_etapas,
        'pasos_lista': [1, 2, 3, 4, 5],
        'etapas_choices': Actividad.ETAPAS_SEGUIMIENTO,
        'tipos_solicitante': Actividad.TIPOS_SOLICITANTE,
        'delegaciones': Delegacion.objects.filter(activa=True).order_by('nombre'),
        'funcionarios_filtro': funcionarios_filtro,
        'puede_filtrar_delegacion': puede_filtrar_delegacion,
        'q': '' if tipo_sol_filtro else q,
        'q_solicitante': q if tipo_sol_filtro else '',
        'etapa_filtro': etapa_filtro,
        'funcionario_filtro': funcionario_filtro,
        'tipo_sol_filtro': tipo_sol_filtro,
        'delegacion_filtro': delegacion_filtro,
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO', 'VERIFICADOR')
def seguimiento_detalle_view(request, pk):
    _sincronizar_vencidos_tubo()
    act = get_object_or_404(
        Actividad.objects.select_related(
            'funcionario_autor', 'funcionario_autor__delegacion',
            'responsable_tubo', 'territorio', 'territorio__delegacion',
            'meta_asignada', 'meta_asignada__meta', 'meta_asignada__trimestre',
            'vecino_solicitante', 'junta_solicitante', 'verificado_por'
        ).prefetch_related('evidencias', 'historial_tubo__autor'),
        pk=pk
    )

    func_actual = getattr(request.user, 'funcionario', None)
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado and not es_admin)
    es_verificador = bool(func_actual and func_actual.es_verificador)
    es_solo_funcionario = bool(func_actual and func_actual.es_solo_funcionario)

    if es_solo_funcionario and func_actual and act.funcionario_autor != func_actual and act.responsable_tubo != func_actual:
        messages.error(request, "No tiene permisos para ver el seguimiento de esta solicitud.")
        return redirect('seguimiento_list')
    if es_delegado and func_actual:
        delg_id = func_actual.delegacion_id
        if act.territorio.delegacion_id != delg_id and act.funcionario_autor.delegacion_id != delg_id and act.responsable_tubo.delegacion_id != delg_id:
            messages.error(request, "No tiene permisos para ver solicitudes de otra delegación.")
            return redirect('seguimiento_list')

    es_dueno_actividad = _es_responsable_actividad(act, func_actual)
    responsable_actual_nombre = _nombre_responsable_actividad(act)
    puede_operar_etapas = bool(not act.esta_cerrada_o_finalizada and es_dueno_actividad)
    # Regla estricta: el cierre definitivo (Etapa 5) y dictamen ocurren EXCLUSIVAMENTE en Bandeja de Verificación
    puede_finalizar = False

    pasos = [
        {
            'numero': 1,
            'etiqueta': 'Entrada',
            'titulo': 'Solicitud (Inicio)',
            'detalle': act.tipo_actividad,
            'fecha': act.fecha_actividad,
            'completado': act.etapa_seguimiento >= 1,
            'actual': act.etapa_seguimiento == 1,
        },
        {
            'numero': 2,
            'etiqueta': 'Evidencia Problema',
            'titulo': 'Verificar Terreno y Subir Evidencia',
            'detalle': act.obs_etapa_2 or ('Evidencia del problema cargada' if act.evidencias_problema.exists() else 'Pendiente visita y foto inicial'),
            'fecha': act.fecha_etapa_2,
            'completado': act.etapa_seguimiento >= 2,
            'actual': act.etapa_seguimiento == 2,
        },
        {
            'numero': 3,
            'etiqueta': 'Proceso',
            'titulo': 'Asignar Reparación / Gestión',
            'detalle': act.entidad_reparacion or 'Pendiente derivación a empresa o unidad',
            'fecha': act.fecha_etapa_3,
            'completado': act.etapa_seguimiento >= 3,
            'actual': act.etapa_seguimiento == 3,
        },
        {
            'numero': 4,
            'etiqueta': 'Evidencia Terminada',
            'titulo': 'Verificar Terreno Terminado',
            'detalle': act.obs_etapa_4 or ('Evidencia de término cargada' if act.evidencias_terminadas.exists() else 'Pendiente verificación de término'),
            'fecha': act.fecha_etapa_4,
            'completado': act.etapa_seguimiento >= 4,
            'actual': act.etapa_seguimiento == 4,
        },
        {
            'numero': 5,
            'etiqueta': 'Salida',
            'titulo': 'Finalizar / Cierre',
            'detalle': act.obs_etapa_5 or act.get_estado_verificacion_display(),
            'fecha': act.fecha_etapa_5 or (act.fecha_verificacion.date() if act.fecha_verificacion else None),
            'completado': act.etapa_seguimiento >= 5,
            'actual': act.etapa_seguimiento == 5,
        },
    ]

    meta_asig = act.meta_asignada
    meta_tengo_pct = meta_asig.porcentaje_cumplimiento_real if meta_asig else 0.0
    meta_falta_pct = meta_asig.porcentaje_faltante if meta_asig else 100.0

    evs_problema = act.evidencias.filter(etapa='PROBLEMA').select_related('revisado_por').order_by('-fecha_carga')
    evs_generales = act.evidencias.filter(etapa='GENERAL').select_related('revisado_por').order_by('-fecha_carga')
    evs_terminadas = act.evidencias.filter(etapa='TERMINADO').select_related('revisado_por').order_by('-fecha_carga')
    evidencias_pendientes_count = act.evidencias.filter(estado_revision__in=['PENDIENTE', 'OBSERVADA']).count()
    tiene_evidencia_etapa_4 = evs_terminadas.exists()
    es_verificador_exclusivo = bool(func_actual and func_actual.es_verificador)
    es_supervisor_delegado = bool(func_actual and (func_actual.es_delegado or func_actual.es_admin))
    puede_revisar_evidencias_aqui = bool(
        es_verificador_exclusivo
        and not act.esta_cerrada_o_finalizada
        and not es_dueno_actividad
        and (not func_actual or act.funcionario_autor_id != func_actual.id)
    )
    # Pestaña por defecto para el funcionario (Pasos 2, 3 y 4 editables; Paso 1 siempre listo)
    if act.etapa_seguimiento <= 1:
        etapa_tab_activa = 2
    elif act.etapa_seguimiento == 2:
        etapa_tab_activa = 3
    else:
        etapa_tab_activa = 4

    return render(request, 'seguimiento_detalle.html', {
        'actividad': act,
        'pasos': pasos,
        'evidencias_problema': evs_problema,
        'evidencias_terminadas': evs_terminadas,
        'evidencias_generales': evs_generales,
        'evidencias_pendientes_count': evidencias_pendientes_count,
        'tiene_evidencia_etapa_4': tiene_evidencia_etapa_4,
        'puede_operar_etapas': bool(puede_operar_etapas and act.etapa_seguimiento < 5),
        'puede_avanzar_operativo': bool(puede_operar_etapas and act.etapa_seguimiento < 5),
        'puede_revisar_evidencias_aqui': puede_revisar_evidencias_aqui,
        'puede_finalizar': bool(puede_revisar_evidencias_aqui and act.puede_dictaminar_final),
        'puede_cerrar_etapa_5': bool(puede_revisar_evidencias_aqui and act.puede_dictaminar_final),
        'es_verificador_exclusivo': es_verificador_exclusivo,
        'es_supervisor_delegado': es_supervisor_delegado,
        'es_dueno_actividad': es_dueno_actividad,
        'responsable_actual_nombre': responsable_actual_nombre,
        'etapa_tab_activa': etapa_tab_activa,
        'meta_tengo_pct': meta_tengo_pct,
        'meta_falta_pct': meta_falta_pct,
        'hoy_iso': timezone.localdate().isoformat(),
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO', 'VERIFICADOR')
def seguimiento_avanzar_view(request, pk):
    if request.method != 'POST':
        return redirect('seguimiento_detalle', pk=pk)

    act = get_object_or_404(
        Actividad.objects.select_related('funcionario_autor', 'responsable_tubo', 'territorio', 'meta_asignada__funcionario'),
        pk=pk
    )
    func_actual = getattr(request.user, 'funcionario', None)
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_verificador = bool(func_actual and func_actual.es_verificador)

    # Soportar tanto 'etapa_objetivo' como 'accion=etapa_X'
    etapa_raw = request.POST.get('etapa_objetivo', '').strip()
    if not etapa_raw:
        accion_raw = request.POST.get('accion', '').strip().lower()
        if accion_raw.startswith('etapa_'):
            etapa_raw = accion_raw.replace('etapa_', '', 1)

    try:
        etapa_objetivo = int(etapa_raw or '0')
    except ValueError:
        messages.error(request, "Etapa de seguimiento inválida.")
        return redirect('seguimiento_detalle', pk=pk)

    fecha_raw = request.POST.get('fecha_etapa', '').strip()
    fecha_etapa = parse_date(fecha_raw) if fecha_raw else timezone.localdate()
    if not fecha_etapa:
        fecha_etapa = timezone.localdate()

    observacion = request.POST.get('observacion', '').strip()
    archivo = request.FILES.get('archivo_evidencia') or request.FILES.get('archivo')

    if archivo:
        try:
            validar_archivo_seguro(archivo, extensiones_permitidas=EXTENSIONES_EVIDENCIA, max_mb=15)
        except ValidationError as exc:
            messages.error(request, exc.messages[0] if getattr(exc, 'messages', None) else str(exc))
            return redirect('seguimiento_detalle', pk=pk)

    # Etapas operativas 2, 3 y 4: SOLO el responsable asignado (independiente del rol)
    if etapa_objetivo in (2, 3, 4):
        if act.esta_cerrada_o_finalizada or act.bloqueada_edicion:
            messages.error(request, f"La solicitud {act.codigo} ya fue cerrada ({act.get_estado_verificacion_display()}) y no permite cambios operativos.")
            return redirect('seguimiento_detalle', pk=pk)
        if act.etapa_seguimiento >= 5:
            messages.info(request, f"La solicitud {act.codigo} ya está en Etapa 5 esperando el cierre final del Verificador.")
            return redirect('seguimiento_detalle', pk=pk)

        if not _es_responsable_actividad(act, func_actual):
            resp_nom = _nombre_responsable_actividad(act)
            registrar_evento_auditoria(
                request, 'Seguridad', 'Acceso Denegado (Propiedad)',
                f"Intento bloqueado de operar Etapa {etapa_objetivo} en {act.codigo} (asignada a {resp_nom}).",
                usuario=func_actual, nivel='ALERTA'
            )
            messages.error(
                request,
                f"No puede trabajar ni subir evidencias en la solicitud {act.codigo} porque está asignada a {resp_nom}."
            )
            return redirect('seguimiento_detalle', pk=pk)

        if etapa_objetivo == 2:
            if not archivo and not act.evidencias.filter(etapa='PROBLEMA').exists():
                messages.error(request, "Para registrar la Etapa 2 debe adjuntar la evidencia fotográfica o documento del problema.")
                return redirect('seguimiento_detalle', pk=pk)

            if archivo:
                Evidencia.objects.create(
                    actividad=act,
                    archivo=archivo,
                    etapa='PROBLEMA',
                    tipo_archivo='Evidencia Problema (Terreno)',
                    autor=func_actual,
                    observacion=observacion or 'Verificación del problema en terreno'
                )
            act.fecha_etapa_2 = fecha_etapa
            act.obs_etapa_2 = observacion or act.obs_etapa_2 or 'Problema verificado en terreno'
            act.etapa_seguimiento = max(act.etapa_seguimiento, 2)
            act.save()

            registrar_evento_auditoria(
                request,
                modulo='Seguimiento',
                accion='Etapa 2 · Evidencia Problema',
                detalle=f"Solicitud {act.codigo}: verificada en terreno el {fecha_etapa.strftime('%d/%m/%Y')}. {act.obs_etapa_2}",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Etapa 2 (Evidencia del Problema) registrada para {act.codigo}.")

        elif etapa_objetivo == 3:
            entidad = request.POST.get('entidad_reparacion', '').strip()
            if not entidad:
                messages.error(request, "Debe indicar la empresa, unidad o área asignada para la reparación/gestión.")
                return redirect('seguimiento_detalle', pk=pk)

            estado_tubo_ant = act.estado_tubo
            act.fecha_etapa_3 = fecha_etapa
            act.entidad_reparacion = entidad
            act.obs_etapa_3 = observacion or f"Asignado a {entidad}"
            if not act.area_apoyo:
                act.area_apoyo = entidad[:120]
            act.etapa_seguimiento = max(act.etapa_seguimiento, 3)
            if act.ingresa_al_tubo and act.estado_tubo == 'PENDIENTE':
                act.estado_tubo = 'EN_PROCESO'
            act.save()

            if act.ingresa_al_tubo and estado_tubo_ant != act.estado_tubo:
                HistorialTubo.objects.create(
                    actividad=act,
                    estado_anterior=estado_tubo_ant,
                    estado_nuevo=act.estado_tubo,
                    responsable_anterior=act.responsable_tubo,
                    responsable_nuevo=act.responsable_tubo,
                    autor=func_actual,
                    motivo_observacion=f"Seguimiento Etapa 3 · Derivado a {entidad}. {observacion}".strip()
                )

            registrar_evento_auditoria(
                request,
                modulo='Seguimiento',
                accion='Etapa 3 · Proceso / Derivación',
                detalle=f"Solicitud {act.codigo} asignada a {entidad} el {fecha_etapa.strftime('%d/%m/%Y')}.",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Etapa 3 (Proceso) registrada: asignada a {entidad}.")

        elif etapa_objetivo == 4:
            if not archivo and not act.evidencias.filter(etapa='TERMINADO').exists():
                messages.error(request, "Para registrar la Etapa 4 debe adjuntar la evidencia del trabajo terminado.")
                return redirect('seguimiento_detalle', pk=pk)

            if archivo:
                Evidencia.objects.create(
                    actividad=act,
                    archivo=archivo,
                    etapa='TERMINADO',
                    tipo_archivo='Evidencia Terminada (Terreno)',
                    autor=func_actual,
                    observacion=observacion or 'Verificación de trabajo terminado en terreno'
                )
            estado_tubo_ant = act.estado_tubo
            act.fecha_etapa_4 = fecha_etapa
            act.obs_etapa_4 = observacion or act.obs_etapa_4 or 'Trabajo verificado como terminado en terreno'
            act.etapa_seguimiento = max(act.etapa_seguimiento, 4)
            if act.estado_verificacion == 'SOLICITUD_ANTECEDENTES':
                act.estado_verificacion = 'PENDIENTE'
            if act.ingresa_al_tubo and act.estado_tubo in ['PENDIENTE', 'EN_PROCESO', 'VENCIDO']:
                act.estado_tubo = 'REALIZADO'
            act.save()

            if act.ingresa_al_tubo and estado_tubo_ant != act.estado_tubo:
                HistorialTubo.objects.create(
                    actividad=act,
                    estado_anterior=estado_tubo_ant,
                    estado_nuevo=act.estado_tubo,
                    responsable_anterior=act.responsable_tubo,
                    responsable_nuevo=act.responsable_tubo,
                    autor=func_actual,
                    motivo_observacion=f"Seguimiento Etapa 4 · Evidencia de término cargada. {observacion}".strip()
                )

            registrar_evento_auditoria(
                request,
                modulo='Seguimiento',
                accion='Etapa 4 · Evidencia Terminada',
                detalle=f"Solicitud {act.codigo}: evidencia terminada registrada el {fecha_etapa.strftime('%d/%m/%Y')}. Lista para cierre.",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Etapa 4 (Evidencia Terminada) registrada. La solicitud {act.codigo} quedó lista para cierre y validación final.")

    # Etapa 5: Bloqueada en Seguimiento — el cierre y dictamen ocurren EXCLUSIVAMENTE en Verificación
    elif etapa_objetivo == 5:
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Seguimiento',
            accion='Intento de Cierre desde Seguimiento Bloqueado',
            detalle=f"Se bloqueó intento de cerrar/dictaminar {act.codigo} desde Seguimiento (acción exclusiva de Bandeja de Verificación).",
            usuario=func_actual,
            nivel='ALERTA',
        )
        messages.error(
            request,
            f"El cierre definitivo y dictamen de {act.codigo} se realizan exclusivamente desde la Bandeja de Verificación por el Verificador."
        )
        return redirect('seguimiento_detalle', pk=pk)
    else:
        messages.error(request, "Etapa de seguimiento no reconocida.")

    return redirect('seguimiento_detalle', pk=pk)


# ==============================================================================
# MÓDULO 2: FLUJO DE COMPROMISOS (TUBO DE GESTIÓN CON REASIGNACIÓN, KANBAN Y RBAC)
# ==============================================================================
def _redirect_tubo_preservando_vista(request, vista_default=''):
    from urllib.parse import urlencode
    params = {}
    vista = (request.POST.get('vista') or request.GET.get('vista') or vista_default or '').strip().lower()
    if vista == 'kanban':
        params['vista'] = 'kanban'
    q_val = (request.POST.get('filtro_q') or '').strip()
    resp_val = (request.POST.get('filtro_responsable') or '').strip()
    est_val = (request.POST.get('filtro_estado') or '').strip()
    vec_val = (request.POST.get('filtro_vecino') or '').strip()
    if q_val:
        params['q'] = q_val
    if resp_val:
        params['responsable'] = resp_val
    if est_val:
        params['estado'] = est_val
    if vec_val:
        params['vecino'] = vec_val
    url = reverse_lazy('tubo_compromisos')
    if params:
        return redirect(f"{url}?{urlencode(params)}")
    return redirect('tubo_compromisos')


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO', 'VERIFICADOR')
def tubo_compromisos_view(request):
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado)
    es_solo_verificador = bool(func_actual and func_actual.es_verificador and not (es_admin or es_delegado or func_actual.es_funcionario_rol))

    _sincronizar_vencidos_tubo()

    metas_propias_qs = (
        AsignacionMeta.objects.filter(funcionario=func_actual, activa=True).select_related('meta', 'trimestre')
        if func_actual else AsignacionMeta.objects.none()
    )

    def _acotar_responsable_tubo(f):
        f.fields['meta_asignada'].queryset = metas_propias_qs
        if not es_admin and not es_delegado:
            f.fields['responsable_tubo'].queryset = (
                Funcionario.objects.filter(id=func_actual.id) if func_actual else Funcionario.objects.none()
            )
            f.fields['responsable_tubo'].empty_label = None
        elif es_delegado and not es_admin and func_actual:
            f.fields['responsable_tubo'].queryset = Funcionario.objects.filter(
                estado='ACTIVO', user__is_superuser=False, delegacion=func_actual.delegacion
            ).order_by('nombres')
        return f

    if request.method == 'POST':
        if es_solo_verificador:
            messages.error(request, "El rol Verificador tiene acceso de solo lectura en el Tubo de Compromisos.")
            return _redirect_tubo_preservando_vista(request)

        form = _acotar_responsable_tubo(CompromisoTuboForm(request.POST))
        if form.is_valid():
            comp = form.save(commit=False)
            if not func_actual or comp.meta_asignada.funcionario_id != func_actual.id:
                messages.error(request, "Solo puede ingresar compromisos vinculados a metas asignadas a usted.")
                return _redirect_tubo_preservando_vista(request)
            comp.funcionario_autor = func_actual
            comp.ingresa_al_tubo = True
            comp.estado_tubo = 'PENDIENTE'
            if not es_admin and not es_delegado:
                comp.responsable_tubo = func_actual
            elif es_delegado and not es_admin and comp.responsable_tubo_id and comp.responsable_tubo.delegacion_id != func_actual.delegacion_id:
                messages.error(request, "Solo puede asignar responsables de su misma delegación.")
                return _redirect_tubo_preservando_vista(request)
            elif not comp.responsable_tubo_id:
                comp.responsable_tubo = func_actual
            comp.save()

            registrar_evento_auditoria(
                request, 'Tubo de Compromisos', 'Ingreso al Tubo',
                f"Se ingresó compromiso {comp.codigo} al tubo (responsable: {comp.responsable_tubo.nombre_completo}).",
                usuario=func_actual, nivel='INFO'
            )
            messages.success(request, f"Compromiso {comp.codigo} ingresado al Tubo exitosamente.")
            return _redirect_tubo_preservando_vista(request)
        else:
            messages.error(request, "Error al registrar el compromiso. Verifique que seleccione una meta asignada a usted y complete los campos.")
    else:
        form = _acotar_responsable_tubo(CompromisoTuboForm(initial={'responsable_tubo': func_actual}))

    q = (request.GET.get('q') or request.GET.get('codigo') or request.GET.get('buscar') or '').strip()
    estado_filtro = request.GET.get('estado', '').strip()
    responsable_filtro = request.GET.get('responsable', '').strip()
    vecino_filtro = request.GET.get('vecino', '').strip()
    vista_actual = (request.GET.get('vista') or request.POST.get('vista') or 'lista').strip().lower()
    if vista_actual not in ('lista', 'kanban'):
        vista_actual = 'lista'

    compromisos_qs = Actividad.objects.filter(ingresa_al_tubo=True).select_related(
        'territorio', 'territorio__delegacion', 'responsable_tubo', 'responsable_tubo__cargo',
        'meta_asignada__meta', 'vecino_solicitante', 'junta_solicitante'
    ).order_by('-id')

    if not es_admin and not es_solo_verificador and func_actual:
        compromisos_qs = compromisos_qs.filter(
            Q(territorio__delegacion=func_actual.delegacion) |
            Q(responsable_tubo__delegacion=func_actual.delegacion) |
            Q(funcionario_autor__delegacion=func_actual.delegacion)
        )

    if q:
        compromisos_qs = compromisos_qs.filter(codigo__icontains=q)

    if responsable_filtro.isdigit():
        compromisos_qs = compromisos_qs.filter(responsable_tubo_id=int(responsable_filtro))
    else:
        responsable_filtro = ''

    if vecino_filtro.isdigit():
        vec_obj = Vecino.objects.filter(id=int(vecino_filtro)).first()
        if vec_obj:
            compromisos_qs = compromisos_qs.filter(
                Q(vecino_solicitante_id=vec_obj.id) |
                Q(solicitante_rut__iexact=vec_obj.rut) |
                Q(solicitante_nombre__iexact=vec_obj.nombre_completo)
            )
        else:
            vecino_filtro = ''
    else:
        vecino_filtro = ''

    if estado_filtro:
        compromisos_qs = compromisos_qs.filter(estado_tubo=estado_filtro)

    compromisos_list = list(compromisos_qs)

    # Agrupación para Vista Tablero Kanban y KPIs en vivo
    kanban_pendientes = [c for c in compromisos_list if c.estado_tubo == 'PENDIENTE']
    kanban_en_proceso = [c for c in compromisos_list if c.estado_tubo == 'EN_PROCESO']
    kanban_realizados = [c for c in compromisos_list if c.estado_tubo in ('REALIZADO', 'CERRADO')]
    kanban_vencidos = [c for c in compromisos_list if c.estado_tubo == 'VENCIDO']
    kanban_no_aplica = [c for c in compromisos_list if c.estado_tubo == 'NO_APLICA']

    total_tubo = len(compromisos_list)
    total_realizados = len(kanban_realizados)
    kanban_kpi = {
        'total': total_tubo,
        'realizados': total_realizados,
        'tasa_resolucion': round((total_realizados / total_tubo) * 100.0, 1) if total_tubo else 0.0,
        'en_proceso': len(kanban_en_proceso),
        'pendientes_alerta': len(kanban_pendientes) + len(kanban_vencidos),
        'solo_pendientes': len(kanban_pendientes),
        'solo_vencidos': len(kanban_vencidos),
        'no_aplica': len(kanban_no_aplica),
    }

    funcionarios_tubo = Funcionario.objects.filter(
        estado='ACTIVO', user__is_superuser=False
    ).select_related('cargo').order_by('nombres', 'apellidos')
    if not es_admin and not es_solo_verificador and func_actual:
        funcionarios_tubo = funcionarios_tubo.filter(delegacion=func_actual.delegacion)

    vecinos_tubo = Vecino.objects.filter(
        activo=True, anonimizado=False, bloqueo_datos=False
    ).select_related('territorio').order_by('nombres', 'apellidos')
    if not es_admin and not es_solo_verificador and func_actual:
        vecinos_tubo = vecinos_tubo.filter(
            Q(territorio__delegacion=func_actual.delegacion) |
            Q(id__in=[c.vecino_solicitante_id for c in compromisos_list if c.vecino_solicitante_id])
        ).distinct()

    estados_tubo_operativos = [
        ('PENDIENTE', 'Pendiente'),
        ('EN_PROCESO', 'En Proceso'),
        ('NO_APLICA', 'No Aplica'),
    ]

    return render(request, 'tubo_compromisos.html', {
        'form': form,
        'compromisos': compromisos_list,
        'kanban_pendientes': kanban_pendientes,
        'kanban_en_proceso': kanban_en_proceso,
        'kanban_realizados': kanban_realizados,
        'kanban_vencidos': kanban_vencidos,
        'kanban_no_aplica': kanban_no_aplica,
        'kanban_kpi': kanban_kpi,
        'vista_actual': vista_actual,
        'estados_tubo': Actividad.ESTADOS_TUBO,
        'estados_tubo_operativos': estados_tubo_operativos,
        'funcionarios_tubo': funcionarios_tubo,
        'vecinos_tubo': vecinos_tubo,
        'q': q,
        'estado_filtro': estado_filtro,
        'responsable_filtro': responsable_filtro,
        'vecino_filtro': vecino_filtro,
        'func_actual_id': func_actual.id if func_actual else None,
        'puede_reasignar_tubo': bool(es_admin or es_delegado),
        'es_solo_verificador': es_solo_verificador,
        'tiene_metas_propias': metas_propias_qs.exists(),
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def cambiar_estado_compromiso(request, pk):
    if request.method == 'POST':
        comp = get_object_or_404(Actividad.objects.select_related('responsable_tubo', 'territorio'), pk=pk, ingresa_al_tubo=True)
        func_actual = getattr(request.user, 'funcionario', None)
        es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
        es_delegado = bool(func_actual and func_actual.es_delegado and not es_admin)
        es_responsable = bool(func_actual and comp.responsable_tubo_id == func_actual.id)

        if comp.esta_cerrada_o_finalizada:
            messages.error(request, f"El compromiso {comp.codigo} ya fue cerrado definitivamente ({comp.get_estado_verificacion_display()}).")
            return _redirect_tubo_preservando_vista(request)

        # Delegado solo opera dentro de su propia delegación
        if es_delegado and func_actual:
            delg_id = func_actual.delegacion_id
            if comp.territorio.delegacion_id != delg_id and comp.responsable_tubo.delegacion_id != delg_id:
                messages.error(request, "No tiene permisos sobre compromisos de otra delegación.")
                return _redirect_tubo_preservando_vista(request)

        nuevo_estado_req = (request.POST.get('nuevo_estado') or '').strip()
        nuevo_resp_id = (request.POST.get('nuevo_responsable') or '').strip()
        observacion = request.POST.get('observacion', '').strip() or 'Actualización en el Tubo de Gestión'

        estado_ant = comp.estado_tubo
        resp_ant = comp.responsable_tubo

        # Regla estricta: SOLO el responsable asignado puede cambiar el estado o registrar avances.
        # Admin/Delegado pueden reasignar un compromiso ajeno a otro funcionario, pero NO trabajar su estado.
        if not es_responsable:
            if not (es_admin or es_delegado):
                registrar_evento_auditoria(
                    request, 'Seguridad', 'Acceso Denegado (Propiedad)',
                    f"Intento bloqueado de modificar compromiso {comp.codigo} asignado a {resp_ant.nombre_completo}.",
                    usuario=func_actual, nivel='ALERTA'
                )
                messages.error(
                    request,
                    f"No puede modificar el compromiso {comp.codigo} porque está asignado a {resp_ant.nombre_completo}."
                )
                return _redirect_tubo_preservando_vista(request)

            # Admin o Delegado sobre compromiso ajeno: SOLO reasignación de responsable
            nuevo_resp = Funcionario.objects.filter(id=nuevo_resp_id, estado='ACTIVO').first() if nuevo_resp_id else None
            if es_delegado and nuevo_resp and nuevo_resp.delegacion_id != func_actual.delegacion_id:
                messages.error(request, "Solo puede reasignar compromisos a funcionarios de su misma delegación.")
                return _redirect_tubo_preservando_vista(request)

            if not nuevo_resp or nuevo_resp.id == resp_ant.id:
                messages.error(
                    request,
                    f"El compromiso {comp.codigo} está asignado a {resp_ant.nombre_completo}. "
                    f"No puede cambiar su estado; seleccione otro funcionario si desea reasignarlo."
                )
                return _redirect_tubo_preservando_vista(request)

            comp.responsable_tubo = nuevo_resp
            comp.avances_observaciones = f"[Reasignado] {observacion}"
            comp.save()

            HistorialTubo.objects.create(
                actividad=comp,
                estado_anterior=estado_ant,
                estado_nuevo=estado_ant,
                responsable_anterior=resp_ant,
                responsable_nuevo=comp.responsable_tubo,
                autor=func_actual,
                motivo_observacion=observacion
            )
            registrar_evento_auditoria(
                request, 'Tubo de Compromisos', 'Reasignación de Responsable',
                f"Compromiso {comp.codigo} reasignado de {resp_ant.nombre_completo} a {comp.responsable_tubo.nombre_completo}. Motivo: {observacion}",
                usuario=func_actual, nivel='INFO'
            )
            messages.success(
                request,
                f"Compromiso {comp.codigo} reasignado a {comp.responsable_tubo.nombre_completo} (el estado permanece en '{comp.get_estado_tubo_display()}')."
            )
            return _redirect_tubo_preservando_vista(request)

        # Si el compromiso está VENCIDO: nadie puede sacarlo manualmente de VENCIDO (solo Admin/Delegado pueden reasignarlo)
        if comp.esta_vencida:
            if (es_admin or es_delegado) and nuevo_resp_id:
                nuevo_resp = Funcionario.objects.filter(id=nuevo_resp_id, estado='ACTIVO').first()
                if es_delegado and nuevo_resp and nuevo_resp.delegacion_id != func_actual.delegacion_id:
                    messages.error(request, "Solo puede reasignar compromisos a funcionarios de su misma delegación.")
                    return _redirect_tubo_preservando_vista(request)
                if nuevo_resp and nuevo_resp.id != resp_ant.id:
                    comp.responsable_tubo = nuevo_resp
                    comp.estado_tubo = 'VENCIDO'
                    comp.avances_observaciones = f"[Reasignado vencido] {observacion}"
                    comp.save()
                    HistorialTubo.objects.create(
                        actividad=comp,
                        estado_anterior=estado_ant,
                        estado_nuevo='VENCIDO',
                        responsable_anterior=resp_ant,
                        responsable_nuevo=comp.responsable_tubo,
                        autor=func_actual,
                        motivo_observacion=observacion
                    )
                    registrar_evento_auditoria(
                        request, 'Tubo de Compromisos', 'Reasignación de Compromiso Vencido',
                        f"Compromiso vencido {comp.codigo} reasignado de {resp_ant.nombre_completo} a {comp.responsable_tubo.nombre_completo}. Motivo: {observacion}",
                        usuario=func_actual, nivel='ADVERTENCIA'
                    )
                    messages.success(request, f"Compromiso vencido {comp.codigo} reasignado a {comp.responsable_tubo.nombre_completo} (permanece en estado Vencido).")
                    return _redirect_tubo_preservando_vista(request)
            registrar_evento_auditoria(
                request, 'Seguridad / Tubo', 'Intento Bloqueado de Alterar Compromiso Vencido',
                f"Se bloqueó intento de cambiar el estado del compromiso vencido {comp.codigo} desde el Tubo.",
                usuario=func_actual, nivel='ADVERTENCIA'
            )
            messages.error(
                request,
                f"El compromiso {comp.codigo} está VENCIDO y no puede cambiar de estado manualmente. Debe ser dictaminado en la Bandeja de Verificación."
            )
            return _redirect_tubo_preservando_vista(request)

        # Si ya está REALIZADO (evidencia Etapa 4 cargada): solo espera dictamen en Verificación (Admin/Delegado pueden reasignar)
        if comp.estado_tubo == 'REALIZADO':
            if (es_admin or es_delegado) and nuevo_resp_id:
                nuevo_resp = Funcionario.objects.filter(id=nuevo_resp_id, estado='ACTIVO').first()
                if nuevo_resp and nuevo_resp.id != resp_ant.id and (es_admin or nuevo_resp.delegacion_id == func_actual.delegacion_id):
                    comp.responsable_tubo = nuevo_resp
                    comp.avances_observaciones = f"[Reasignado] {observacion}"
                    comp.save()
                    HistorialTubo.objects.create(
                        actividad=comp,
                        estado_anterior=estado_ant,
                        estado_nuevo='REALIZADO',
                        responsable_anterior=resp_ant,
                        responsable_nuevo=comp.responsable_tubo,
                        autor=func_actual,
                        motivo_observacion=observacion
                    )
                    registrar_evento_auditoria(
                        request, 'Tubo de Compromisos', 'Reasignación de Responsable',
                        f"Compromiso {comp.codigo} reasignado de {resp_ant.nombre_completo} a {comp.responsable_tubo.nombre_completo}. Motivo: {observacion}",
                        usuario=func_actual, nivel='INFO'
                    )
                    messages.success(request, f"Compromiso {comp.codigo} reasignado a {comp.responsable_tubo.nombre_completo}.")
                    return _redirect_tubo_preservando_vista(request)
            messages.info(request, f"El compromiso {comp.codigo} ya fue marcado como Realizado y está en espera de revisión en Verificación.")
            return _redirect_tubo_preservando_vista(request)

        # El usuario SÍ es el responsable asignado: solo puede operar entre Pendiente, En Proceso y No Aplica
        # (Cerrado es exclusivo del Verificador; Vencido es automático por fecha; Realizado se asigna al cargar Etapa 4)
        estados_tubo_permitidos = {'PENDIENTE', 'EN_PROCESO', 'NO_APLICA'}
        if nuevo_estado_req and nuevo_estado_req not in estados_tubo_permitidos:
            messages.error(
                request,
                "Solo puede cambiar a Pendiente, En Proceso o No Aplica desde el Tubo (el cierre definitivo es exclusivo del Verificador)."
            )
            return _redirect_tubo_preservando_vista(request)
        nuevo_estado = nuevo_estado_req or comp.estado_tubo
        if nuevo_resp_id and (es_admin or es_delegado):
            nuevo_resp = Funcionario.objects.filter(id=nuevo_resp_id, estado='ACTIVO').first()
            if nuevo_resp and (es_admin or nuevo_resp.delegacion_id == func_actual.delegacion_id):
                comp.responsable_tubo = nuevo_resp

        comp.estado_tubo = nuevo_estado
        if observacion:
            comp.avances_observaciones = observacion
        comp.save()

        HistorialTubo.objects.create(
            actividad=comp,
            estado_anterior=estado_ant,
            estado_nuevo=nuevo_estado,
            responsable_anterior=resp_ant,
            responsable_nuevo=comp.responsable_tubo,
            autor=func_actual,
            motivo_observacion=observacion
        )

        if resp_ant != comp.responsable_tubo:
            registrar_evento_auditoria(
                request, 'Tubo de Compromisos', 'Reasignación de Responsable',
                f"Compromiso {comp.codigo} reasignado de {resp_ant.nombre_completo} a {comp.responsable_tubo.nombre_completo} (Estado: '{estado_ant}' → '{nuevo_estado}'). Motivo: {observacion}",
                usuario=func_actual, nivel='INFO'
            )
        else:
            registrar_evento_auditoria(
                request, 'Tubo de Compromisos', 'Actualización de Compromiso',
                f"Compromiso {comp.codigo} actualizado (estado: '{estado_ant}' → '{nuevo_estado}'). Avance/Motivo: {observacion}",
                usuario=func_actual, nivel='INFO'
            )

        messages.success(request, f"Compromiso {comp.codigo} actualizado (Estado: {comp.get_estado_tubo_display()} | Responsable: {comp.responsable_tubo.nombre_completo}).")
    return _redirect_tubo_preservando_vista(request)


# ==============================================================================
# MÓDULO 3: FLUJO DE CARTAS (TUBO DE CARTAS)
# ==============================================================================
_STOPWORDS_BUSQUEDA_ES = {'de', 'del', 'la', 'el', 'los', 'las', 'y', 'e', 'en', 'a', 'al'}


def _normalizar_texto_flexible(texto):
    """Normaliza a minúsculas, sin acentos/diacríticos y sin puntuación para búsqueda flexible."""
    if not texto:
        return ''
    sin_acentos = ''.join(
        ch for ch in unicodedata.normalize('NFD', str(texto))
        if unicodedata.category(ch) != 'Mn'
    ).lower()
    return re.sub(r'[^a-z0-9]+', ' ', sin_acentos).strip()


def _coincide_remitente_flexible(remitente_real, consulta):
    """
    Búsqueda flexible exclusiva sobre el campo remitente:
    - Ignora mayúsculas, acentos y signos de puntuación.
    - Permite buscar con un par de palabras en cualquier orden o fragmentos parciales.
    """
    tokens_raw = [t for t in _normalizar_texto_flexible(consulta).split() if t]
    if not tokens_raw:
        return True
    tokens_sig = [t for t in tokens_raw if t not in _STOPWORDS_BUSQUEDA_ES]
    tokens = tokens_sig or tokens_raw
    rem_norm = _normalizar_texto_flexible(remitente_real)
    return all(tok in rem_norm for tok in tokens)


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def tubo_cartas_view(request):
    func_actual = getattr(request.user, 'funcionario', None)
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)

    def _acotar_form_carta(f):
        if not es_admin and func_actual and func_actual.delegacion_id:
            f.fields['delegacion'].queryset = Delegacion.objects.filter(id=func_actual.delegacion_id)
            f.fields['responsable_seguimiento'].queryset = Funcionario.objects.filter(
                estado='ACTIVO', user__is_superuser=False, delegacion_id=func_actual.delegacion_id
            ).order_by('nombres')
        return f

    if request.method == 'POST':
        form = _acotar_form_carta(TuboCartaForm(request.POST, request.FILES))
        if form.is_valid():
            carta = form.save()
            registrar_evento_auditoria(
                request,
                modulo='Tubo de Cartas',
                accion='Registro de Carta',
                detalle=f"Carta {carta.codigo} (N° {carta.numero_carta}, formato {carta.get_tipo_documento_display()}, remitente: {carta.remitente}) registrada.",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Carta {carta.codigo} (N° {carta.numero_carta}) registrada exitosamente.")
            return redirect('tubo_cartas')
        else:
            messages.error(request, "No se pudo registrar la carta. Revise los campos marcados en el formulario.")
    else:
        form = _acotar_form_carta(TuboCartaForm(initial={
            'delegacion': func_actual.delegacion if func_actual else None,
            'tipo_documento': 'ESCRITA',
        }))

    estado_filtro = request.GET.get('estado', '').strip()
    vecino_filtro = request.GET.get('vecino', '').strip()
    junta_filtro = request.GET.get('junta', '').strip()
    remitente_filtro = request.GET.get('remitente', '').strip()

    cartas = TuboCarta.objects.select_related('delegacion', 'responsable_seguimiento').order_by('-id')
    if not es_admin and func_actual:
        cartas = cartas.filter(delegacion=func_actual.delegacion)
    if estado_filtro:
        cartas = cartas.filter(estado=estado_filtro)

    if vecino_filtro.isdigit():
        vec_obj = Vecino.objects.filter(id=int(vecino_filtro)).first()
        if vec_obj:
            cartas = cartas.filter(
                Q(remitente__icontains=vec_obj.nombre_completo) |
                Q(remitente__icontains=vec_obj.rut) |
                Q(destinatario__icontains=vec_obj.nombre_completo) |
                Q(asunto__icontains=vec_obj.nombre_completo) |
                Q(materia__icontains=vec_obj.nombre_completo)
            )
        else:
            vecino_filtro = ''
    else:
        vecino_filtro = ''

    if junta_filtro.isdigit():
        jjvv_obj = JuntaVecinos.objects.filter(id=int(junta_filtro)).first()
        if jjvv_obj:
            nom_base = jjvv_obj.nombre
            nom_sin_pref = re.sub(r'^(jjvv|junta\s+de\s+vecinos)\s+', '', nom_base, flags=re.IGNORECASE).strip()
            filtro_jjvv = (
                Q(remitente__icontains=nom_base) |
                Q(remitente__icontains=jjvv_obj.codigo) |
                Q(destinatario__icontains=nom_base) |
                Q(asunto__icontains=nom_base) |
                Q(materia__icontains=nom_base)
            )
            if nom_sin_pref and len(nom_sin_pref) >= 3:
                filtro_jjvv |= Q(remitente__icontains=nom_sin_pref) | Q(asunto__icontains=nom_sin_pref)
            cartas = cartas.filter(filtro_jjvv)
        else:
            junta_filtro = ''
    else:
        junta_filtro = ''

    # Buscador normal y flexible SOLO por remitente (sin importar mayúsculas, acentos ni orden de palabras)
    if remitente_filtro:
        cartas = [c for c in cartas if _coincide_remitente_flexible(c.remitente, remitente_filtro)]

    vecinos_cartas = Vecino.objects.filter(
        activo=True, anonimizado=False, bloqueo_datos=False
    ).select_related('territorio').order_by('nombres', 'apellidos')
    juntas_cartas = JuntaVecinos.objects.filter(activa=True).select_related('delegacion', 'territorio').order_by('nombre')
    if not es_admin and func_actual and func_actual.delegacion_id:
        vecinos_cartas = vecinos_cartas.filter(territorio__delegacion_id=func_actual.delegacion_id)
        juntas_cartas = juntas_cartas.filter(delegacion_id=func_actual.delegacion_id)

    return render(request, 'tubo_cartas.html', {
        'form': form,
        'cartas': cartas,
        'estados_carta': TuboCarta.ESTADOS_CARTA,
        'estado_filtro': estado_filtro,
        'vecino_filtro': vecino_filtro,
        'junta_filtro': junta_filtro,
        'remitente_filtro': remitente_filtro,
        'vecinos_cartas': vecinos_cartas,
        'juntas_cartas': juntas_cartas,
        'func_actual_id': func_actual.id if func_actual else None,
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def cambiar_estado_carta(request, pk):
    if request.method == 'POST':
        carta = get_object_or_404(TuboCarta.objects.select_related('responsable_seguimiento'), pk=pk)
        func_actual = getattr(request.user, 'funcionario', None)

        # Regla estricta: solo el responsable asignado a la carta puede actualizar su estado/pronunciamiento
        if not func_actual or carta.responsable_seguimiento_id != func_actual.id:
            registrar_evento_auditoria(
                request, 'Seguridad', 'Acceso Denegado (Propiedad)',
                f"Intento bloqueado de actualizar carta {carta.codigo} asignada a {carta.responsable_seguimiento.nombre_completo}.",
                usuario=func_actual, nivel='ALERTA'
            )
            messages.error(
                request,
                f"No puede trabajar en la carta {carta.codigo} porque está asignada a {carta.responsable_seguimiento.nombre_completo}."
            )
            return redirect('tubo_cartas')

        nuevo_estado = (request.POST.get('nuevo_estado') or '').strip()
        estados_carta_validos = {cod for cod, _ in TuboCarta.ESTADOS_CARTA}
        if nuevo_estado not in estados_carta_validos:
            messages.error(request, "Estado de carta no válido.")
            return redirect('tubo_cartas')
        pronunciamiento = request.POST.get('pronunciamiento', '').strip()

        estado_ant = carta.estado
        carta.estado = nuevo_estado
        if pronunciamiento:
            carta.pronunciamiento = pronunciamiento
        if nuevo_estado in ['FINALIZADA', 'NO_APLICA']:
            carta.fecha_cierre = timezone.now().date()
        carta.save()

        HistorialTubo.objects.create(
            carta=carta,
            estado_anterior=estado_ant,
            estado_nuevo=nuevo_estado,
            autor=func_actual,
            motivo_observacion=pronunciamiento or f"Transición a estado {nuevo_estado}"
        )
        registrar_evento_auditoria(
            request,
            modulo='Tubo de Cartas',
            accion='Actualización de Carta',
            detalle=f"Carta {carta.codigo} (N° {carta.numero_carta}) actualizada: estado '{estado_ant}' → '{nuevo_estado}'. Pronunciamiento: {pronunciamiento or 'Sin pronunciamiento'}",
            usuario=func_actual,
            nivel='INFO',
        )
        messages.success(request, f"Carta {carta.codigo} actualizada al estado '{carta.get_estado_display()}'.")
    return redirect('tubo_cartas')


# ==============================================================================
# MANTENEDORES (CRUD): VECINOS, JUNTAS, HITOS Y FUNCIONARIOS CON RBAC
# ==============================================================================
class VecinoListView(RolesRequeridosMixin, ListView):
    roles_permitidos = ['ADMIN', 'DELEGADO', 'FUNCIONARIO']
    model = Vecino
    template_name = 'crud/vecinos_list.html'
    context_object_name = 'vecinos'

    def get_queryset(self):
        qs = Vecino.objects.select_related('territorio', 'territorio__delegacion').order_by('nombres', 'apellidos')
        vecino_id = self.request.GET.get('vecino', '').strip()
        if vecino_id.isdigit():
            qs = qs.filter(id=int(vecino_id))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['vecinos_filtro'] = Vecino.objects.select_related(
            'territorio', 'territorio__delegacion'
        ).order_by('nombres', 'apellidos')
        vecino_id = self.request.GET.get('vecino', '').strip()
        context['vecino_filtro'] = vecino_id if vecino_id.isdigit() else ''
        return context


class VecinoCreateView(RolesRequeridosMixin, SuccessMessageMixin, CreateView):
    roles_permitidos = ['ADMIN', 'DELEGADO', 'FUNCIONARIO']
    model = Vecino
    form_class = VecinoForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('vecinos_list')
    success_message = "Vecino registrado exitosamente."
    extra_context = {'titulo': 'Registrar Nuevo Vecino', 'url_cancelar': 'vecinos_list'}

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        func = getattr(self.request.user, 'funcionario', None)
        es_admin = bool(func and func.es_admin)
        if not es_admin:
            # Bloqueo temporal ARCOPB es exclusivo del Administrador
            form.fields.pop('bloqueo_datos', None)
            if func and func.delegacion_id:
                form.fields['territorio'].queryset = Territorio.objects.filter(
                    delegacion_id=func.delegacion_id, activo=True
                ).order_by('nombre')
        return form

    def form_valid(self, form):
        resp = super().form_valid(form)
        func = getattr(self.request.user, 'funcionario', None)
        registrar_evento_auditoria(
            self.request,
            modulo='Vecinos',
            accion='Registro de Vecino',
            detalle=f"Se registró al vecino {self.object.nombre_completo} (RUT: {self.object.rut}) en {self.object.territorio.nombre}.",
            usuario=func,
            nivel='INFO',
        )
        return resp


class VecinoUpdateView(RolesRequeridosMixin, SuccessMessageMixin, UpdateView):
    roles_permitidos = ['ADMIN']
    model = Vecino
    form_class = VecinoForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('vecinos_list')
    success_message = "Vecino actualizado exitosamente."
    extra_context = {'titulo': 'Editar Vecino', 'url_cancelar': 'vecinos_list'}

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_superuser:
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Vecinos',
                accion='Acceso Denegado (Solo Superusuario)',
                detalle=f"Intento bloqueado de editar al vecino #{kwargs.get('pk')} desde cuenta no-Superusuario.",
                nivel='ALERTA',
            )
            messages.error(
                request,
                "Por seguridad institucional, los datos de vecinos no pueden ser editados desde el módulo operativo; solo el Superusuario puede modificarlos."
            )
            return redirect('vecinos_list')
        return redirect('admin_sgr_editar', slug='vecinos', pk=kwargs.get('pk'))


class JuntaListView(RolesRequeridosMixin, ListView):
    roles_permitidos = ['ADMIN', 'DELEGADO', 'FUNCIONARIO']
    model = JuntaVecinos
    template_name = 'crud/juntas_list.html'
    context_object_name = 'juntas'

    def get_queryset(self):
        qs = JuntaVecinos.objects.select_related('delegacion', 'territorio').order_by('nombre')
        junta_id = self.request.GET.get('junta', '').strip()
        q = self.request.GET.get('q', '').strip()
        delegacion_id = self.request.GET.get('delegacion', '').strip()
        estado = self.request.GET.get('estado', '').strip()

        if junta_id.isdigit():
            qs = qs.filter(id=int(junta_id))
        if q:
            qs = qs.filter(
                Q(codigo__icontains=q) |
                Q(nombre__icontains=q) |
                Q(direccion__icontains=q) |
                Q(territorio__nombre__icontains=q)
            )
        if delegacion_id:
            qs = qs.filter(delegacion_id=delegacion_id)
        if estado == 'activas':
            qs = qs.filter(activa=True)
        elif estado == 'inactivas':
            qs = qs.filter(activa=False)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['delegaciones'] = Delegacion.objects.filter(activa=True).order_by('nombre')
        context['juntas_filtro'] = JuntaVecinos.objects.select_related('delegacion', 'territorio').order_by('nombre')
        junta_id = self.request.GET.get('junta', '').strip()
        context['junta_filtro'] = junta_id if junta_id.isdigit() else ''
        context['q'] = self.request.GET.get('q', '').strip()
        context['delegacion_filtro'] = self.request.GET.get('delegacion', '').strip()
        context['estado_filtro'] = self.request.GET.get('estado', '').strip()
        context['total_juntas'] = JuntaVecinos.objects.count()
        context['total_activas'] = JuntaVecinos.objects.filter(activa=True).count()
        return context


class JuntaCreateView(RolesRequeridosMixin, SuccessMessageMixin, CreateView):
    roles_permitidos = ['ADMIN', 'DELEGADO', 'FUNCIONARIO']
    model = JuntaVecinos
    form_class = JuntaVecinosForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('juntas_list')
    success_message = "Junta de Vecinos registrada exitosamente."
    extra_context = {'titulo': 'Registrar Junta de Vecinos', 'url_cancelar': 'juntas_list'}

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        func = getattr(self.request.user, 'funcionario', None)
        es_admin = bool(func and func.es_admin)
        if not es_admin and func and func.delegacion_id:
            form.fields['delegacion'].queryset = Delegacion.objects.filter(id=func.delegacion_id)
            form.fields['delegacion'].initial = func.delegacion_id
            form.fields['territorio'].queryset = Territorio.objects.filter(
                delegacion_id=func.delegacion_id, activo=True
            ).order_by('nombre')
        return form

    def form_valid(self, form):
        resp = super().form_valid(form)
        func = getattr(self.request.user, 'funcionario', None)
        registrar_evento_auditoria(
            self.request,
            modulo='Juntas de Vecinos',
            accion='Registro de JJVV',
            detalle=f"Se registró la Junta de Vecinos {self.object.codigo} - {self.object.nombre} ({self.object.territorio.nombre}).",
            usuario=func,
            nivel='INFO',
        )
        return resp


class JuntaUpdateView(RolesRequeridosMixin, SuccessMessageMixin, UpdateView):
    roles_permitidos = ['ADMIN']
    model = JuntaVecinos
    form_class = JuntaVecinosForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('juntas_list')
    success_message = "Junta de Vecinos actualizada exitosamente."
    extra_context = {'titulo': 'Editar Junta de Vecinos', 'url_cancelar': 'juntas_list'}

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_superuser:
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Juntas de Vecinos',
                accion='Acceso Denegado (Solo Superusuario)',
                detalle=f"Intento bloqueado de editar la Junta de Vecinos #{kwargs.get('pk')} desde cuenta no-Superusuario.",
                nivel='ALERTA',
            )
            messages.error(
                request,
                "Por seguridad institucional, los datos de Juntas de Vecinos no pueden ser editados desde el módulo operativo; solo el Superusuario puede modificarlos."
            )
            return redirect('juntas_list')
        return redirect('admin_sgr_editar', slug='juntas-vecinos', pk=kwargs.get('pk'))


class HitoListView(RolesRequeridosMixin, ListView):
    roles_permitidos = ['ADMIN', 'DELEGADO', 'FUNCIONARIO']
    model = Hito
    template_name = 'crud/hitos_list.html'
    context_object_name = 'hitos'

    def get_queryset(self):
        qs = Hito.objects.select_related('delegacion', 'territorio').prefetch_related('responsables').order_by('-id')
        q = (self.request.GET.get('q') or self.request.GET.get('codigo') or '').strip()
        func_id = self.request.GET.get('funcionario', '').strip()
        if q:
            qs = qs.filter(codigo__icontains=q)
        if func_id.isdigit():
            qs = qs.filter(responsables__id=int(func_id)).distinct()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['funcionarios_filtro'] = Funcionario.objects.filter(
            user__is_superuser=False
        ).select_related('cargo').order_by('nombres', 'apellidos')
        context['q'] = (self.request.GET.get('q') or self.request.GET.get('codigo') or '').strip()
        func_id = self.request.GET.get('funcionario', '').strip()
        context['funcionario_filtro'] = func_id if func_id.isdigit() else ''
        return context


class HitoCreateView(RolesRequeridosMixin, SuccessMessageMixin, CreateView):
    roles_permitidos = ['ADMIN', 'DELEGADO']
    model = Hito
    form_class = HitoForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('hitos_list')
    success_message = "Hito programado exitosamente."
    extra_context = {'titulo': 'Programar Nuevo Hito', 'url_cancelar': 'hitos_list'}

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        func = getattr(self.request.user, 'funcionario', None)
        es_admin = self.request.user.is_superuser or bool(func and func.es_admin)
        if not es_admin and func and func.delegacion_id:
            form.fields['delegacion'].queryset = Delegacion.objects.filter(id=func.delegacion_id)
            form.fields['delegacion'].initial = func.delegacion_id
            form.fields['territorio'].queryset = Territorio.objects.filter(
                delegacion_id=func.delegacion_id, activo=True
            ).order_by('nombre')
            form.fields['responsables'].queryset = Funcionario.objects.filter(
                estado='ACTIVO', user__is_superuser=False, delegacion_id=func.delegacion_id
            ).order_by('nombres')
        return form

    def form_valid(self, form):
        resp = super().form_valid(form)
        registrar_evento_auditoria(
            self.request,
            modulo='Hitos Programados',
            accion='Programación de Hito',
            detalle=f"Se programó el hito {self.object.codigo} - {self.object.nombre} ({self.object.territorio.nombre}, {self.object.fecha_inicio.strftime('%d/%m/%Y')} al {self.object.fecha_termino.strftime('%d/%m/%Y')}).",
            nivel='INFO',
        )
        return resp


class HitoUpdateView(RolesRequeridosMixin, SuccessMessageMixin, UpdateView):
    roles_permitidos = ['ADMIN']
    model = Hito
    form_class = HitoForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('hitos_list')
    success_message = "Hito actualizado exitosamente."
    extra_context = {'titulo': 'Editar Hito', 'url_cancelar': 'hitos_list'}

    def form_valid(self, form):
        campos_hito = list(form.fields.keys())
        snap_antes = capturar_estado_objeto(self.get_object(), campos=campos_hito)
        resp = super().form_valid(form)
        resumen_diff = generar_resumen_cambios(snap_antes, self.object, campos=campos_hito)
        registrar_evento_auditoria(
            self.request,
            modulo='Hitos Programados',
            accion='Edición de Hito',
            detalle=f"Se modificó el hito {self.object.codigo} - {self.object.nombre}. {resumen_diff}",
            nivel='INFO',
        )
        return resp


class FuncionarioCreateView(RolesRequeridosMixin, SuccessMessageMixin, CreateView):
    roles_permitidos = ['ADMIN']
    model = Funcionario
    form_class = FuncionarioCreateForm
    template_name = 'crud/form_base.html'
    success_url = reverse_lazy('funcionarios_list')
    extra_context = {'titulo': 'Registrar Nuevo Funcionario', 'url_cancelar': 'funcionarios_list'}

    def form_valid(self, form):
        clave_temporal = generar_clave_temporal_segura(12)

        # Ningún empleado recibe is_staff=True; el panel técnico queda exclusivo para el desarrollador
        user = User.objects.create_user(
            username=form.cleaned_data['username'],
            email=form.cleaned_data['correo'],
            password=clave_temporal,
            first_name=form.cleaned_data['nombres'],
            last_name=form.cleaned_data['apellidos'],
            is_staff=False,
            is_superuser=False,
        )

        roles_seleccionados = form.cleaned_data['roles']

        funcionario = form.save(commit=False)
        funcionario.user = user
        funcionario.estado = 'PENDIENTE'
        funcionario.debe_cambiar_clave = True
        funcionario.save()
        funcionario.roles.set(roles_seleccionados)

        asunto = "Activación de Cuenta Institucional | SGR Municipalidad de La Serena"
        cuerpo = (
            f"Hola {funcionario.nombre_completo},\n\n"
            f"Se ha creado su cuenta en el Sistema de Gestión de Resultados (SGR) de la Ilustre Municipalidad de La Serena.\n\n"
            f"Usuario: {user.username}\n"
            f"Contraseña temporal de un solo uso: {clave_temporal}\n\n"
            f"En su primer ingreso el sistema le solicitará obligatoriamente definir su contraseña personal definitiva.\n\n"
            f"Coordinación de Delegaciones Municipales"
        )
        try:
            enviar_correo_institucional(
                funcionario.correo,
                asunto,
                cuerpo,
                tipo='activacion',
                titulo='Activación de Cuenta Institucional',
                detalles=[
                    {'etiqueta': 'Usuario institucional', 'valor': user.username, 'mono': True},
                    {'etiqueta': 'Contraseña temporal (1 uso)', 'valor': clave_temporal, 'mono': True},
                    {'etiqueta': 'Delegación asignada', 'valor': funcionario.delegacion.nombre, 'mono': False},
                    {'etiqueta': 'Cargo', 'valor': funcionario.cargo.nombre, 'mono': False},
                ],
                titulo_detalles='Credenciales de Primer Acceso',
                boton_texto='Activar Mi Cuenta en el SGR',
            )
            messages.success(self.request, f"Funcionario registrado y credencial temporal enviada al correo {funcionario.correo}.")
        except Exception:
            messages.warning(self.request, f"Funcionario creado. Credencial temporal para {user.username}: {clave_temporal}")

        func_autor = getattr(self.request.user, 'funcionario', None)
        registrar_evento_auditoria(
            self.request,
            modulo='Seguridad / Usuarios',
            accion='Creación de Funcionario',
            detalle=f"Se registró al funcionario {funcionario.nombre_completo} ({funcionario.rut}, usuario: @{user.username}) en estado PENDIENTE (requiere aceptación de Términos y cambio de clave).",
            usuario=func_autor,
            nivel='INFO',
        )

        return super().form_valid(form)


# ==============================================================================
# MÓDULO: REGISTRO Y EDICIÓN DE ACTIVIDADES, EVIDENCIAS Y BANDEJA DEL VERIFICADOR
# ==============================================================================
@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def actividades_list_view(request):
    _sincronizar_vencidos_tubo()
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado)
    es_solo_funcionario = bool(func_actual and func_actual.es_solo_funcionario)

    # Regla estricta: cualquier usuario (independiente de su rol) solo puede registrar actividades en SUS propias metas asignadas
    metas_propias_qs = (
        AsignacionMeta.objects.filter(funcionario=func_actual, activa=True).select_related('meta', 'trimestre')
        if func_actual else AsignacionMeta.objects.none()
    )

    def _acotar_form_actividad(f):
        f.fields['meta_asignada'].queryset = metas_propias_qs
        if not es_admin and not es_delegado:
            f.fields['responsable_tubo'].queryset = (
                Funcionario.objects.filter(id=func_actual.id) if func_actual else Funcionario.objects.none()
            )
            f.fields['responsable_tubo'].empty_label = None
        elif es_delegado and not es_admin and func_actual:
            f.fields['responsable_tubo'].queryset = Funcionario.objects.filter(
                estado='ACTIVO', user__is_superuser=False, delegacion=func_actual.delegacion
            ).order_by('nombres')
        return f

    if request.method == 'POST':
        form = _acotar_form_actividad(ActividadRegistroForm(request.POST, request.FILES))

        if form.is_valid():
            act = form.save(commit=False)
            if not func_actual or act.meta_asignada.funcionario_id != func_actual.id:
                registrar_evento_auditoria(
                    request, 'Seguridad', 'Acceso Denegado (Propiedad)',
                    "Intento bloqueado de registrar actividad sobre una meta asignada a otro funcionario.",
                    usuario=func_actual, nivel='ALERTA'
                )
                messages.error(request, "Solo puede registrar actividades sobre metas asignadas a usted.")
                return redirect('actividades_list')

            act.funcionario_autor = func_actual
            act.estado_verificacion = 'PENDIENTE'
            if act.tipo_solicitante == 'JUNTA' and act.junta_solicitante:
                act.vecino_solicitante = None
                if not act.solicitante_nombre:
                    act.solicitante_nombre = act.junta_solicitante.nombre
            if not es_admin and not es_delegado:
                act.responsable_tubo = func_actual
            elif es_delegado and not es_admin and act.responsable_tubo_id and act.responsable_tubo.delegacion_id != func_actual.delegacion_id:
                messages.error(request, "Solo puede asignar responsables de su misma delegación.")
                return redirect('actividades_list')
            elif not act.responsable_tubo_id:
                act.responsable_tubo = func_actual
            act.save()

            archivo = form.cleaned_data.get('archivo_evidencia')
            if archivo:
                obs_ev = form.cleaned_data.get('observacion_evidencia') or 'Evidencia inicial del problema'
                Evidencia.objects.create(
                    actividad=act,
                    archivo=archivo,
                    etapa='PROBLEMA',
                    tipo_archivo='Evidencia Problema (Inicial)',
                    autor=func_actual,
                    observacion=obs_ev
                )
                act.etapa_seguimiento = 2
                act.fecha_etapa_2 = timezone.localdate()
                act.obs_etapa_2 = obs_ev
                act.save()

            registrar_evento_auditoria(
                request, 'Actividades', 'Registro de Actividad',
                f"Se registró la actividad {act.codigo} asociada a la meta {act.meta_asignada.meta.codigo}",
                usuario=func_actual, nivel='INFO'
            )
            messages.success(request, f"Actividad {act.codigo} registrada correctamente. Puede continuar su avance en Seguimiento.")
            return redirect('actividades_list')
        else:
            messages.error(request, "Error al registrar la actividad. Verifique que seleccione una meta asignada a usted y revise los campos.")
    else:
        form = _acotar_form_actividad(ActividadRegistroForm(initial={'responsable_tubo': func_actual}))

    estado_filtro = request.GET.get('estado', '').strip()
    q = (request.GET.get('q') or request.GET.get('codigo') or '').strip()
    funcionario_filtro = request.GET.get('funcionario', '').strip()
    vecino_filtro = request.GET.get('vecino', '').strip()

    actividades_qs = Actividad.objects.select_related(
        'funcionario_autor', 'funcionario_autor__cargo',
        'responsable_tubo', 'responsable_tubo__cargo',
        'meta_asignada__meta', 'meta_asignada__funcionario',
        'hito', 'territorio', 'verificado_por', 'vecino_solicitante', 'junta_solicitante'
    ).prefetch_related('evidencias').order_by('-id')

    if es_solo_funcionario:
        actividades_qs = actividades_qs.filter(Q(funcionario_autor=func_actual) | Q(responsable_tubo=func_actual))
    elif es_delegado and not es_admin and func_actual:
        actividades_qs = actividades_qs.filter(
            Q(funcionario_autor__delegacion=func_actual.delegacion) |
            Q(responsable_tubo__delegacion=func_actual.delegacion) |
            Q(territorio__delegacion=func_actual.delegacion)
        )
    actividades = actividades_qs

    if estado_filtro:
        actividades = actividades.filter(estado_verificacion=estado_filtro)
    if q:
        actividades = actividades.filter(codigo__icontains=q)
    if funcionario_filtro.isdigit():
        actividades = actividades.filter(
            Q(funcionario_autor_id=int(funcionario_filtro)) |
            Q(responsable_tubo_id=int(funcionario_filtro))
        )
    else:
        funcionario_filtro = ''
    if vecino_filtro.isdigit():
        vec_obj = Vecino.objects.filter(id=int(vecino_filtro)).first()
        if vec_obj:
            actividades = actividades.filter(
                Q(vecino_solicitante_id=vec_obj.id) |
                Q(solicitante_rut__iexact=vec_obj.rut) |
                Q(solicitante_nombre__iexact=vec_obj.nombre_completo)
            )
        else:
            vecino_filtro = ''
    else:
        vecino_filtro = ''

    actividades = list(actividades)
    for _a in actividades:
        _a.puede_trabajar_actual = _es_responsable_actividad(_a, func_actual)
        _a.responsable_trabajo_nombre = _nombre_responsable_actividad(_a)

    funcionarios_filtro = Funcionario.objects.filter(
        user__is_superuser=False
    ).select_related('cargo').order_by('nombres', 'apellidos')
    if es_solo_funcionario and func_actual:
        funcionarios_filtro = funcionarios_filtro.filter(id=func_actual.id)
    elif es_delegado and not es_admin and func_actual:
        funcionarios_filtro = funcionarios_filtro.filter(delegacion=func_actual.delegacion)

    vecinos_qs = Vecino.objects.filter(activo=True, anonimizado=False, bloqueo_datos=False).select_related('territorio').order_by('rut')
    vecinos_filtro = Vecino.objects.filter(
        activo=True, anonimizado=False, bloqueo_datos=False
    ).select_related('territorio').order_by('nombres', 'apellidos')
    if not es_admin and func_actual and func_actual.delegacion_id:
        vecinos_filtro = vecinos_filtro.filter(
            Q(territorio__delegacion_id=func_actual.delegacion_id) |
            Q(id__in=[a.vecino_solicitante_id for a in actividades if a.vecino_solicitante_id])
        ).distinct()

    vecinos_datos = [
        {
            'id': v.id,
            'rut': v.rut,
            'nombre': v.nombre_completo,
            'telefono': v.telefono or '',
            'direccion': v.direccion or '',
            'territorio_id': v.territorio_id or '',
        }
        for v in vecinos_qs
    ]

    juntas_qs = JuntaVecinos.objects.filter(activa=True).select_related('territorio').order_by('nombre')
    juntas_datos = [
        {
            'id': j.id,
            'codigo': j.codigo,
            'nombre': j.nombre,
            'direccion': j.direccion or '',
            'territorio_id': j.territorio_id or '',
        }
        for j in juntas_qs
    ]

    return render(request, 'actividades_list.html', {
        'form': form,
        'form_evidencia': SubirEvidenciaForm(),
        'actividades': actividades,
        'estados_verificacion': Actividad.ESTADOS_VERIFICACION,
        'funcionarios_filtro': funcionarios_filtro,
        'vecinos_filtro': vecinos_filtro,
        'estado_filtro': estado_filtro,
        'funcionario_filtro': funcionario_filtro,
        'vecino_filtro': vecino_filtro,
        'q': q,
        'vecinos_datos': vecinos_datos,
        'juntas_datos': juntas_datos,
        'territorios_modal': Territorio.objects.filter(activo=True).order_by('nombre'),
        'tiene_metas_propias': metas_propias_qs.exists(),
    })


@roles_requeridos('ADMIN')
def actividad_editar_view(request, pk):
    act = get_object_or_404(Actividad.objects.select_related('funcionario_autor', 'meta_asignada'), pk=pk)
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)
    es_delegado = bool(func_actual and func_actual.es_delegado)
    es_solo_funcionario = bool(func_actual and func_actual.es_solo_funcionario)

    if act.bloqueada_edicion:
        messages.error(request, f"La actividad {act.codigo} ya fue aprobada y está bloqueada contra ediciones.")
        return redirect('actividades_list')

    if es_solo_funcionario and act.funcionario_autor != func_actual:
        messages.error(request, "No puede editar actividades registradas por otro funcionario.")
        return redirect('actividades_list')

    if es_delegado and not es_admin and func_actual and act.funcionario_autor.delegacion != func_actual.delegacion:
        messages.error(request, "No puede editar actividades de otra delegación.")
        return redirect('actividades_list')

    if request.method == 'POST':
        form = ActividadEditarForm(request.POST, instance=act)
        if es_solo_funcionario:
            form.fields['meta_asignada'].queryset = AsignacionMeta.objects.filter(
                Q(funcionario=func_actual, activa=True) | Q(pk=act.meta_asignada_id)
            )
        elif es_delegado and not es_admin and func_actual:
            form.fields['meta_asignada'].queryset = AsignacionMeta.objects.filter(
                Q(funcionario__delegacion=func_actual.delegacion, activa=True) | Q(pk=act.meta_asignada_id)
            )

        if form.is_valid():
            campos_act = list(form.fields.keys())
            snap_antes = capturar_estado_objeto(act, campos=campos_act)
            act_editada = form.save()
            resumen_diff = generar_resumen_cambios(snap_antes, act_editada, campos=campos_act)
            registrar_evento_auditoria(
                request,
                modulo='Actividades',
                accion='Edición de Actividad',
                detalle=f"Se editó la actividad {act_editada.codigo} ({act_editada.tipo_actividad}). {resumen_diff}",
                usuario=func_actual,
                nivel='INFO',
            )
            messages.success(request, f"Actividad {act_editada.codigo} actualizada correctamente.")
            return redirect('actividades_list')
    else:
        form = ActividadEditarForm(instance=act)
        if es_solo_funcionario:
            form.fields['meta_asignada'].queryset = AsignacionMeta.objects.filter(
                Q(funcionario=func_actual, activa=True) | Q(pk=act.meta_asignada_id)
            )
        elif es_delegado and not es_admin and func_actual:
            form.fields['meta_asignada'].queryset = AsignacionMeta.objects.filter(
                Q(funcionario__delegacion=func_actual.delegacion, activa=True) | Q(pk=act.meta_asignada_id)
            )

    return render(request, 'crud/form_base.html', {
        'form': form,
        'titulo': f"Editar Actividad · {act.codigo}",
        'url_cancelar': 'actividades_list',
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def vecino_registro_rapido_view(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido.'})

    nombre_completo = request.POST.get('nombre_completo', '').strip()
    rut = request.POST.get('rut', '').strip()
    telefono = request.POST.get('telefono', '').strip()
    direccion = request.POST.get('direccion', '').strip()
    territorio_id = request.POST.get('territorio_id', '').strip()

    if not nombre_completo:
        return JsonResponse({'ok': False, 'error': 'Debe ingresar el nombre completo del vecino.'})
    if not rut:
        return JsonResponse({'ok': False, 'error': 'Debe ingresar el RUT del vecino.'})
    if not telefono:
        return JsonResponse({'ok': False, 'error': 'Debe ingresar el número de teléfono del vecino.'})
    if not direccion:
        return JsonResponse({'ok': False, 'error': 'Debe ingresar la dirección obligatoria del vecino.'})

    rut_norm = ''.join(c for c in rut.upper() if c.isalnum())
    if len(rut_norm) < 7:
        return JsonResponse({'ok': False, 'error': 'El RUT ingresado no parece válido.'})

    for rut_existente in Vecino.objects.values_list('rut', flat=True):
        if ''.join(c for c in (rut_existente or '').upper() if c.isalnum()) == rut_norm:
            return JsonResponse({'ok': False, 'error': f'Ya existe un vecino registrado con el RUT {rut_existente}.'})

    territorio = Territorio.objects.filter(id=territorio_id).first() if territorio_id else None
    if not territorio:
        func_actual = getattr(request.user, 'funcionario', None)
        if func_actual and func_actual.delegacion:
            territorio = Territorio.objects.filter(delegacion=func_actual.delegacion, activo=True).first()
        if not territorio:
            territorio = Territorio.objects.filter(activo=True).first()

    if not territorio:
        return JsonResponse({'ok': False, 'error': 'Debe seleccionar un territorio válido.'})

    partes = nombre_completo.split(None, 1)
    nombres = partes[0]
    apellidos = partes[1] if len(partes) > 1 else ''

    vecino = Vecino.objects.create(
        rut=rut,
        nombres=nombres,
        apellidos=apellidos,
        telefono=telefono,
        correo='',
        direccion=direccion,
        territorio=territorio,
        activo=True,
    )

    func_actual = getattr(request.user, 'funcionario', None)
    registrar_evento_auditoria(
        request,
        modulo='Vecinos',
        accion='Registro Rápido de Vecino',
        detalle=f"Se registró al vecino {vecino.nombre_completo} (RUT: {vecino.rut}, Dir: {vecino.direccion}) desde el formulario de actividades.",
        usuario=func_actual,
        nivel='INFO',
    )

    return JsonResponse({
        'ok': True,
        'vecino': {
            'id': vecino.id,
            'rut': vecino.rut,
            'nombre': vecino.nombre_completo,
            'telefono': vecino.telefono or '',
            'direccion': vecino.direccion or '',
            'territorio_id': vecino.territorio_id or '',
        }
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def adjuntar_evidencia_view(request, pk):
    act = get_object_or_404(
        Actividad.objects.select_related('funcionario_autor', 'responsable_tubo', 'territorio', 'meta_asignada__funcionario'),
        pk=pk
    )
    func_actual = getattr(request.user, 'funcionario', None)

    # Regla estricta: independiente del rol, SOLO el funcionario asignado puede subir evidencias o cambiar etapas 1-4
    if not _es_responsable_actividad(act, func_actual):
        resp_nom = _nombre_responsable_actividad(act)
        registrar_evento_auditoria(
            request, 'Seguridad', 'Acceso Denegado (Propiedad)',
            f"Intento bloqueado de subir evidencia/cambiar etapa en {act.codigo} (trabajo asignado a {resp_nom}).",
            usuario=func_actual, nivel='ALERTA'
        )
        messages.error(
            request,
            f"No puede subir evidencias ni modificar la etapa de {act.codigo} porque está asignada a {resp_nom}."
        )
        return redirect('actividades_list')

    if act.esta_cerrada_o_finalizada:
        messages.error(request, f"La actividad {act.codigo} ya fue cerrada y se encuentra bloqueada contra modificaciones.")
        return redirect('actividades_list')
    if act.etapa_seguimiento == 5 and act.estado_verificacion == 'PENDIENTE':
        messages.info(
            request,
            f"La actividad {act.codigo} ya tuvo su Etapa 4 aprobada y está en Etapa 5 esperando el cierre final del Verificador."
        )
        return redirect('actividades_list')

    if request.method == 'POST':
        etapa_seg_raw = request.POST.get('etapa_seguimiento', '').strip()
        etapa_seg_nueva = None
        if etapa_seg_raw:
            try:
                etapa_seg_nueva = int(etapa_seg_raw)
            except ValueError:
                etapa_seg_nueva = -1
            # Regla estricta en servidor: Etapa 1 ya queda lista al crear; solo Etapas 2, 3 y 4 son editables
            if etapa_seg_nueva not in (2, 3, 4):
                messages.error(
                    request,
                    "Etapa de seguimiento inválida. La Etapa 1 (Entrada) ya queda completada al ingresar la actividad; "
                    "solo puede modificar las Etapas 2, 3 o 4 (la Etapa 5 es exclusiva del Verificador)."
                )
                return redirect('actividades_list')

        archivo_subido = request.FILES.get('archivo')
        observacion = request.POST.get('observacion', '').strip()
        etapa_anterior = act.etapa_seguimiento
        estado_tubo_anterior = act.estado_tubo
        hoy = timezone.localdate()

        ev = None
        if archivo_subido:
            form = SubirEvidenciaForm(request.POST, request.FILES)
            if not form.is_valid():
                error_txt = "Archivo inválido. Verifique que sea imagen/PDF/Office permitido y pese menos de 15 MB."
                if form.errors:
                    primer_err = next(iter(form.errors.values()))
                    if primer_err:
                        error_txt = primer_err[0]
                messages.error(request, error_txt)
                return redirect('actividades_list')
            ev = form.save(commit=False)
            ev.actividad = act
            ev.autor = func_actual
            ev.save()

        cambio_etapa = (etapa_seg_nueva is not None and etapa_seg_nueva != etapa_anterior)

        if not ev and not cambio_etapa and not observacion:
            messages.warning(
                request,
                f"Para guardar en {act.codigo}, adjunte un archivo de evidencia o cambie la etapa de seguimiento (1 a 4)."
            )
            return redirect('actividades_list')

        # Aplicar etapa de seguimiento seleccionada (1 a 4)
        if etapa_seg_nueva in (2, 3, 4):
            act.etapa_seguimiento = etapa_seg_nueva
            if etapa_seg_nueva == 2:
                if not act.fecha_etapa_2:
                    act.fecha_etapa_2 = hoy
                if observacion:
                    act.obs_etapa_2 = observacion
            elif etapa_seg_nueva == 3:
                if not act.fecha_etapa_3:
                    act.fecha_etapa_3 = hoy
                if observacion:
                    act.obs_etapa_3 = observacion
                if act.ingresa_al_tubo and act.estado_tubo == 'PENDIENTE':
                    act.estado_tubo = 'EN_PROCESO'
            elif etapa_seg_nueva == 4:
                if not act.fecha_etapa_4:
                    act.fecha_etapa_4 = hoy
                if observacion:
                    act.obs_etapa_4 = observacion
                if act.ingresa_al_tubo and act.estado_tubo in ['PENDIENTE', 'EN_PROCESO', 'VENCIDO']:
                    act.estado_tubo = 'REALIZADO'
        elif ev:
            # Respaldo de compatibilidad si no se envió etapa_seguimiento
            if ev.etapa == 'PROBLEMA' and act.etapa_seguimiento < 2:
                act.etapa_seguimiento = 2
                act.fecha_etapa_2 = hoy
                if ev.observacion:
                    act.obs_etapa_2 = ev.observacion
            elif ev.etapa == 'TERMINADO' and act.etapa_seguimiento < 4:
                act.etapa_seguimiento = 4
                act.fecha_etapa_4 = hoy
                if ev.observacion:
                    act.obs_etapa_4 = ev.observacion

        if (ev or cambio_etapa) and act.estado_verificacion == 'SOLICITUD_ANTECEDENTES':
            act.estado_verificacion = 'PENDIENTE'

        act.save()

        if act.ingresa_al_tubo and estado_tubo_anterior != act.estado_tubo:
            HistorialTubo.objects.create(
                actividad=act,
                estado_anterior=estado_tubo_anterior,
                estado_nuevo=act.estado_tubo,
                responsable_anterior=act.responsable_tubo,
                responsable_nuevo=act.responsable_tubo,
                autor=func_actual,
                motivo_observacion=(
                    f"Actualización desde Actividades a Etapa {act.etapa_seguimiento}/5. {observacion}"
                ).strip(),
            )

        if ev and cambio_etapa:
            registrar_evento_auditoria(
                request, 'Evidencias', 'Carga de Evidencia y Etapa',
                f"Evidencia {ev.codigo} ({ev.get_etapa_display()}) adjuntada a {act.codigo}; "
                f"etapa actualizada de {etapa_anterior}/5 a {act.etapa_seguimiento}/5.",
                usuario=func_actual, nivel='INFO'
            )
            messages.success(
                request,
                f"Evidencia {ev.codigo} adjuntada y etapa de {act.codigo} actualizada a "
                f"Etapa {act.etapa_seguimiento}/5 ({act.get_etapa_seguimiento_display()})."
            )
        elif ev:
            registrar_evento_auditoria(
                request, 'Evidencias', 'Carga de Evidencia',
                f"Se adjuntó evidencia {ev.codigo} ({ev.get_etapa_display()}) a la actividad {act.codigo} "
                f"(Etapa {act.etapa_seguimiento}/5).",
                usuario=func_actual, nivel='INFO'
            )
            messages.success(
                request,
                f"Evidencia {ev.codigo} adjuntada correctamente a la actividad {act.codigo} (Etapa {act.etapa_seguimiento}/5)."
            )
        else:
            registrar_evento_auditoria(
                request, 'Seguimiento', 'Actualización de Etapa',
                f"Actividad {act.codigo} actualizada desde Actividades de Etapa {etapa_anterior}/5 "
                f"a Etapa {act.etapa_seguimiento}/5 ({act.get_etapa_seguimiento_display()}). {observacion}".strip(),
                usuario=func_actual, nivel='INFO'
            )
            messages.success(
                request,
                f"Etapa de seguimiento de {act.codigo} actualizada a "
                f"Etapa {act.etapa_seguimiento}/5 ({act.get_etapa_seguimiento_display()})."
            )

    return redirect('actividades_list')


@roles_requeridos('ADMIN', 'VERIFICADOR')
def bandeja_verificacion_view(request):
    _sincronizar_vencidos_tubo()
    func_actual = getattr(request.user, 'funcionario', None)
    es_verificador_exclusivo = bool(func_actual and func_actual.es_verificador)

    q_filtro = request.GET.get('q', '').strip()
    estado_filtro = request.GET.get('estado', 'PENDIENTE')
    funcionario_filtro = request.GET.get('funcionario', '')

    actividades = Actividad.objects.select_related(
        'funcionario_autor', 'responsable_tubo', 'meta_asignada__meta', 'hito', 'territorio',
        'verificado_por', 'junta_solicitante'
    ).prefetch_related('evidencias', 'evidencias__revisado_por').order_by('-fecha_registro')

    if q_filtro:
        # Si busca explícitamente por un código (ej. AC-0030) sin haber cambiado el estado, buscar en todos los estados si corresponde
        if 'estado' not in request.GET and q_filtro.upper().startswith('AC-'):
            estado_filtro = 'TODOS'
        actividades = actividades.filter(
            Q(codigo__icontains=q_filtro) |
            Q(funcionario_autor__nombres__icontains=q_filtro) |
            Q(funcionario_autor__apellidos__icontains=q_filtro) |
            Q(responsable_tubo__nombres__icontains=q_filtro) |
            Q(responsable_tubo__apellidos__icontains=q_filtro) |
            Q(meta_asignada__meta__codigo__icontains=q_filtro) |
            Q(meta_asignada__meta__nombre__icontains=q_filtro) |
            Q(solicitante_nombre__icontains=q_filtro) |
            Q(tipo_actividad__icontains=q_filtro)
        )

    if estado_filtro and estado_filtro != 'TODOS':
        actividades = actividades.filter(estado_verificacion=estado_filtro)
    if funcionario_filtro:
        actividades = actividades.filter(
            Q(funcionario_autor_id=funcionario_filtro) | Q(responsable_tubo_id=funcionario_filtro)
        )

    resumen = {
        'pendientes': Actividad.objects.filter(estado_verificacion='PENDIENTE').count(),
        'ponderan': Actividad.objects.filter(estado_verificacion='APROBADA_PONDERA').count(),
        'no_ponderan': Actividad.objects.filter(estado_verificacion='APROBADA_NO_PONDERA').count(),
        'antecedentes': Actividad.objects.filter(estado_verificacion='SOLICITUD_ANTECEDENTES').count(),
        'rechazadas': Actividad.objects.filter(estado_verificacion='RECHAZADA').count(),
    }

    return render(request, 'verificacion_bandeja.html', {
        'actividades': actividades,
        'estados_verificacion': Actividad.ESTADOS_VERIFICACION,
        'estado_filtro': estado_filtro,
        'funcionario_filtro': funcionario_filtro,
        'q': q_filtro,
        'es_verificador_exclusivo': es_verificador_exclusivo,
        'funcionarios': Funcionario.objects.filter(user__is_superuser=False).order_by('nombres'),
        'resumen': resumen,
    })


def _redirect_bandeja_con_filtros(request, actividad_id=None):
    from urllib.parse import urlencode
    origen = (request.POST.get('next') or '').strip()
    if origen == 'seguimiento_detalle' and actividad_id:
        return redirect('seguimiento_detalle', pk=actividad_id)
    params = {}
    est = (request.POST.get('filtro_estado') or '').strip()
    func_id = (request.POST.get('filtro_funcionario') or '').strip()
    q_val = (request.POST.get('filtro_q') or '').strip()
    if est:
        params['estado'] = est
    if func_id:
        params['funcionario'] = func_id
    if q_val:
        params['q'] = q_val
    url = reverse_lazy('bandeja_verificacion')
    if params:
        return redirect(f"{url}?{urlencode(params)}")
    return redirect('bandeja_verificacion')


@roles_requeridos('ADMIN', 'VERIFICADOR')
def dictaminar_evidencia_view(request, pk):
    if request.method == 'POST':
        ev = get_object_or_404(Evidencia.objects.select_related('actividad'), pk=pk)
        act = ev.actividad
        func_verificador = getattr(request.user, 'funcionario', None)

        if not (func_verificador and func_verificador.es_verificador):
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Verificación',
                accion='Dictamen de Evidencia Denegado (Solo Verificador)',
                detalle=f"Usuario {request.user.username} intentó revisar evidencia {ev.codigo} sin rol Verificador.",
                usuario=func_verificador,
                nivel='ALERTA',
            )
            messages.error(request, "Solo el perfil Verificador puede aprobar, observar o rechazar evidencias.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if _es_responsable_actividad(act, func_verificador) or act.funcionario_autor_id == func_verificador.id:
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Verificación',
                accion='Auto-Verificación Bloqueada',
                detalle=f"Se bloqueó intento de {func_verificador.nombre_completo} de revisar su propia evidencia {ev.codigo}.",
                usuario=func_verificador,
                nivel='ALERTA',
            )
            messages.error(request, "No puede revisar ni aprobar evidencias de una actividad propia.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if act.esta_cerrada_o_finalizada:
            messages.warning(request, f"La actividad {act.codigo} ya está cerrada y no admite cambios en sus evidencias.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if ev.estado_revision in ('APROBADA', 'RECHAZADA'):
            messages.warning(
                request,
                f"La evidencia {ev.codigo} ya fue marcada como '{ev.get_estado_revision_display()}' "
                f"y quedó cerrada; no puede volver a aprobarse ni rechazarse."
            )
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        accion_ev = (request.POST.get('accion_evidencia') or '').strip()
        observacion_rev = (request.POST.get('observacion_revision') or '').strip()

        if accion_ev not in ('APROBADA', 'OBSERVADA', 'RECHAZADA'):
            messages.error(request, "Acción de revisión de evidencia no válida.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if ev.estado_revision == 'OBSERVADA' and accion_ev == 'OBSERVADA':
            messages.warning(
                request,
                f"La evidencia {ev.codigo} ya se encuentra observada; solo puede aprobarla o rechazarla."
            )
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if accion_ev in ('OBSERVADA', 'RECHAZADA') and not observacion_rev:
            messages.error(
                request,
                f"Debe escribir una observación indicando el motivo al observar o rechazar la evidencia {ev.codigo}."
            )
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        ev.estado_revision = accion_ev
        ev.observacion_revision = observacion_rev
        ev.revisado_por = func_verificador
        ev.fecha_revision = timezone.now()
        ev.save(update_fields=['estado_revision', 'observacion_revision', 'revisado_por', 'fecha_revision'])

        act.refresh_from_db()
        msg_extra = ""

        if accion_ev in ('APROBADA', 'RECHAZADA'):
            if accion_ev == 'RECHAZADA' and observacion_rev:
                act.observacion_verificador = f"[{ev.codigo} rechazada] {observacion_rev}"

            if act.todas_evidencias_previas_revisadas:
                hoy = timezone.localdate()
                act.etapa_seguimiento = 5
                if not act.fecha_etapa_4:
                    act.fecha_etapa_4 = hoy
                if act.estado_verificacion == 'SOLICITUD_ANTECEDENTES':
                    act.estado_verificacion = 'PENDIENTE'
                act.save(update_fields=['etapa_seguimiento', 'fecha_etapa_4', 'estado_verificacion', 'observacion_verificador'])
                msg_extra = (
                    f" Todas las evidencias de las 4 etapas anteriores fueron aprobadas o rechazadas: "
                    f"{act.codigo} avanzó a Etapa 5 y quedó habilitada para cierre definitivo."
                )
            else:
                if accion_ev == 'RECHAZADA' and observacion_rev:
                    act.save(update_fields=['observacion_verificador'])
                pendientes_rest = act.evidencias.filter(estado_revision__in=['PENDIENTE', 'OBSERVADA']).count()
                if act.etapa_seguimiento < 4 or not act.evidencias.filter(etapa='TERMINADO').exists():
                    msg_extra = (
                        f" {act.codigo} permanece en Etapa {act.etapa_seguimiento}/5; "
                        f"se habilitará el cierre en Etapa 5 cuando el funcionario complete hasta la Etapa 4 y se revisen todas sus evidencias."
                    )
                elif pendientes_rest > 0:
                    msg_extra = (
                        f" Aún quedan {pendientes_rest} evidencia(s) pendiente(s) o observada(s) en etapas anteriores "
                        f"antes de pasar a Etapa 5."
                    )
        elif accion_ev == 'OBSERVADA':
            if act.estado_verificacion == 'PENDIENTE':
                act.estado_verificacion = 'SOLICITUD_ANTECEDENTES'
            if act.etapa_seguimiento == 5:
                act.etapa_seguimiento = 4
            if observacion_rev:
                act.observacion_verificador = f"[{ev.codigo}] {observacion_rev}"
            act.save(update_fields=['estado_verificacion', 'etapa_seguimiento', 'observacion_verificador'])
            msg_extra = f" Se solicitaron antecedentes sobre {ev.codigo}; la actividad sigue abierta en Etapa {act.etapa_seguimiento}/5."

        registrar_evento_auditoria(
            request,
            modulo='Verificación',
            accion=f"Revisión Evidencia ({ev.get_estado_revision_display()})",
            detalle=(
                f"Evidencia {ev.codigo} ({ev.get_etapa_display()}) de {act.codigo} marcada como "
                f"'{ev.get_estado_revision_display()}'.{msg_extra} Obs: {observacion_rev or 'Sin observaciones'}"
            ),
            usuario=func_verificador,
            nivel='INFO',
        )
        messages.success(
            request,
            f"Evidencia {ev.codigo} marcada como '{ev.get_estado_revision_display()}'.{msg_extra}"
        )
        return _redirect_bandeja_con_filtros(request, actividad_id=act.id)
    return _redirect_bandeja_con_filtros(request)


@roles_requeridos('ADMIN', 'VERIFICADOR')
def dictaminar_actividad_view(request, pk):
    if request.method == 'POST':
        act = get_object_or_404(Actividad.objects.prefetch_related('evidencias'), pk=pk)
        func_verificador = getattr(request.user, 'funcionario', None)

        if not (func_verificador and func_verificador.es_verificador):
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Verificación',
                accion='Dictamen Denegado (Solo Verificador)',
                detalle=f"Usuario {request.user.username} intentó dictaminar {act.codigo} sin rol Verificador.",
                usuario=func_verificador,
                nivel='ALERTA',
            )
            messages.error(request, "Solo el perfil Verificador puede emitir dictámenes o cerrar actividades.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if _es_responsable_actividad(act, func_verificador) or act.funcionario_autor_id == func_verificador.id:
            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Verificación',
                accion='Auto-Verificación Bloqueada',
                detalle=f"Se bloqueó intento de {func_verificador.nombre_completo} de dictaminar su propia actividad {act.codigo}.",
                usuario=func_verificador,
                nivel='ALERTA',
            )
            messages.error(request, "No puede dictaminar una actividad propia.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if act.esta_cerrada_o_finalizada:
            messages.warning(request, f"La actividad {act.codigo} ya fue dictaminada y cerrada anteriormente ({act.get_estado_verificacion_display()}).")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if not act.puede_dictaminar_final:
            messages.error(
                request,
                f"No puede cerrar {act.codigo} mientras se encuentre en Etapa {act.etapa_seguimiento}/5 o con evidencias sin revisar. "
                f"El cierre solo se habilita en Etapa 5 una vez que las 4 etapas anteriores hayan sido aprobadas o rechazadas."
            )
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        decision = request.POST.get('decision')
        estados_validos = {cod for cod, _ in Actividad.ESTADOS_VERIFICACION} - {'PENDIENTE'}
        if decision not in estados_validos:
            messages.error(request, "Opción de dictamen no válida.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        if decision in ('APROBADA_PONDERA', 'APROBADA_NO_PONDERA') and not act.puede_aprobar_ponderar:
            messages.error(
                request,
                f"No puede aprobar {act.codigo} porque tiene evidencias rechazadas sin respaldo aprobado en Etapa 2 o Etapa 4. "
                f"Solo puede Rechazar, Anular o Solicitar Antecedentes."
            )
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        observacion = request.POST.get('observacion_verificador', '').strip()

        if decision in ['SOLICITUD_ANTECEDENTES', 'RECHAZADA'] and not observacion:
            messages.error(request, f"Debe escribir una observación indicando el motivo al rechazar o solicitar antecedentes en {act.codigo}.")
            return _redirect_bandeja_con_filtros(request, actividad_id=act.id)

        estado_anterior = act.get_estado_verificacion_display()
        estado_tubo_anterior = act.estado_tubo

        act.estado_verificacion = decision
        act.observacion_verificador = observacion
        act.verificado_por = func_verificador
        act.fecha_verificacion = timezone.now()

        cierre_msg = ""
        if decision in ['APROBADA_PONDERA', 'APROBADA_NO_PONDERA']:
            act.estado_tubo = 'CERRADO'
            act.fecha_cierre = timezone.localdate()
            act.etapa_seguimiento = 5
            act.fecha_etapa_5 = timezone.localdate()
            act.obs_etapa_5 = observacion or 'Aprobada y cerrada desde Verificación'
            cierre_msg = " Actividad cerrada definitivamente (Etapa 5 completada)."
        elif decision == 'RECHAZADA':
            act.estado_tubo = 'CERRADO'
            act.fecha_cierre = timezone.localdate()
            act.fecha_etapa_5 = timezone.localdate()
            act.obs_etapa_5 = observacion or 'Rechazada definitivamente desde Verificación'
            cierre_msg = " Actividad rechazada y cerrada definitivamente."
        elif decision == 'ANULADA':
            act.estado_tubo = 'CERRADO'
            act.fecha_cierre = timezone.localdate()
            act.fecha_etapa_5 = timezone.localdate()
            cierre_msg = " Registro anulado y cerrado."
        elif decision == 'SOLICITUD_ANTECEDENTES':
            # Reabrir a Etapa 4 para que el funcionario pueda cargar nuevos respaldos
            act.etapa_seguimiento = 4
            cierre_msg = " Devuelta a Etapa 4 para carga de antecedentes."

        act.save()

        if decision in ['APROBADA_PONDERA', 'APROBADA_NO_PONDERA', 'RECHAZADA', 'ANULADA'] and act.ingresa_al_tubo:
            HistorialTubo.objects.create(
                actividad=act,
                estado_anterior=estado_tubo_anterior,
                estado_nuevo='CERRADO',
                responsable_anterior=act.responsable_tubo,
                responsable_nuevo=act.responsable_tubo,
                autor=func_verificador,
                motivo_observacion=f"Cierre definitivo al dictaminar ({act.get_estado_verificacion_display()}). {observacion}".strip()
            )

        registrar_evento_auditoria(
            request,
            modulo='Verificación',
            accion=f"Dictamen: {act.get_estado_verificacion_display()}",
            detalle=f"Actividad {act.codigo} pasó de '{estado_anterior}' a '{act.get_estado_verificacion_display()}'.{cierre_msg} Obs: {observacion or 'Sin observaciones'}",
            usuario=func_verificador,
            nivel='INFO',
        )
        messages.success(
            request,
            f"Dictamen registrado: Actividad {act.codigo} marcada como '{act.get_estado_verificacion_display()}'.{cierre_msg}"
        )
        return _redirect_bandeja_con_filtros(request, actividad_id=act.id)
    return _redirect_bandeja_con_filtros(request)


# ==============================================================================
# SEGURIDAD: ACTIVACIÓN EN PRIMER LOGIN Y RECUPERACIÓN DE CONTRASEÑA
# ==============================================================================
@login_required(login_url='login')
def aceptar_terminos_obligatorio_view(request):
    """
    Paso obligatorio de primer acceso entre el login y la definición de contraseña:
    exige lectura y aceptación expresa de los Términos y Condiciones de Uso,
    Confidencialidad y Responsabilidades Legales del SGR.
    """
    if request.user.is_superuser:
        return redirect('admin_sgr_home')

    func = getattr(request.user, 'funcionario', None)
    if not func or func.acepto_confidencialidad:
        if func and func.debe_cambiar_clave:
            return redirect('cambiar_clave_obligatorio')
        return redirect('dashboard_inicio')

    if request.method == 'POST':
        acepto = request.POST.get('acepto_terminos', '').strip()
        if acepto != 'SI':
            messages.error(
                request,
                "Para continuar y activar su cuenta institucional debe marcar obligatoriamente la casilla de aceptación de los Términos y Condiciones."
            )
        else:
            ahora = timezone.now()
            func.acepto_confidencialidad = True
            func.fecha_confidencialidad = ahora
            func.save(update_fields=['acepto_confidencialidad', 'fecha_confidencialidad'])

            registrar_evento_auditoria(
                request,
                modulo='Seguridad / Legal',
                accion='Aceptación de Términos y Privacidad',
                detalle=(
                    f"El funcionario {func.nombre_completo} (RUT: {func.rut}, usuario: @{request.user.username}) "
                    f"aceptó expresamente los Términos y Condiciones de Uso y la Política de Privacidad y Confidencialidad del SGR "
                    f"el {timezone.localtime(ahora).strftime('%d/%m/%Y %H:%M:%S')}."
                ),
                usuario=func,
                nivel='INFO',
            )

            if func.debe_cambiar_clave:
                messages.success(
                    request,
                    "Términos y Condiciones y Política de Privacidad aceptados y registrados. Ahora establezca su contraseña personal definitiva."
                )
                return redirect('cambiar_clave_obligatorio')
            messages.success(request, "Términos y Condiciones aceptados correctamente. Bienvenido/a al SGR.")
            return redirect('dashboard_inicio')

    return render(request, 'aceptar_terminos_obligatorio.html', {'funcionario': func})


@login_required(login_url='login')
def cambiar_clave_obligatorio_view(request):
    func = getattr(request.user, 'funcionario', None)

    # Garantizar orden estricto: Términos y Condiciones SIEMPRE antes de crear la contraseña definitiva
    if not request.user.is_superuser and func and not func.acepto_confidencialidad:
        messages.info(request, "Primero debe aceptar los Términos y Condiciones de Uso antes de definir su contraseña definitiva.")
        return redirect('aceptar_terminos_obligatorio')

    if request.method == 'POST':
        nueva_clave = request.POST.get('nueva_clave', '').strip()
        confirmar_clave = request.POST.get('confirmar_clave', '').strip()

        errores_clave = validar_fortaleza_clave(nueva_clave)
        if errores_clave:
            messages.error(request, "La contraseña no cumple la política de seguridad: " + " ".join(errores_clave))
        elif nueva_clave != confirmar_clave:
            messages.error(request, "Las contraseñas ingresadas no coinciden.")
        elif request.user.check_password(nueva_clave):
            messages.error(request, "La nueva contraseña no puede ser igual a su contraseña anterior.")
        else:
            user = request.user
            user.set_password(nueva_clave)
            user.save()
            update_session_auth_hash(request, user)

            if func:
                func.debe_cambiar_clave = False
                func.estado = 'ACTIVO'
                if not func.acepto_confidencialidad:
                    func.acepto_confidencialidad = True
                if not func.fecha_confidencialidad:
                    func.fecha_confidencialidad = timezone.now()
                func.save(update_fields=['debe_cambiar_clave', 'estado', 'acepto_confidencialidad', 'fecha_confidencialidad'])
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Activación de Cuenta / Cambio de Clave',
                detalle=f"El funcionario ({user.username}) estableció su contraseña robusta definitiva y activó su cuenta.",
                usuario=func,
                nivel='INFO',
            )

            messages.success(request, "¡Cuenta activada con éxito! Su contraseña definitiva ha sido guardada.")
            return redirect('admin_sgr_home' if user.is_superuser else 'dashboard_inicio')

    return render(request, 'cambiar_clave_obligatorio.html', {'funcionario': func})


def recuperar_clave_view(request):
    if request.method == 'POST':
        ip = obtener_ip_cliente(request)
        if ip_esta_bloqueada(ip) or recuperacion_ip_excedida(ip):
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Límite de Recuperación de Clave (IP)',
                detalle=f"Se bloqueó exceso de solicitudes de recuperación de contraseña desde IP {ip or 'desconocida'}.",
                usuario=None,
                nivel='ALERTA',
            )
            messages.error(
                request,
                "Demasiadas solicitudes de recuperación en poco tiempo. Espere 15 minutos antes de volver a intentarlo."
            )
            return render(request, 'recuperar_clave.html')

        registrar_solicitud_recuperacion_ip(ip)
        identificador = request.POST.get('identificador', '').strip()
        func = Funcionario.objects.filter(
            Q(user__username__iexact=identificador) | Q(correo__iexact=identificador)
        ).select_related('user').first()

        request.session['reset_identificador'] = identificador
        request.session['reset_intentos'] = 0
        request.session.pop('reset_autorizado_id', None)

        if func:
            codigo = generar_codigo_numerico_seguro(6)
            func.codigo_recuperacion = codigo
            func.codigo_expiracion = timezone.now() + timezone.timedelta(minutes=10)
            func.save(update_fields=['codigo_recuperacion', 'codigo_expiracion'])

            asunto = "Código de Recuperación de Contraseña | SGR Municipalidad de La Serena"
            mensaje = (
                f"Hola {func.nombre_completo},\n\n"
                f"Se ha solicitado restablecer su contraseña en el Sistema de Gestión de Resultados (SGR).\n\n"
                f"Su código de verificación de un solo uso es: {codigo}\n\n"
                f"Este código tiene una vigencia de 10 minutos. Si usted no realizó esta solicitud, ignore este mensaje.\n\n"
                f"Coordinación de Delegaciones\nIlustre Municipalidad de La Serena"
            )
            try:
                enviar_correo_institucional(
                    func.correo,
                    asunto,
                    mensaje,
                    tipo='recuperacion',
                    titulo='Código de Recuperación de Contraseña',
                    codigo_destacado=codigo,
                    etiqueta_codigo='Código de Recuperación (Un Solo Uso)',
                    vigencia_codigo='Este código tiene una vigencia de 10 minutos.',
                    detalles=[
                        {'etiqueta': 'Usuario', 'valor': func.user.username, 'mono': True},
                        {'etiqueta': 'Correo registrado', 'valor': func.correo, 'mono': False},
                    ],
                    titulo_detalles='Datos de la Solicitud',
                    boton_texto='Ir a la Plataforma SGR',
                )
            except Exception as exc:
                registrar_evento_auditoria(
                    request,
                    modulo='Seguridad',
                    accion='Error Envío Recuperación',
                    detalle=f"Fallo SMTP al enviar código de recuperación a {func.correo}: {str(exc)[:180]}",
                    usuario=func,
                    nivel='ADVERTENCIA',
                )

            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Envío Código Recuperación',
                detalle=f"Se envió código de verificación al correo {func.correo}.",
                usuario=func,
                nivel='INFO',
            )

        messages.info(request, "Hemos enviado un código de 6 dígitos a su correo electrónico registrado.")
        return redirect('verificar_codigo_recuperacion')

    return render(request, 'recuperar_clave.html')


def verificar_codigo_view(request):
    identificador = request.session.get('reset_identificador')
    if not identificador:
        messages.warning(request, "Primero debe ingresar su correo institucional.")
        return redirect('recuperar_clave')

    if request.method == 'POST':
        ip = obtener_ip_cliente(request)
        if ip_esta_bloqueada(ip):
            messages.error(request, "Demasiados intentos fallidos desde esta dirección de red. Espere 15 minutos.")
            return redirect('login')

        codigo_ingresado = request.POST.get('codigo', '').strip()
        func = Funcionario.objects.filter(
            Q(user__username__iexact=identificador) | Q(correo__iexact=identificador)
        ).select_related('user').first()

        if (
            func
            and func.codigo_recuperacion
            and comparar_codigo_seguro(func.codigo_recuperacion, codigo_ingresado)
            and func.codigo_expiracion
            and func.codigo_expiracion > timezone.now()
        ):
            func.codigo_recuperacion = None
            func.codigo_expiracion = None
            func.save(update_fields=['codigo_recuperacion', 'codigo_expiracion'])

            request.session.pop('reset_intentos', None)
            request.session['reset_autorizado_id'] = func.id
            messages.success(request, "Código verificado correctamente. Ahora puede ingresar su nueva contraseña.")
            return redirect('nueva_clave_recuperacion')
        else:
            intentos = int(request.session.get('reset_intentos', 0)) + 1
            request.session['reset_intentos'] = intentos
            registrar_fallo_ip(ip)
            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Código de Recuperación Incorrecto',
                detalle=f"Intento fallido #{intentos} de código de recuperación para '{identificador[:60]}' desde IP {ip or 'desconocida'}.",
                usuario=func,
                nivel='ALERTA' if intentos >= 5 else 'ADVERTENCIA',
            )
            if intentos >= 5:
                if func:
                    func.codigo_recuperacion = None
                    func.codigo_expiracion = None
                    func.save(update_fields=['codigo_recuperacion', 'codigo_expiracion'])
                request.session.pop('reset_identificador', None)
                request.session.pop('reset_intentos', None)
                messages.error(request, "Demasiados intentos fallidos. El código fue invalidado por seguridad; solicite uno nuevo.")
                return redirect('recuperar_clave')
            messages.error(request, f"Código incorrecto o expirado (intento {intentos} de 5).")

    return render(request, 'verificar_codigo.html')


def nueva_clave_recuperacion_view(request):
    func_id = request.session.get('reset_autorizado_id')
    if not func_id:
        messages.error(request, "Acceso denegado. Debe validar el código enviado a su correo primero.")
        return redirect('recuperar_clave')

    func = get_object_or_404(Funcionario, id=func_id)

    if request.method == 'POST':
        nueva_clave = request.POST.get('nueva_clave', '').strip()
        confirmar_clave = request.POST.get('confirmar_clave', '').strip()

        errores_clave = validar_fortaleza_clave(nueva_clave)
        if errores_clave:
            messages.error(request, "La contraseña no cumple la política de seguridad: " + " ".join(errores_clave))
        elif nueva_clave != confirmar_clave:
            messages.error(request, "Las contraseñas no coinciden.")
        elif func.user.check_password(nueva_clave):
            messages.error(request, "Por seguridad, la nueva contraseña debe ser distinta a la anterior.")
        else:
            func.user.set_password(nueva_clave)
            func.user.save()

            func.debe_cambiar_clave = False
            func.estado = 'ACTIVO'
            func.intentos_fallidos = 0
            func.bloqueado_hasta = None
            func.save(update_fields=['debe_cambiar_clave', 'estado', 'intentos_fallidos', 'bloqueado_hasta'])

            request.session.pop('reset_autorizado_id', None)
            request.session.pop('reset_identificador', None)

            try:
                enviar_correo_institucional(
                    func.correo,
                    "Confirmación de Cambio de Contraseña | SGR La Serena",
                    f"Hola {func.nombre_completo},\n\nSu contraseña del Sistema de Gestión de Resultados (SGR) ha sido actualizada exitosamente y su cuenta se encuentra activa.",
                    tipo='exito',
                    titulo='Contraseña Actualizada con Éxito',
                    detalles=[
                        {'etiqueta': 'Usuario', 'valor': func.user.username, 'mono': True},
                        {'etiqueta': 'Estado de la cuenta', 'valor': 'Activa y protegida', 'mono': False},
                        {'etiqueta': 'Dirección IP', 'valor': obtener_ip_cliente(request) or 'No disponible', 'mono': True},
                    ],
                    titulo_detalles='Confirmación de Seguridad',
                    boton_texto='Iniciar Sesión en el SGR',
                )
            except Exception:
                pass

            registrar_evento_auditoria(
                request,
                modulo='Seguridad',
                accion='Contraseña Restablecida por Código',
                detalle=f"El usuario {func.user.username} restableció su contraseña mediante código de correo.",
                usuario=func,
                nivel='INFO',
            )

            messages.success(request, "¡Su contraseña ha sido actualizada con éxito! Ya puede iniciar sesión.")
            return redirect('login')

    return render(request, 'nueva_clave_recuperacion.html', {'funcionario': func})


# ==============================================================================
# GESTIONES SOCIALES (LAS 3 ETAPAS Y DÍAS DE DEMORA)
# ==============================================================================
@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def gestiones_sociales_view(request):
    func_actual = getattr(request.user, 'funcionario', None) or Funcionario.objects.first()
    es_admin = request.user.is_superuser or (func_actual and func_actual.es_admin)

    if request.method == 'POST' and 'crear_gestion' in request.POST:
        vecino_id = request.POST.get('vecino')
        requerimiento = request.POST.get('requerimiento', '').strip()

        if not requerimiento:
            messages.error(request, "Debe indicar el requerimiento o problema del vecino.")
            return redirect('gestiones_sociales')

        vecino_obj = get_object_or_404(
            Vecino, id=vecino_id, activo=True, anonimizado=False, bloqueo_datos=False
        )

        nueva_gs = GestionSocial.objects.create(
            vecino=vecino_obj,
            territorio=vecino_obj.territorio,
            asistente_social=func_actual,
            requerimiento=requerimiento
        )

        registrar_evento_auditoria(
            request,
            modulo='Gestiones Sociales',
            accion='Ingreso de Caso',
            detalle=f"Se ingresó el caso social {nueva_gs.codigo} para el vecino {vecino_obj.nombre_completo} ({vecino_obj.rut}).",
            usuario=func_actual,
            nivel='INFO',
        )
        messages.success(request, f"Gestión Social {nueva_gs.codigo} ingresada con éxito.")
        return redirect('gestiones_sociales')

    q = (request.GET.get('q') or request.GET.get('codigo') or '').strip()
    funcionario_filtro = request.GET.get('funcionario', '').strip()
    vecino_filtro = request.GET.get('vecino', '').strip()

    gestiones = GestionSocial.objects.select_related(
        'vecino', 'territorio', 'asistente_social', 'asistente_social__cargo'
    ).order_by('-id')
    if not es_admin and func_actual:
        gestiones = gestiones.filter(
            Q(territorio__delegacion=func_actual.delegacion) | Q(asistente_social=func_actual)
        )

    if q:
        gestiones = gestiones.filter(codigo__icontains=q)
    if funcionario_filtro.isdigit():
        gestiones = gestiones.filter(asistente_social_id=int(funcionario_filtro))
    else:
        funcionario_filtro = ''
    if vecino_filtro.isdigit():
        gestiones = gestiones.filter(vecino_id=int(vecino_filtro))
    else:
        vecino_filtro = ''

    funcionarios_gs_qs = Funcionario.objects.filter(
        user__is_superuser=False
    ).select_related('cargo').order_by('nombres', 'apellidos')
    if not es_admin and func_actual and func_actual.delegacion_id:
        funcionarios_gs_qs = funcionarios_gs_qs.filter(delegacion_id=func_actual.delegacion_id)

    vecinos_gs_qs = Vecino.objects.filter(
        activo=True, anonimizado=False, bloqueo_datos=False
    ).select_related('territorio').order_by('nombres', 'apellidos')
    if not es_admin and func_actual and func_actual.delegacion_id:
        vecinos_gs_qs = vecinos_gs_qs.filter(territorio__delegacion_id=func_actual.delegacion_id)

    return render(request, 'gestiones_sociales.html', {
        'gestiones': gestiones,
        'vecinos': vecinos_gs_qs,
        'funcionarios_filtro': funcionarios_gs_qs,
        'q': q,
        'funcionario_filtro': funcionario_filtro,
        'vecino_filtro': vecino_filtro,
        'hoy_iso': timezone.localdate().isoformat(),
        'func_actual_id': func_actual.id if func_actual else None,
    })


@roles_requeridos('ADMIN', 'DELEGADO', 'FUNCIONARIO')
def actualizar_etapa_social(request, pk):
    if request.method == 'POST':
        gs = get_object_or_404(GestionSocial.objects.select_related('asistente_social'), pk=pk)
        func_actual = getattr(request.user, 'funcionario', None)

        # Regla estricta: solo el asistente social asignado puede actualizar fechas/etapas del caso
        if not func_actual or gs.asistente_social_id != func_actual.id:
            registrar_evento_auditoria(
                request, 'Seguridad', 'Acceso Denegado (Propiedad)',
                f"Intento bloqueado de actualizar caso social {gs.codigo} asignado a {gs.asistente_social.nombre_completo}.",
                usuario=func_actual, nivel='ALERTA'
            )
            messages.error(
                request,
                f"No puede actualizar las etapas del caso {gs.codigo} porque está asignado a {gs.asistente_social.nombre_completo}."
            )
            return redirect('gestiones_sociales')

        # Caso cerrado definitivamente (Beneficio Entregado o Rechazada): no admite modificaciones
        if gs.estado in ('BENEFICIO_ENTREGADO', 'RECHAZADA'):
            messages.warning(
                request,
                f"El caso {gs.codigo} ya se encuentra cerrado ({gs.get_estado_display()}) y no admite nuevas modificaciones."
            )
            return redirect('gestiones_sociales')

        campos_gs = ['fecha_visita', 'fecha_informe', 'fecha_beneficio', 'estado', 'observaciones']
        snap_antes = capturar_estado_objeto(gs, campos=campos_gs)

        hoy = timezone.localdate()
        observaciones = (request.POST.get('observaciones') or '').strip()
        estado_rechazo = (request.POST.get('rechazar') or '').strip()

        if estado_rechazo == 'SI':
            if not observaciones:
                messages.error(
                    request,
                    f"Debe indicar en Observaciones el motivo por el cual el caso {gs.codigo} se rechaza o no califica."
                )
                return redirect('gestiones_sociales')
            gs.estado = 'RECHAZADA'
            gs.observaciones = observaciones
        else:
            raw_v = (request.POST.get('fecha_visita') or '').strip()
            raw_i = (request.POST.get('fecha_informe') or '').strip()
            raw_b = (request.POST.get('fecha_beneficio') or '').strip()

            # Las etapas ya completadas se preservan inmutables; solo se agregan las nuevas en orden
            nueva_v = gs.fecha_visita or (parse_date(raw_v) if raw_v else None)
            nueva_i = gs.fecha_informe or (parse_date(raw_i) if raw_i else None)
            nueva_b = gs.fecha_beneficio or (parse_date(raw_b) if raw_b else None)

            if (raw_v and not nueva_v) or (raw_i and not nueva_i) or (raw_b and not nueva_b):
                messages.error(request, f"Formato de fecha inválido al actualizar el caso {gs.codigo}.")
                return redirect('gestiones_sociales')

            # Validación secuencial estricta: no se pueden saltar etapas
            if nueva_i and not nueva_v:
                messages.error(
                    request,
                    f"No puede registrar la Etapa 2 (Informe Social) en {gs.codigo} sin haber completado primero la Etapa 1 (Visita Domiciliaria)."
                )
                return redirect('gestiones_sociales')
            if nueva_b and (not nueva_v or not nueva_i):
                messages.error(
                    request,
                    f"No puede registrar la Etapa 3 (Entrega de Beneficio) en {gs.codigo} sin haber completado primero la Visita Domiciliaria y el Informe Social."
                )
                return redirect('gestiones_sociales')

            # Validación cronológica: sin fechas futuras ni anteriores a la etapa previa / ingreso
            if nueva_v and nueva_v > hoy:
                messages.error(request, "La fecha de Visita Domiciliaria no puede ser futura (solo registre etapas ya realizadas).")
                return redirect('gestiones_sociales')
            if nueva_i and nueva_i > hoy:
                messages.error(request, "La fecha de Informe Social no puede ser futura (solo registre etapas ya realizadas).")
                return redirect('gestiones_sociales')
            if nueva_b and nueva_b > hoy:
                messages.error(request, "La fecha de Entrega de Beneficio no puede ser futura (solo registre etapas ya realizadas).")
                return redirect('gestiones_sociales')

            if nueva_v and gs.fecha_ingreso and nueva_v < gs.fecha_ingreso:
                messages.error(
                    request,
                    f"La fecha de Visita Domiciliaria no puede ser anterior a la fecha de ingreso del caso ({gs.fecha_ingreso.strftime('%d/%m/%Y')})."
                )
                return redirect('gestiones_sociales')
            if nueva_i and nueva_v and nueva_i < nueva_v:
                messages.error(
                    request,
                    f"La fecha de Informe Social no puede ser anterior a la fecha de Visita Domiciliaria ({nueva_v.strftime('%d/%m/%Y')})."
                )
                return redirect('gestiones_sociales')
            if nueva_b and nueva_i and nueva_b < nueva_i:
                messages.error(
                    request,
                    f"La fecha de Entrega de Beneficio no puede ser anterior a la fecha del Informe Social ({nueva_i.strftime('%d/%m/%Y')})."
                )
                return redirect('gestiones_sociales')

            sin_cambios = (
                nueva_v == gs.fecha_visita
                and nueva_i == gs.fecha_informe
                and nueva_b == gs.fecha_beneficio
                and observaciones == (gs.observaciones or '').strip()
            )
            if sin_cambios:
                messages.info(request, f"No se detectaron cambios nuevos para guardar en el caso {gs.codigo}.")
                return redirect('gestiones_sociales')

            gs.fecha_visita = nueva_v
            gs.fecha_informe = nueva_i
            gs.fecha_beneficio = nueva_b
            gs.observaciones = observaciones

        gs.save()
        resumen_diff = generar_resumen_cambios(snap_antes, gs, campos=campos_gs)

        registrar_evento_auditoria(
            request,
            modulo='Gestiones Sociales',
            accion='Cierre de Caso Social' if gs.estado in ('BENEFICIO_ENTREGADO', 'RECHAZADA') else 'Actualización de Etapas',
            detalle=f"Caso {gs.codigo} actualizado a '{gs.get_estado_display()}' (Demora: {gs.dias_demora} días). {resumen_diff}",
            usuario=func_actual,
            nivel='INFO',
        )
        if gs.estado == 'BENEFICIO_ENTREGADO':
            messages.success(request, f"Caso {gs.codigo} completado y cerrado como 'Beneficio Entregado' (Demora final: {gs.dias_demora} días).")
        elif gs.estado == 'RECHAZADA':
            messages.success(request, f"Caso {gs.codigo} cerrado como 'Rechazada / No Califica'.")
        else:
            messages.success(request, f"Etapas del caso {gs.codigo} actualizadas correctamente (Estado: {gs.get_estado_display()} · Demora: {gs.dias_demora} días).")

    return redirect('gestiones_sociales')


# ==============================================================================
# REPORTES Y BITÁCORA (SOLO ADMIN, DELEGADO Y VERIFICADOR)
# ==============================================================================
@roles_requeridos('ADMIN')
def reportes_bitacora_view(request):
    func_actual = getattr(request.user, 'funcionario', None)
    es_admin_o_verif = request.user.is_superuser or (func_actual and (func_actual.es_admin or func_actual.es_verificador))

    modulo_filtro = request.GET.get('modulo', '').strip()
    q_bitacora = request.GET.get('q', '').strip()
    fecha_desde_raw = request.GET.get('fecha_desde', '').strip()
    fecha_hasta_raw = request.GET.get('fecha_hasta', '').strip()
    fecha_desde = parse_date(fecha_desde_raw) if fecha_desde_raw else None
    fecha_hasta = parse_date(fecha_hasta_raw) if fecha_hasta_raw else None

    if fecha_desde and fecha_hasta and fecha_hasta < fecha_desde:
        fecha_desde, fecha_hasta = fecha_hasta, fecha_desde
        fecha_desde_raw = fecha_desde.isoformat()
        fecha_hasta_raw = fecha_hasta.isoformat()

    bitacora = BitacoraAuditoria.objects.select_related('usuario', 'usuario__user').order_by('-fecha_hora')
    if not es_admin_o_verif and func_actual:
        bitacora = bitacora.filter(usuario__delegacion=func_actual.delegacion)

    if modulo_filtro:
        bitacora = bitacora.filter(modulo__iexact=modulo_filtro)
    if q_bitacora:
        bitacora = bitacora.filter(
            Q(accion__icontains=q_bitacora) |
            Q(detalle__icontains=q_bitacora) |
            Q(actor_etiqueta__icontains=q_bitacora) |
            Q(modulo__icontains=q_bitacora) |
            Q(ip_origen__icontains=q_bitacora) |
            Q(usuario__nombres__icontains=q_bitacora) |
            Q(usuario__apellidos__icontains=q_bitacora)
        )

    historial_tubo = HistorialTubo.objects.select_related(
        'actividad', 'carta', 'autor', 'responsable_anterior', 'responsable_nuevo'
    ).order_by('-fecha')
    if not es_admin_o_verif and func_actual:
        historial_tubo = historial_tubo.filter(autor__delegacion=func_actual.delegacion)

    # Filtro por calendario: si solo se indica fecha_desde, filtra ese día exacto; si se indican ambas, filtra el rango inclusivo
    if fecha_desde and fecha_hasta:
        bitacora = bitacora.filter(fecha_hora__date__gte=fecha_desde, fecha_hora__date__lte=fecha_hasta)
        historial_tubo = historial_tubo.filter(fecha__date__gte=fecha_desde, fecha__date__lte=fecha_hasta)
    elif fecha_desde:
        bitacora = bitacora.filter(fecha_hora__date=fecha_desde)
        historial_tubo = historial_tubo.filter(fecha__date=fecha_desde)
    elif fecha_hasta:
        bitacora = bitacora.filter(fecha_hora__date__lte=fecha_hasta)
        historial_tubo = historial_tubo.filter(fecha__date__lte=fecha_hasta)

    total_bitacora_filtrada = bitacora.count()
    hay_filtro_calendario = bool(fecha_desde or fecha_hasta)
    limite_bitacora = 500 if (hay_filtro_calendario or q_bitacora or modulo_filtro) else 150
    limite_historial = 150 if hay_filtro_calendario else 40

    resumen_sistema = {
        'total_actividades': Actividad.objects.count(),
        'aprobadas': Actividad.objects.filter(estado_verificacion='APROBADA_PONDERA').count(),
        'compromisos_tubo': Actividad.objects.filter(ingresa_al_tubo=True).count(),
        'cartas': TuboCarta.objects.count(),
        'hitos': Hito.objects.count(),
        'eventos_auditoria': total_bitacora_filtrada,
    }

    modulos_disponibles = BitacoraAuditoria.objects.values_list('modulo', flat=True).distinct().order_by('modulo')

    # Panel de Monitoreo de Incidentes de Ciberseguridad (Ley N° 21.663 - ANCI / CSIRT 3h)
    hace_24h = timezone.now() - timezone.timedelta(hours=24)
    alertas_qs = BitacoraAuditoria.objects.filter(nivel__in=['ADVERTENCIA', 'ALERTA', 'CRITICO']).select_related('usuario', 'usuario__user').order_by('-fecha_hora')
    if not es_admin_o_verif and func_actual:
        alertas_qs = alertas_qs.filter(Q(usuario__delegacion=func_actual.delegacion) | Q(usuario__isnull=True))

    resumen_seguridad = {
        'alertas_24h': alertas_qs.filter(fecha_hora__gte=hace_24h).count(),
        'criticos_totales': alertas_qs.filter(nivel__in=['ALERTA', 'CRITICO']).count(),
        'cuentas_bloqueadas': Funcionario.objects.filter(bloqueado_hasta__gt=timezone.now()).count(),
        'evidencias_selladas': Evidencia.objects.exclude(hash_sha256='').count(),
        'cartas_pdf_selladas': TuboCarta.objects.filter(tipo_documento='PDF').exclude(hash_sha256='').count(),
        'mfa_activos': Funcionario.objects.filter(mfa_habilitado=True).count(),
    }

    hoy_local = timezone.localdate()
    return render(request, 'reportes_bitacora.html', {
        'bitacora': bitacora[:limite_bitacora],
        'total_bitacora_filtrada': total_bitacora_filtrada,
        'alertas_seguridad': alertas_qs[:25],
        'resumen_seguridad': resumen_seguridad,
        'historial_tubo': historial_tubo[:limite_historial],
        'resumen': resumen_sistema,
        'modulos_disponibles': modulos_disponibles,
        'modulo_filtro': modulo_filtro,
        'q': q_bitacora,
        'fecha_desde': fecha_desde_raw if fecha_desde else '',
        'fecha_hasta': fecha_hasta_raw if fecha_hasta else '',
        'hay_filtro_calendario': hay_filtro_calendario,
        'hoy_iso': hoy_local.isoformat(),
        'hace_7_dias_iso': (hoy_local - timezone.timedelta(days=7)).isoformat(),
        'es_admin_seguridad': bool(request.user.is_superuser or (func_actual and func_actual.es_admin)),
    })


@roles_requeridos('ADMIN')
def exportar_reporte_csv(request):
    tipo = request.GET.get('tipo', 'actividades').strip()
    func_actual = getattr(request.user, 'funcionario', None)
    es_admin = request.user.is_superuser or bool(func_actual and func_actual.es_admin)
    es_admin_o_verif = es_admin or bool(func_actual and func_actual.es_verificador)

    nombre_seguro = tipo if tipo in ('actividades', 'bitacora', 'sociales', 'incidentes_anci') else 'actividades'

    if nombre_seguro == 'incidentes_anci' and not es_admin:
        registrar_evento_auditoria(
            request,
            modulo='Seguridad',
            accion='Acceso Denegado (Informe ANCI)',
            detalle=f"Usuario {request.user.username} intentó descargar el Informe de Incidentes ANCI sin rol Administrador.",
            usuario=func_actual,
            nivel='ALERTA',
        )
        messages.error(request, "Acceso restringido: el Informe de Incidentes ANCI es exclusivo del perfil Administrador.")
        return redirect('reportes_bitacora')

    if es_admin_o_verif:
        delegacion_nombre = 'Todas las Delegaciones (Global)'
    else:
        delegacion_nombre = func_actual.delegacion.nombre if func_actual and func_actual.delegacion else 'General La Serena'
    trimestre_activo = Trimestre.objects.order_by('-anio', '-numero').first()
    trimestre_str = f"{trimestre_activo.nombre} ({trimestre_activo.anio})" if trimestre_activo else '2026'
    fecha_gen = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M:%S')

    # Registrar auditoría de exportación de datos (Ley N° 21.719 / Ley N° 21.663)
    registrar_evento_auditoria(
        request,
        modulo='Reportes y Bitácora',
        accion=f'Exportación CSV ({nombre_seguro})',
        detalle=f"Descarga de reporte '{nombre_seguro}' (alcance: {delegacion_nombre}).",
        usuario=func_actual,
        nivel='INFO',
    )
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="reporte_{nombre_seguro}_sgr.csv"'
    writer = csv.writer(response, delimiter=';')

    writer.writerow(sanear_fila_csv(['SISTEMA DE GESTION DE RESULTADOS (SGR) - ILUSTRE MUNICIPALIDAD DE LA SERENA']))
    writer.writerow(sanear_fila_csv(['Fecha y Hora de Generacion:', fecha_gen, 'Delegacion:', delegacion_nombre, 'Trimestre:', trimestre_str]))
    writer.writerow([])

    fecha_desde_csv = parse_date(request.GET.get('fecha_desde', '').strip() or '')
    fecha_hasta_csv = parse_date(request.GET.get('fecha_hasta', '').strip() or '')
    modulo_csv = request.GET.get('modulo', '').strip()

    if nombre_seguro == 'incidentes_anci':
        writer.writerow(sanear_fila_csv(['INFORME TECNICO DE EVENTOS Y ALERTAS DE CIBERSEGURIDAD (LEY N 21.663 - ANCI / CSIRT)']))
        writer.writerow(sanear_fila_csv(['Fecha y Hora', 'Nivel', 'IP Origen', 'Usuario / Actor', 'Modulo', 'Accion', 'Detalle', 'User-Agent']))
        qs = BitacoraAuditoria.objects.filter(nivel__in=['ADVERTENCIA', 'ALERTA', 'CRITICO']).select_related('usuario', 'usuario__user').order_by('-fecha_hora')
        if not es_admin_o_verif and func_actual:
            qs = qs.filter(Q(usuario__delegacion=func_actual.delegacion) | Q(usuario__isnull=True))
        if fecha_desde_csv and fecha_hasta_csv:
            qs = qs.filter(fecha_hora__date__gte=fecha_desde_csv, fecha_hora__date__lte=fecha_hasta_csv)
        elif fecha_desde_csv:
            qs = qs.filter(fecha_hora__date=fecha_desde_csv)
        elif fecha_hasta_csv:
            qs = qs.filter(fecha_hora__date__lte=fecha_hasta_csv)
        for b in qs:
            writer.writerow(sanear_fila_csv([
                timezone.localtime(b.fecha_hora).strftime('%d/%m/%Y %H:%M:%S'),
                b.nivel,
                b.ip_origen or '-',
                b.autor_display,
                b.modulo,
                b.accion,
                b.detalle,
                b.user_agent or '-',
            ]))
    elif nombre_seguro == 'bitacora':
        writer.writerow(sanear_fila_csv(['Fecha y Hora', 'Nivel', 'IP Origen', 'Usuario / Actor', 'Modulo', 'Accion', 'Detalle']))
        qs = BitacoraAuditoria.objects.select_related('usuario', 'usuario__user').order_by('-fecha_hora')
        if not es_admin_o_verif and func_actual:
            qs = qs.filter(usuario__delegacion=func_actual.delegacion)
        if modulo_csv:
            qs = qs.filter(modulo__iexact=modulo_csv)
        if fecha_desde_csv and fecha_hasta_csv:
            qs = qs.filter(fecha_hora__date__gte=fecha_desde_csv, fecha_hora__date__lte=fecha_hasta_csv)
        elif fecha_desde_csv:
            qs = qs.filter(fecha_hora__date=fecha_desde_csv)
        elif fecha_hasta_csv:
            qs = qs.filter(fecha_hora__date__lte=fecha_hasta_csv)
        for b in qs:
            writer.writerow(sanear_fila_csv([
                timezone.localtime(b.fecha_hora).strftime('%d/%m/%Y %H:%M:%S'),
                b.nivel,
                b.ip_origen or '-',
                b.autor_display,
                b.modulo,
                b.accion,
                b.detalle,
            ]))
    elif nombre_seguro == 'sociales':
        writer.writerow(sanear_fila_csv(['Codigo', 'Fecha Ingreso', 'Vecino', 'RUT', 'Territorio', 'Requerimiento', 'Visita', 'Informe', 'Beneficio', 'Demora (Dias)', 'Estado']))
        qs = GestionSocial.objects.select_related('vecino', 'territorio').order_by('-id')
        if not es_admin_o_verif and func_actual:
            qs = qs.filter(territorio__delegacion=func_actual.delegacion)
        for gs in qs:
            writer.writerow(sanear_fila_csv([
                gs.codigo,
                gs.fecha_ingreso.strftime('%d/%m/%Y'),
                gs.vecino.nombre_completo,
                gs.vecino.rut,
                gs.territorio.nombre,
                gs.requerimiento,
                gs.fecha_visita.strftime('%d/%m/%Y') if gs.fecha_visita else '-',
                gs.fecha_informe.strftime('%d/%m/%Y') if gs.fecha_informe else '-',
                gs.fecha_beneficio.strftime('%d/%m/%Y') if gs.fecha_beneficio else '-',
                gs.dias_demora,
                gs.get_estado_display(),
            ]))
    else:
        writer.writerow(sanear_fila_csv(['Codigo', 'Fecha', 'Tipo', 'Solicitante', 'RUT', 'Territorio', 'Responsable', 'Etapa Seguimiento', 'Estado Tubo', 'Verificacion']))
        qs = Actividad.objects.select_related('territorio', 'responsable_tubo').order_by('-id')
        if not es_admin_o_verif and func_actual:
            qs = qs.filter(territorio__delegacion=func_actual.delegacion)
        for a in qs:
            writer.writerow(sanear_fila_csv([
                a.codigo,
                a.fecha_actividad.strftime('%d/%m/%Y'),
                a.tipo_actividad,
                a.solicitante_nombre,
                a.solicitante_rut,
                a.territorio.nombre,
                a.responsable_tubo.nombre_completo,
                a.get_etapa_seguimiento_display(),
                a.get_estado_tubo_display(),
                a.get_estado_verificacion_display(),
            ]))

    return response


# ==============================================================================
# API DE CONFIRMACIÓN DE VENTANA DE SESIÓN (EVITA CIERRE AL RECARGAR LA PÁGINA)
# ==============================================================================
@login_required(login_url='login')
def api_sesion_ventana_ack_view(request):
    """
    Confirma que la pestaña activa del navegador guardó exitosamente el token de
    ventana en sessionStorage y window.name. Solo a partir de esta confirmación
    el cierre real de la ventana/pestaña invalida la sesión al volver a abrir la URL.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        payload = {}

    token_cliente = (payload.get('token') or '').strip()
    token_sesion = (request.session.get('sgr_window_token') or '').strip()
    if token_sesion and token_cliente and comparar_codigo_seguro(token_cliente, token_sesion):
        request.session['sgr_window_ack'] = True
        request.session.modified = True
        return JsonResponse({'ok': True})

    return JsonResponse({'ok': False}, status=400)


# ==============================================================================
# API DE TOUR VIRTUAL PROGRESIVO Y CENTRO DE AYUDA INTERACTIVO
# ==============================================================================
@login_required(login_url='login')
def api_tutorial_marcar_view(request):
    """
    Marca uno o varios módulos/tutoriales como vistos para el usuario autenticado.
    Persiste en MariaDB (Funcionario.tutoriales_vistos) y en sesión como respaldo.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        payload = {}

    claves = []
    clave_unica = payload.get('clave')
    if isinstance(clave_unica, str) and clave_unica.strip():
        claves.append(clave_unica.strip()[:80])

    lista_claves = payload.get('claves')
    if isinstance(lista_claves, list):
        for c in lista_claves:
            if isinstance(c, str) and c.strip():
                claves.append(c.strip()[:80])

    if not claves:
        return JsonResponse({'ok': False, 'error': 'Debe indicar al menos una clave'}, status=400)

    func = getattr(request.user, 'funcionario', None)
    if func:
        vistos = dict(func.tutoriales_vistos) if isinstance(func.tutoriales_vistos, dict) else {}
        for c in claves:
            vistos[c] = True
        func.tutoriales_vistos = vistos
        func.save(update_fields=['tutoriales_vistos'])
    else:
        vistos = dict(request.session.get('sgr_tutoriales_vistos', {}) or {})
        for c in claves:
            vistos[c] = True
        request.session['sgr_tutoriales_vistos'] = vistos
        request.session.modified = True

    return JsonResponse({'ok': True, 'vistos': vistos})


@login_required(login_url='login')
def api_tutorial_reiniciar_view(request):
    """
    Reinicia el historial de tutoriales vistos del usuario autenticado para
    volver a ver el modal de bienvenida y los recorridos progresivos.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405)

    func = getattr(request.user, 'funcionario', None)
    if func:
        func.tutoriales_vistos = {}
        func.save(update_fields=['tutoriales_vistos'])

    request.session['sgr_tutoriales_vistos'] = {}
    request.session.modified = True

    return JsonResponse({'ok': True, 'vistos': {}})


# ==============================================================================
# DESCARGA PROTEGIDA DE ARCHIVOS PRIVADOS Y VERIFICACIÓN SHA-256 (LEY 21.719 / 21.180)
# ==============================================================================
def _puede_ver_evidencia(user, ev):
    if user.is_superuser:
        return True
    func = getattr(user, 'funcionario', None)
    if not func:
        return False
    if func.es_admin or func.es_verificador:
        return True
    act = ev.actividad
    if func.es_delegado:
        delg_id = func.delegacion_id
        return (
            act.territorio.delegacion_id == delg_id
            or act.funcionario_autor.delegacion_id == delg_id
            or act.responsable_tubo.delegacion_id == delg_id
        )
    return act.funcionario_autor_id == func.id or act.responsable_tubo_id == func.id


def _puede_ver_carta(user, carta):
    if user.is_superuser:
        return True
    func = getattr(user, 'funcionario', None)
    if not func:
        return False
    if func.es_admin or func.es_verificador:
        return True
    return carta.delegacion_id == func.delegacion_id or carta.responsable_seguimiento_id == func.id


@login_required(login_url='login')
def descargar_evidencia_segura(request, pk):
    ev = get_object_or_404(
        Evidencia.objects.select_related('actividad__territorio', 'actividad__funcionario_autor', 'actividad__responsable_tubo'),
        pk=pk
    )
    if not _puede_ver_evidencia(request.user, ev):
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Archivos',
            accion='Acceso Denegado a Evidencia (IDOR)',
            detalle=f"Usuario {request.user.username} intentó acceder sin permiso a evidencia {ev.codigo}.",
            nivel='ALERTA',
        )
        messages.error(request, "Acceso denegado: no cuenta con permisos para descargar esta evidencia.")
        return redirect('dashboard_inicio')

    if not ev.archivo or not os.path.isfile(ev.archivo.path):
        raise Http404("El archivo físico de la evidencia no se encuentra disponible.")

    registrar_evento_auditoria(
        request,
        modulo='Evidencias',
        accion='Consulta de Archivo Privado',
        detalle=f"Acceso autorizado a evidencia {ev.codigo} (Actividad {ev.actividad.codigo}).",
        nivel='INFO',
    )

    content_type, _ = mimetypes.guess_type(ev.archivo.path)
    descargar = request.GET.get('download') == '1'
    nombre_archivo = os.path.basename(ev.archivo.name)
    resp = FileResponse(open(ev.archivo.path, 'rb'), content_type=content_type or 'application/octet-stream')
    disposicion = 'attachment' if descargar else 'inline'
    resp['Content-Disposition'] = f'{disposicion}; filename="{nombre_archivo}"'
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = 'private, no-store'
    return resp


@login_required(login_url='login')
def descargar_carta_pdf_segura(request, pk):
    carta = get_object_or_404(TuboCarta.objects.select_related('delegacion', 'responsable_seguimiento'), pk=pk)
    if not _puede_ver_carta(request.user, carta):
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Archivos',
            accion='Acceso Denegado a Carta PDF (IDOR)',
            detalle=f"Usuario {request.user.username} intentó acceder sin permiso a carta {carta.codigo}.",
            nivel='ALERTA',
        )
        messages.error(request, "Acceso denegado: no cuenta con permisos para consultar este documento.")
        return redirect('dashboard_inicio')

    if not carta.archivo_pdf or not os.path.isfile(carta.archivo_pdf.path):
        raise Http404("El documento PDF de esta carta no se encuentra disponible.")

    registrar_evento_auditoria(
        request,
        modulo='Tubo de Cartas',
        accion='Consulta de PDF Privado',
        detalle=f"Acceso autorizado al PDF de la carta {carta.codigo} (Oficio {carta.numero_carta}).",
        nivel='INFO',
    )

    descargar = request.GET.get('download') == '1'
    nombre_archivo = f"{carta.codigo}_{carta.numero_carta}.pdf".replace(' ', '_').replace('/', '-')
    resp = FileResponse(open(carta.archivo_pdf.path, 'rb'), content_type='application/pdf')
    disposicion = 'attachment' if descargar else 'inline'
    resp['Content-Disposition'] = f'{disposicion}; filename="{nombre_archivo}"'
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = 'private, no-store'
    return resp


@login_required(login_url='login')
def verificar_integridad_documento_view(request, tipo, pk):
    """
    Recalcula en vivo el hash criptográfico SHA-256 de una Evidencia o Carta PDF
    y lo contrasta con el sello almacenado en MariaDB (Ley N° 21.180 / DS N° 7/2023).
    """
    if tipo == 'evidencia':
        obj = get_object_or_404(
            Evidencia.objects.select_related('actividad__territorio', 'actividad__funcionario_autor', 'actividad__responsable_tubo'),
            pk=pk
        )
        if not _puede_ver_evidencia(request.user, obj):
            return JsonResponse({'ok': False, 'error': 'Sin permisos para verificar esta evidencia.'}, status=403)
        res = verificar_integridad_campo_archivo(obj.archivo, obj.hash_sha256)
        # Si es un archivo histórico previo a esta actualización y existe en disco, sellarlo ahora
        if res['estado'] == 'SIN_HASH' and res['hash_actual']:
            Evidencia.objects.filter(pk=obj.pk).update(hash_sha256=res['hash_actual'])
            res['estado'] = 'SELLADO_AHORA'
            res['hash_guardado'] = res['hash_actual']
        etiqueta = f"Evidencia {obj.codigo}"
    elif tipo == 'carta':
        obj = get_object_or_404(TuboCarta.objects.select_related('delegacion', 'responsable_seguimiento'), pk=pk)
        if not _puede_ver_carta(request.user, obj):
            return JsonResponse({'ok': False, 'error': 'Sin permisos para verificar esta carta.'}, status=403)
        res = verificar_integridad_campo_archivo(obj.archivo_pdf, obj.hash_sha256)
        if res['estado'] == 'SIN_HASH' and res['hash_actual']:
            TuboCarta.objects.filter(pk=obj.pk).update(hash_sha256=res['hash_actual'])
            res['estado'] = 'SELLADO_AHORA'
            res['hash_guardado'] = res['hash_actual']
        etiqueta = f"Carta {obj.codigo}"
    else:
        return JsonResponse({'ok': False, 'error': 'Tipo de documento no válido.'}, status=400)

    nivel = 'CRITICO' if res['estado'] == 'ALTERADO' else ('ALERTA' if res['estado'] == 'ARCHIVO_FALTANTE' else 'INFO')
    registrar_evento_auditoria(
        request,
        modulo='Integridad Documental',
        accion=f"Verificación SHA-256 ({res['estado']})",
        detalle=f"{etiqueta} verificada. Resultado: {res['estado']}. Hash actual: {res['hash_actual'][:16] or 'N/A'}...",
        nivel=nivel,
    )

    return JsonResponse({
        'ok': True,
        'codigo': obj.codigo,
        'estado': res['estado'],
        'coincide': res['coincide'],
        'hash_guardado': res['hash_guardado'],
        'hash_actual': res['hash_actual'],
    })


# ==============================================================================
# DERECHOS ARCOPB DE PROTECCIÓN DE DATOS PERSONALES (LEY N° 19.628 / N° 21.719)
# ==============================================================================
@roles_requeridos('ADMIN')
def vecino_exportar_datos_view(request, pk):
    """Derecho de Acceso y Portabilidad (ARCOPB): exporta todos los datos del titular en JSON estructurado."""
    vecino = get_object_or_404(Vecino.objects.select_related('territorio__delegacion'), pk=pk)
    func_actual = getattr(request.user, 'funcionario', None)

    actividades = list(
        Actividad.objects.filter(vecino_solicitante=vecino).values(
            'codigo', 'fecha_actividad', 'tipo_actividad', 'descripcion',
            'etapa_seguimiento', 'estado_tubo', 'estado_verificacion'
        )
    )
    gestiones = list(
        GestionSocial.objects.filter(vecino=vecino).values(
            'codigo', 'fecha_ingreso', 'requerimiento', 'estado',
            'fecha_visita', 'fecha_informe', 'fecha_beneficio'
        )
    )

    paquete = {
        'institucion': 'Ilustre Municipalidad de La Serena - SGR',
        'marco_legal': 'Ley N° 19.628 y Ley N° 21.719 (Derecho de Acceso y Portabilidad ARCOPB)',
        'fecha_exportacion': timezone.localtime(timezone.now()).isoformat(),
        'titular': {
            'rut': vecino.rut,
            'nombres': vecino.nombres,
            'apellidos': vecino.apellidos,
            'telefono': vecino.telefono,
            'correo': vecino.correo,
            'direccion': vecino.direccion,
            'territorio': vecino.territorio.nombre,
            'delegacion': vecino.territorio.delegacion.nombre,
            'activo': vecino.activo,
            'consentimiento_datos': vecino.consentimiento_datos,
            'fecha_consentimiento': vecino.fecha_consentimiento.isoformat() if vecino.fecha_consentimiento else None,
            'bloqueo_datos': vecino.bloqueo_datos,
            'anonimizado': vecino.anonimizado,
        },
        'actividades_asociadas': actividades,
        'gestiones_sociales_asociadas': gestiones,
    }

    registrar_evento_auditoria(
        request,
        modulo='Protección de Datos (ARCOPB)',
        accion='Exportación de Datos Titular (Portabilidad)',
        detalle=f"Se exportó ficha completa en JSON del vecino {vecino.rut} ({vecino.nombre_completo}).",
        usuario=func_actual,
        nivel='INFO',
    )

    resp = HttpResponse(
        json.dumps(paquete, ensure_ascii=False, indent=2, default=str),
        content_type='application/json; charset=utf-8'
    )
    resp['Content-Disposition'] = f'attachment; filename="datos_personales_vecino_{vecino.id}.json"'
    return resp


@roles_requeridos('ADMIN')
def vecino_toggle_bloqueo_view(request, pk):
    """Derecho de Bloqueo Temporal (ARCOPB): reservado al Superusuario técnico por seguridad de datos."""
    if not request.user.is_superuser:
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Vecinos',
            accion='Acceso Denegado (Solo Superusuario)',
            detalle=f"Intento bloqueado de modificar bloqueo ARCOPB del vecino #{pk} desde cuenta no-Superusuario.",
            nivel='ALERTA',
        )
        messages.error(request, "Por seguridad institucional, la modificación o bloqueo de datos de vecinos es exclusiva del Superusuario.")
        return redirect('vecinos_list')

    if request.method != 'POST':
        return redirect('vecinos_list')

    vecino = get_object_or_404(Vecino, pk=pk)
    if vecino.anonimizado:
        messages.warning(request, "Este registro ya se encuentra anonimizado definitivamente.")
        return redirect('vecinos_list')

    vecino.bloqueo_datos = not vecino.bloqueo_datos
    vecino.save(update_fields=['bloqueo_datos'])

    estado_txt = 'BLOQUEADO temporalmente' if vecino.bloqueo_datos else 'DESBLOQUEADO'
    registrar_evento_auditoria(
        request,
        modulo='Protección de Datos (ARCOPB)',
        accion='Derecho de Bloqueo de Datos',
        detalle=f"Vecino {vecino.rut} marcado como {estado_txt}.",
        nivel='ADVERTENCIA' if vecino.bloqueo_datos else 'INFO',
    )
    messages.success(request, f"El vecino {vecino.nombre_completo} quedó {estado_txt} (Ley N° 21.719).")
    return redirect('vecinos_list')


@roles_requeridos('ADMIN')
def vecino_anonimizar_view(request, pk):
    """
    Derecho de Supresión / Cancelación (ARCOPB): reservado al Superusuario técnico por seguridad de datos.
    """
    if not request.user.is_superuser:
        registrar_evento_auditoria(
            request,
            modulo='Seguridad / Vecinos',
            accion='Acceso Denegado (Solo Superusuario)',
            detalle=f"Intento bloqueado de anonimizar al vecino #{pk} desde cuenta no-Superusuario.",
            nivel='ALERTA',
        )
        messages.error(request, "Por seguridad institucional, la supresión o anonimización de vecinos es exclusiva del Superusuario.")
        return redirect('vecinos_list')

    if request.method != 'POST':
        return redirect('vecinos_list')

    vecino = get_object_or_404(Vecino, pk=pk)
    if vecino.anonimizado:
        messages.info(request, "Este vecino ya fue anonimizado anteriormente.")
        return redirect('vecinos_list')

    rut_anterior = vecino.rut
    tag = f"ANON-{vecino.id:05d}"

    vecino.rut = tag
    vecino.nombres = "Vecino"
    vecino.apellidos = f"Anonimizado #{vecino.id}"
    vecino.telefono = "000000000"
    vecino.correo = None
    vecino.direccion = "Dato suprimido por solicitud ARCOPB"
    vecino.activo = False
    vecino.bloqueo_datos = True
    vecino.anonimizado = True
    vecino.fecha_anonimizacion = timezone.now()
    vecino.save()

    # Anonimizar también snapshots de texto libre en actividades ligadas al vecino sin tocar sus métricas
    Actividad.objects.filter(vecino_solicitante=vecino).update(
        solicitante_nombre=f"Vecino Anonimizado #{vecino.id}",
        solicitante_rut=tag,
        solicitante_telefono="000000000",
    )

    registrar_evento_auditoria(
        request,
        modulo='Protección de Datos (ARCOPB)',
        accion='Anonimización Definitiva de Titular',
        detalle=f"Se ejecutó derecho de supresión/anonimización sobre registro #{vecino.id} (RUT previo: {rut_anterior} -> {tag}). Se conservan estadísticas agregadas sin datos personales.",
        nivel='ALERTA',
    )
    messages.success(
        request,
        f"Datos personales del titular suprimidos y anonimizados correctamente como {tag}, preservando las estadísticas de gestión."
    )
    return redirect('vecinos_list')


def politica_privacidad_view(request):
    """Pantalla institucional con la Política de Privacidad, Confidencialidad y Marco Legal del SGR."""
    func = getattr(request.user, 'funcionario', None) if request.user.is_authenticated else None
    return render(request, 'politica_privacidad.html', {'funcionario': func})


def terminos_condiciones_view(request):
    """Pantalla institucional de consulta permanente de los Términos y Condiciones de Uso y Confidencialidad del SGR."""
    func = getattr(request.user, 'funcionario', None) if request.user.is_authenticated else None
    return render(request, 'terminos_condiciones.html', {'funcionario': func})



