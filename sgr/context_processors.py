import json
from django.urls import reverse, NoReverseMatch


def _safe_reverse(name):
    try:
        return reverse(name)
    except NoReverseMatch:
        return '/'


def tour_context(request):
    """
    Inyecta la configuración del Tour Virtual Progresivo y del Centro de Ayuda
    por niveles en todas las vistas autenticadas que extienden de base.html.
    """
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {'sgr_tour_config': None, 'sgr_session_guard_json': ''}

    user = request.user
    func = getattr(user, 'funcionario', None)

    if user.is_superuser:
        # El Superusuario está aislado exclusivamente al Centro de Administración
        nombre = user.get_full_name().strip() or user.username
        rol = 'Superusuario · Panel Admin'
        cargo = 'Administración Técnica SGR'
        delegacion = 'Panel Exclusivo de Administración'
        vistos = (
            func.tutoriales_vistos
            if (func and isinstance(func.tutoriales_vistos, dict))
            else request.session.get('sgr_tutoriales_vistos', {})
        )
        if not isinstance(vistos, dict):
            vistos = {}
        permisos = {
            'is_superuser': True,
            'es_admin': False,
            'es_solo_funcionario': False,
            'puede_asignar_metas': False,
            'puede_operar_flujos': False,
            'puede_verificar': False,
            'puede_ver_reportes': False,
            'puede_gestionar_usuarios': False,
        }
    elif func:
        nombre = func.nombre_completo
        rol = func.etiqueta_roles
        cargo = func.cargo.nombre
        delegacion = 'Todas las Delegaciones' if func.es_admin else func.delegacion.nombre
        vistos = func.tutoriales_vistos if isinstance(func.tutoriales_vistos, dict) else {}
        permisos = {
            'is_superuser': False,
            'es_admin': bool(func.es_admin),
            'es_solo_funcionario': bool(func.es_solo_funcionario),
            'puede_asignar_metas': bool(func.puede_asignar_metas),
            'puede_operar_flujos': bool(func.puede_operar_flujos),
            'puede_verificar': bool(func.puede_verificar),
            'puede_ver_reportes': bool(func.puede_ver_reportes),
            'puede_gestionar_usuarios': bool(func.puede_gestionar_usuarios),
        }
    else:
        nombre = user.get_full_name().strip() or user.username
        rol = 'Usuario SGR'
        cargo = 'Usuario'
        delegacion = 'La Serena'
        vistos = request.session.get('sgr_tutoriales_vistos', {})
        if not isinstance(vistos, dict):
            vistos = {}
        permisos = {
            'is_superuser': False,
            'es_admin': False,
            'es_solo_funcionario': False,
            'puede_asignar_metas': False,
            'puede_operar_flujos': False,
            'puede_verificar': False,
            'puede_ver_reportes': False,
            'puede_gestionar_usuarios': False,
        }

    resolver = getattr(request, 'resolver_match', None)
    url_name = resolver.url_name if resolver else ''

    rutas = {
        'dashboard_inicio': _safe_reverse('dashboard_inicio'),
        'dashboard_cumplimiento': _safe_reverse('dashboard_cumplimiento'),
        'dashboard_aprobadas': _safe_reverse('dashboard_aprobadas'),
        'dashboard_pendientes': _safe_reverse('dashboard_pendientes'),
        'dashboard_vencidos': _safe_reverse('dashboard_vencidos'),
        'asignacion_metas': _safe_reverse('asignacion_metas'),
        'actividades_list': _safe_reverse('actividades_list'),
        'seguimiento_list': _safe_reverse('seguimiento_list'),
        'tubo_compromisos': _safe_reverse('tubo_compromisos'),
        'tubo_cartas': _safe_reverse('tubo_cartas'),
        'gestiones_sociales': _safe_reverse('gestiones_sociales'),
        'hitos_list': _safe_reverse('hitos_list'),
        'bandeja_verificacion': _safe_reverse('bandeja_verificacion'),
        'reportes_bitacora': _safe_reverse('reportes_bitacora'),
        'vecinos_list': _safe_reverse('vecinos_list'),
        'juntas_list': _safe_reverse('juntas_list'),
        'funcionarios_list': _safe_reverse('funcionarios_list'),
        'admin_sgr_home': _safe_reverse('admin_sgr_home'),
    }

    # Guardia de cierre de ventana/sesión (solo cierra al cerrar la ventana/pestaña, NUNCA al recargar)
    session_token = request.session.get('sgr_window_token')
    session_ack = request.session.get('sgr_window_ack', False)
    logout_url = _safe_reverse('logout') + '?razon=ventana_cerrada'
    ack_url = _safe_reverse('api_sesion_ventana_ack')

    if not session_token:
        guard_data = {
            'needs_logout': True,
            'init': False,
            'token': '',
            'logout_url': logout_url,
            'ack_url': ack_url,
        }
    elif not session_ack:
        # NO marcamos sgr_window_ack aquí durante el GET: se confirma vía POST
        # únicamente cuando el navegador real guarda el token en sessionStorage + window.name.
        guard_data = {
            'needs_logout': False,
            'init': True,
            'token': session_token,
            'logout_url': logout_url,
            'ack_url': ack_url,
        }
    else:
        guard_data = {
            'needs_logout': False,
            'init': False,
            'token': session_token,
            'logout_url': logout_url,
            'ack_url': ack_url,
        }

    return {
        'sgr_session_guard_json': json.dumps(guard_data),
        'sgr_tour_config': {
            'usuario': {
                'nombre': nombre,
                'rol': rol,
                'cargo': cargo,
                'delegacion': delegacion,
            },
            'permisos': permisos,
            'url_name': url_name,
            'vistos': vistos,
            'endpoints': {
                'marcar': _safe_reverse('api_tutorial_marcar'),
                'reiniciar': _safe_reverse('api_tutorial_reiniciar'),
            },
            'rutas': rutas,
        }
    }

