from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError, PermissionDenied
from django.db.models import Sum
from django.utils import timezone


# ==============================================================================
# 1. TABLAS MAESTRAS Y ORGANIZACIONALES
# ==============================================================================

class Delegacion(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=120, unique=True)
    direccion = models.CharField(max_length=250, blank=True)
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Delegacion.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"DEL-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Territorio(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField(blank=True)
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='territorios')
    activo = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Territorio.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"TER-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre} ({self.delegacion.nombre})"


class Cargo(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Cargo.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"CAR-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Rol(models.Model):
    ROLES_SISTEMA = [
        ('ADMIN', 'Administrador'),
        ('DELEGADO', 'Delegado o Supervisor'),
        ('FUNCIONARIO', 'Funcionario'),
        ('VERIFICADOR', 'Verificador'),
    ]
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=30, choices=ROLES_SISTEMA, unique=True)
    permisos = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Rol.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"ROL-{secuencia:02d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.get_nombre_display()


class Funcionario(models.Model):
    ESTADOS_CUENTA = [
        ('PENDIENTE', 'Pendiente de Activación'),
        ('ACTIVO', 'Activo'),
        ('BLOQUEADO', 'Bloqueado Temporalmente'),
        ('INACTIVO', 'Inactivo'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='funcionario')
    rut = models.CharField(max_length=15, unique=True)
    nombres = models.CharField(max_length=120)
    apellidos = models.CharField(max_length=120)
    correo = models.EmailField(unique=True)
    telefono = models.CharField(max_length=30, blank=True)
    cargo = models.ForeignKey(Cargo, on_delete=models.PROTECT, related_name='funcionarios')
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='funcionarios')
    roles = models.ManyToManyField(Rol, related_name='funcionarios')
    estado = models.CharField(max_length=20, choices=ESTADOS_CUENTA, default='ACTIVO')
    debe_cambiar_clave = models.BooleanField(default=False)
    intentos_fallidos = models.PositiveIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    codigo_recuperacion = models.CharField(max_length=6, null=True, blank=True)
    codigo_expiracion = models.DateTimeField(null=True, blank=True)
    ultimo_acceso = models.DateTimeField(null=True, blank=True)
    tutoriales_vistos = models.JSONField(default=dict, blank=True, editable=False)
    mfa_habilitado = models.BooleanField(default=False, verbose_name="Doble Factor (MFA por Correo)")
    codigo_mfa = models.CharField(max_length=6, null=True, blank=True, editable=False)
    codigo_mfa_expiracion = models.DateTimeField(null=True, blank=True, editable=False)
    acepto_confidencialidad = models.BooleanField(default=False, editable=False)
    fecha_confidencialidad = models.DateTimeField(null=True, blank=True, editable=False)

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}"

    def tiene_rol(self, codigo_rol):
        return self.roles.filter(nombre=codigo_rol, activo=True).exists()

    @property
    def es_admin(self):
        return self.user.is_superuser or self.tiene_rol('ADMIN')

    @property
    def es_delegado(self):
        return self.tiene_rol('DELEGADO')

    @property
    def es_verificador(self):
        return self.tiene_rol('VERIFICADOR')

    @property
    def es_funcionario_rol(self):
        return self.tiene_rol('FUNCIONARIO')

    @property
    def es_solo_funcionario(self):
        return self.es_funcionario_rol and not (self.es_admin or self.es_delegado or self.es_verificador)

    @property
    def puede_asignar_metas(self):
        return self.es_admin or self.es_delegado

    @property
    def puede_verificar(self):
        return self.es_admin or self.es_verificador

    @property
    def puede_ver_reportes(self):
        return self.es_admin

    @property
    def puede_dictaminar(self):
        return self.es_verificador

    @property
    def puede_gestionar_usuarios(self):
        return self.es_admin

    @property
    def puede_operar_flujos(self):
        return self.es_admin or self.es_delegado or self.es_funcionario_rol

    @property
    def etiqueta_roles(self):
        if self.user.is_superuser and not self.roles.exists():
            return "Desarrollador / Admin"
        nombres = [r.get_nombre_display() for r in self.roles.filter(activo=True)]
        return " · ".join(nombres) if nombres else "Sin Rol"

    def __str__(self):
        return f"{self.nombre_completo} - {self.cargo.nombre} ({self.delegacion.nombre})"


# ==============================================================================
# 2. VECINOS, JUNTAS DE VECINOS E HITOS
# ==============================================================================

class Vecino(models.Model):
    rut = models.CharField(max_length=15, unique=True)
    nombres = models.CharField(max_length=120)
    apellidos = models.CharField(max_length=120)
    telefono = models.CharField(max_length=30)
    correo = models.EmailField(blank=True, null=True)
    direccion = models.CharField(max_length=200, default='')
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name='vecinos')
    activo = models.BooleanField(default=True)
    consentimiento_datos = models.BooleanField(
        default=True,
        verbose_name="Constancia de licitud y aviso de privacidad (Ley 19.628 / 21.719)"
    )
    fecha_consentimiento = models.DateTimeField(null=True, blank=True)
    bloqueo_datos = models.BooleanField(
        default=False,
        verbose_name="Datos bloqueados temporalmente (Derecho de Bloqueo ARCOPB)"
    )
    anonimizado = models.BooleanField(default=False, editable=False)
    fecha_anonimizacion = models.DateTimeField(null=True, blank=True, editable=False)

    def save(self, *args, **kwargs):
        if self.consentimiento_datos and not self.fecha_consentimiento:
            self.fecha_consentimiento = timezone.now()
        super().save(*args, **kwargs)

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}"

    def __str__(self):
        return f"{self.nombre_completo} ({self.rut})"


class JuntaVecinos(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=150)
    direccion = models.CharField(max_length=250)
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='juntas')
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name='juntas')
    fecha_constitucion = models.DateField()
    activa = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = JuntaVecinos.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"JJVV-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class ParticipacionJunta(models.Model):
    vecino = models.ForeignKey(Vecino, on_delete=models.CASCADE, related_name='participaciones')
    junta = models.ForeignKey(JuntaVecinos, on_delete=models.CASCADE, related_name='integrantes')
    es_dirigente = models.BooleanField(default=False)
    cargo_directiva = models.CharField(max_length=80, blank=True, help_text="Ej: Presidente, Secretario, Socio")
    fecha_incorporacion = models.DateField(default=timezone.now)
    activo = models.BooleanField(default=True)

    class Meta:
        unique_together = ('vecino', 'junta')

    def __str__(self):
        rol = f"Dirigente ({self.cargo_directiva})" if self.es_dirigente else "Socio"
        return f"{self.vecino.nombre_completo} en {self.junta.nombre} [{rol}]"


class Hito(models.Model):
    ESTADOS_HITO = [
        ('PLANIFICADO', 'Planificado'),
        ('PROXIMO', 'Próximo'),
        ('EN_EJECUCION', 'En Ejecución'),
        ('FINALIZADO', 'Finalizado'),
        ('VENCIDO', 'Vencido'),
        ('CANCELADO', 'Cancelado'),
    ]
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True)
    periodicidad = models.CharField(max_length=80, help_text="Ej: Anual, Trimestral, Mensual, Único")
    fecha_inicio = models.DateField()
    fecha_termino = models.DateField()
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='hitos')
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name='hitos')
    responsables = models.ManyToManyField(Funcionario, related_name='hitos_asignados')
    estado = models.CharField(max_length=20, choices=ESTADOS_HITO, default='PLANIFICADO')

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Hito.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"HT-{secuencia:04d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"


# ==============================================================================
# 3. TRIMESTRES, METAS Y ASIGNACIÓN INDIVIDUAL
# ==============================================================================

class Trimestre(models.Model):
    ESTADOS_TRIMESTRE = [
        ('ABIERTO', 'Abierto / En Curso'),
        ('CERRADO', 'Cerrado'),
        ('REABIERTO', 'Reabierto con Autorización'),
    ]
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=100)
    anio = models.PositiveIntegerField(default=2026)
    numero = models.PositiveSmallIntegerField(choices=[(1, 'T1'), (2, 'T2'), (3, 'T3'), (4, 'T4')])
    fecha_inicio = models.DateField()
    fecha_termino = models.DateField()
    estado = models.CharField(max_length=20, choices=ESTADOS_TRIMESTRE, default='ABIERTO')

    class Meta:
        unique_together = ('anio', 'numero')

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = f"TRI-{self.anio}-T{self.numero}"
        super().save(*args, **kwargs)

    @property
    def dias_totales(self):
        return max((self.fecha_termino - self.fecha_inicio).days + 1, 1)

    @property
    def porcentaje_esperado_hoy(self):
        hoy = timezone.now().date()
        if hoy < self.fecha_inicio:
            return 0.0
        if hoy >= self.fecha_termino:
            return 100.0
        dias_transcurridos = (hoy - self.fecha_inicio).days + 1
        return round((dias_transcurridos / self.dias_totales) * 100.0, 1)

    def __str__(self):
        return f"{self.nombre} ({self.anio})"


class Meta(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=160)
    descripcion = models.TextField(blank=True)
    tipo = models.CharField(max_length=80, default='Operativa')
    unidad_medida = models.CharField(max_length=60, default='Atenciones / Gestiones')
    requiere_evidencia = models.BooleanField(default=True)
    activa = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Meta.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"MT-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"


class AsignacionMeta(models.Model):
    funcionario = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='metas_asignadas')
    meta = models.ForeignKey(Meta, on_delete=models.PROTECT, related_name='asignaciones')
    trimestre = models.ForeignKey(Trimestre, on_delete=models.PROTECT, related_name='asignaciones')
    cantidad_objetivo = models.PositiveIntegerField(help_text="Meta cuantitativa a cumplir en el trimestre")
    ponderacion = models.DecimalField(max_digits=5, decimal_places=2, help_text="Porcentaje de ponderación (Ej: 25.00)")
    fecha_asignacion = models.DateTimeField(auto_now_add=True)
    observacion = models.TextField(blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        unique_together = ('funcionario', 'meta', 'trimestre')

    def clean(self):
        if not self.cantidad_objetivo or self.cantidad_objetivo <= 0:
            raise ValidationError("Debe registrar una meta cuantitativa (cantidad objetivo) mayor a 0.")

        if self.trimestre_id and self.trimestre.estado == 'CERRADO':
            raise ValidationError(f"El trimestre {self.trimestre} está cerrado y no admite nuevas asignaciones ni modificaciones.")

        if self.funcionario_id and self.trimestre_id and self.activa:
            otras_ponderaciones = AsignacionMeta.objects.filter(
                funcionario=self.funcionario,
                trimestre=self.trimestre,
                activa=True
            ).exclude(pk=self.pk).aggregate(total=Sum('ponderacion'))['total'] or 0

            suma_total = float(otras_ponderaciones) + float(self.ponderacion or 0)
            if suma_total > 100.0:
                disponible = round(100.0 - float(otras_ponderaciones), 2)
                raise ValidationError(
                    f"La sumatoria de ponderaciones para {self.funcionario.nombre_completo} en {self.trimestre.nombre} "
                    f"llegaría a {suma_total}%, superando el máximo de 100%. Porcentaje disponible: {disponible}%."
                )

    @property
    def actividades_aprobadas_count(self):
        return self.actividades.filter(estado_verificacion='APROBADA_PONDERA').count()

    @property
    def porcentaje_cumplimiento_real(self):
        if self.cantidad_objetivo <= 0:
            return 0.0
        pct = (self.actividades_aprobadas_count / self.cantidad_objetivo) * 100.0
        return round(pct, 1)

    @property
    def porcentaje_cumplimiento_aplicable(self):
        return min(self.porcentaje_cumplimiento_real, 120.0)

    @property
    def porcentaje_faltante(self):
        return max(round(100.0 - self.porcentaje_cumplimiento_real, 1), 0.0)

    @property
    def resultado_ponderado(self):
        return round((self.porcentaje_cumplimiento_aplicable * float(self.ponderacion)) / 100.0, 2)

    def __str__(self):
        return f"{self.funcionario.nombre_completo} | {self.meta.nombre} ({self.ponderacion}%)"


# ==============================================================================
# 4. ACTIVIDADES, SEGUIMIENTO (5 ETAPAS), TUBO DE GESTIÓN Y VERIFICACIÓN
# ==============================================================================

class TipoAtencion(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = TipoAtencion.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"TAT-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class SubtipoAtencion(models.Model):
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    tipo_atencion = models.ForeignKey(TipoAtencion, on_delete=models.CASCADE, related_name='subtipos')
    nombre = models.CharField(max_length=120)
    activo = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = SubtipoAtencion.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"SUB-{secuencia:03d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.tipo_atencion.nombre} -> {self.nombre}"


class Actividad(models.Model):
    ORIGENES = [
        ('INTERNO', 'Solicitud Interna'),
        ('EXTERNO', 'Vecino / Comunidad (Externo)'),
        ('TERRENO', 'Levantamiento en Terreno'),
    ]
    TIPOS_SOLICITANTE = [
        ('VECINO', 'Vecino Particular'),
        ('JUNTA', 'Junta de Vecinos (JJVV)'),
        ('OTRO', 'Otro / Interno'),
    ]
    ESTADOS_VERIFICACION = [
        ('PENDIENTE', 'Pendiente de Revisión'),
        ('APROBADA_PONDERA', 'Aprobada y Pondera'),
        ('APROBADA_NO_PONDERA', 'Aprobada y No Pondera'),
        ('SOLICITUD_ANTECEDENTES', 'Solicitud de Antecedentes'),
        ('RECHAZADA', 'Rechazada'),
        ('ANULADA', 'Anulada'),
    ]
    ESTADOS_TUBO = [
        ('PENDIENTE', 'Pendiente'),
        ('EN_PROCESO', 'En Proceso'),
        ('REALIZADO', 'Realizado'),
        ('CERRADO', 'Cerrado'),
        ('NO_APLICA', 'No Aplica'),
        ('VENCIDO', 'Vencido'),
    ]
    ETAPAS_SEGUIMIENTO = [
        (1, '1. Entrada / Solicitud'),
        (2, '2. Evidencia del Problema'),
        (3, '3. Proceso / Asignación Reparación'),
        (4, '4. Evidencia Terminada'),
        (5, '5. Salida / Finalizado'),
    ]

    codigo = models.CharField(max_length=20, unique=True, editable=False)
    fecha_registro = models.DateTimeField(auto_now_add=True)
    fecha_actividad = models.DateField(default=timezone.now)
    funcionario_autor = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='actividades_creadas')
    meta_asignada = models.ForeignKey(AsignacionMeta, on_delete=models.PROTECT, related_name='actividades')
    hito = models.ForeignKey(Hito, on_delete=models.SET_NULL, null=True, blank=True, related_name='actividades')
    tipo_actividad = models.CharField(max_length=120)
    descripcion = models.TextField()
    origen = models.CharField(max_length=20, choices=ORIGENES, default='EXTERNO')

    # Solicitante separado: Vecino Particular o Junta de Vecinos (JJVV)
    tipo_solicitante = models.CharField(max_length=20, choices=TIPOS_SOLICITANTE, default='VECINO')
    vecino_solicitante = models.ForeignKey(Vecino, on_delete=models.SET_NULL, null=True, blank=True)
    junta_solicitante = models.ForeignKey(
        JuntaVecinos, on_delete=models.SET_NULL, null=True, blank=True, related_name='actividades_solicitadas'
    )
    solicitante_nombre = models.CharField(max_length=150)
    solicitante_rut = models.CharField(max_length=20, blank=True)
    solicitante_telefono = models.CharField(max_length=30, blank=True)
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT, related_name='actividades')

    # Seguimiento de 5 Etapas (Entrada -> Evidencia Problema -> Proceso -> Evidencia Terminada -> Salida)
    etapa_seguimiento = models.PositiveSmallIntegerField(choices=ETAPAS_SEGUIMIENTO, default=1)
    fecha_etapa_2 = models.DateField(null=True, blank=True, help_text="Fecha de verificación del problema en terreno")
    obs_etapa_2 = models.TextField(blank=True, help_text="Observación al verificar el problema")
    fecha_etapa_3 = models.DateField(null=True, blank=True, help_text="Fecha de asignación a unidad/empresa reparadora")
    entidad_reparacion = models.CharField(max_length=150, blank=True, help_text="Ej: Empresa Eléctrica / Operaciones / DISERCO")
    obs_etapa_3 = models.TextField(blank=True, help_text="Detalle del proceso o derivación")
    fecha_etapa_4 = models.DateField(null=True, blank=True, help_text="Fecha de verificación de trabajo terminado")
    obs_etapa_4 = models.TextField(blank=True, help_text="Observación de término en terreno")
    fecha_etapa_5 = models.DateField(null=True, blank=True, help_text="Fecha de cierre final y salida")
    obs_etapa_5 = models.TextField(blank=True, help_text="Observación de cierre definitivo")

    # Campos del Tubo de Gestión
    ingresa_al_tubo = models.BooleanField(default=False)
    responsable_tubo = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='compromisos_tubo')
    area_apoyo = models.CharField(max_length=120, blank=True, help_text="Ej: DISERCO, Tránsito, Alumbrado Público")
    fecha_compromiso = models.DateField(null=True, blank=True)
    estado_tubo = models.CharField(max_length=20, choices=ESTADOS_TUBO, default='PENDIENTE')
    avances_observaciones = models.TextField(blank=True)
    fecha_cierre = models.DateField(null=True, blank=True)

    # Estado de Verificación
    estado_verificacion = models.CharField(max_length=30, choices=ESTADOS_VERIFICACION, default='PENDIENTE')
    observacion_verificador = models.TextField(blank=True)
    verificado_por = models.ForeignKey(
        Funcionario, on_delete=models.SET_NULL, null=True, blank=True, related_name='actividades_verificadas'
    )
    fecha_verificacion = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = Actividad.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"AC-{secuencia:04d}"

        if self.junta_solicitante and not self.solicitante_nombre:
            self.solicitante_nombre = self.junta_solicitante.nombre

        if self.estado_verificacion == 'APROBADA_PONDERA' and self.etapa_seguimiento < 5:
            self.etapa_seguimiento = 5
            if not self.fecha_etapa_5:
                self.fecha_etapa_5 = timezone.localdate()

        # Sincronización bidireccional de estado VENCIDO en el Tubo según fecha_compromiso (hora local Chile)
        if self.ingresa_al_tubo and not self.esta_cerrada_o_finalizada:
            hoy = timezone.localdate()
            if self.fecha_compromiso:
                if hoy > self.fecha_compromiso and self.estado_tubo in ['PENDIENTE', 'EN_PROCESO']:
                    self.estado_tubo = 'VENCIDO'
                elif hoy <= self.fecha_compromiso and self.estado_tubo == 'VENCIDO':
                    # Si la fecha de compromiso fue actualizada a hoy o futuro, deja de estar vencida
                    self.estado_tubo = 'EN_PROCESO' if self.etapa_seguimiento >= 3 else 'PENDIENTE'
            elif self.estado_tubo == 'VENCIDO':
                self.estado_tubo = 'EN_PROCESO' if self.etapa_seguimiento >= 3 else 'PENDIENTE'
        super().save(*args, **kwargs)

    @property
    def bloqueada_edicion(self):
        return self.estado_verificacion in ['APROBADA_PONDERA', 'APROBADA_NO_PONDERA', 'RECHAZADA', 'ANULADA']

    @property
    def porcentaje_avance_seguimiento(self):
        return int((self.etapa_seguimiento / 5) * 100)

    @property
    def aporte_meta_porcentaje(self):
        if self.meta_asignada_id and self.meta_asignada.cantidad_objetivo > 0:
            return round(100.0 / self.meta_asignada.cantidad_objetivo, 1)
        return 0.0

    @property
    def evidencias_problema(self):
        return self.evidencias.filter(etapa='PROBLEMA')

    @property
    def evidencias_terminadas(self):
        return self.evidencias.filter(etapa='TERMINADO')

    @property
    def esta_cerrada_o_finalizada(self):
        return (
            self.estado_verificacion in ['APROBADA_PONDERA', 'APROBADA_NO_PONDERA', 'RECHAZADA', 'ANULADA']
            or self.estado_tubo == 'CERRADO'
        )

    @property
    def esta_vencida(self):
        if self.esta_cerrada_o_finalizada:
            return False
        # La fecha_compromiso es la fuente de verdad cuando existe (evita contradicciones al actualizar fecha)
        if self.fecha_compromiso:
            return timezone.localdate() > self.fecha_compromiso
        return self.estado_tubo == 'VENCIDO'

    @property
    def tiene_evidencias_pendientes_revision(self):
        return any(e.estado_revision in ('PENDIENTE', 'OBSERVADA') for e in self.evidencias.all())

    @property
    def todas_evidencias_previas_revisadas(self):
        """
        True solo si se completaron las 4 etapas anteriores (etapa_seguimiento >= 4),
        existe al menos una evidencia de Etapa 4 (Terminado) y TODAS las evidencias
        cargadas en etapas previas ya fueron dictaminadas como APROBADA o RECHAZADA
        (ninguna Pendiente ni Observada).
        """
        if self.etapa_seguimiento < 4:
            return False
        evs = list(self.evidencias.all())
        tiene_etapa_4 = any(e.etapa == 'TERMINADO' for e in evs)
        if not tiene_etapa_4:
            return False
        return all(e.estado_revision in ('APROBADA', 'RECHAZADA') for e in evs)

    @property
    def puede_dictaminar_final(self):
        """
        El Verificador/Supervisor SOLO puede cerrar la actividad cuando está en Etapa 5
        (nunca en Etapa 1, 2, 3 ni 4) y las 4 etapas anteriores han sido aprobadas o rechazadas.
        """
        if self.esta_cerrada_o_finalizada:
            return False
        return self.etapa_seguimiento == 5 and self.todas_evidencias_previas_revisadas

    @property
    def puede_aprobar_ponderar(self):
        """
        En Etapa 5, solo puede aprobar/ponderar si cuenta con al menos una evidencia
        APROBADA en Etapa 4 (Terminado) y, de existir evidencias en Etapa 2 (Problema),
        al menos una de ellas también fue APROBADA.
        """
        if not self.puede_dictaminar_final:
            return False
        evs = list(self.evidencias.all())
        if not any(e.etapa == 'TERMINADO' and e.estado_revision == 'APROBADA' for e in evs):
            return False
        evs_problema = [e for e in evs if e.etapa == 'PROBLEMA']
        if evs_problema and not any(e.estado_revision == 'APROBADA' for e in evs_problema):
            return False
        return True

    @property
    def dias_plazo_info(self):
        if self.esta_cerrada_o_finalizada:
            return None
        if self.fecha_compromiso:
            hoy = timezone.localdate()
            delta = (self.fecha_compromiso - hoy).days
            if delta > 1:
                return {'estado': 'EN_PLAZO', 'dias': delta, 'texto': f"Quedan {delta} días"}
            if delta == 1:
                return {'estado': 'EN_PLAZO', 'dias': 1, 'texto': "Queda 1 día"}
            if delta == 0:
                return {'estado': 'EN_PLAZO', 'dias': 0, 'texto': "Vence hoy"}
            dias_atraso = abs(delta)
            if dias_atraso == 1:
                return {'estado': 'VENCIDA', 'dias': 1, 'texto': "Vencida hace 1 día"}
            return {'estado': 'VENCIDA', 'dias': dias_atraso, 'texto': f"Vencida hace {dias_atraso} días"}
        if self.estado_tubo == 'VENCIDO':
            return {'estado': 'VENCIDA', 'dias': 0, 'texto': "Vencida"}
        return None

    def __str__(self):
        return f"{self.codigo} - {self.descripcion[:50]}"


# ==============================================================================
# 5. TUBO DE CARTAS, GESTIONES SOCIALES, EVIDENCIAS Y BITÁCORA
# ==============================================================================

class TuboCarta(models.Model):
    ESTADOS_CARTA = [
        ('INGRESADA', 'Ingresada'),
        ('DERIVADA', 'Derivada'),
        ('EN_PROCESO', 'En Proceso'),
        ('APROBADA', 'Aprobada'),
        ('FINALIZADA', 'Finalizada'),
        ('NO_APLICA', 'No Aplica'),
    ]
    TIPOS_DOCUMENTO = [
        ('ESCRITA', 'Carta Escrita (Texto)'),
        ('PDF', 'Documento PDF Adjunto'),
    ]
    codigo = models.CharField(max_length=20, unique=True, editable=False)
    numero_carta = models.CharField(max_length=50, unique=True)
    fecha_ingreso = models.DateField(default=timezone.now)
    remitente = models.CharField(max_length=150)
    destinatario = models.CharField(max_length=150)
    telefono = models.CharField(max_length=30, blank=True)
    tipo_documento = models.CharField(
        max_length=10,
        choices=TIPOS_DOCUMENTO,
        default='ESCRITA',
        verbose_name='Formato de la Carta'
    )
    asunto = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name='Asunto / Motivo'
    )
    materia = models.TextField(blank=True, default='', verbose_name='Contenido / Cuerpo de la Carta')
    archivo_pdf = models.FileField(
        upload_to='cartas_pdf/%Y/%m/',
        blank=True,
        null=True,
        verbose_name='Archivo PDF de la Carta'
    )
    hash_sha256 = models.CharField(max_length=64, blank=True, default='', editable=False)
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='cartas')
    responsable_seguimiento = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='cartas_asignadas')
    area_derivada = models.CharField(max_length=120, blank=True)
    fecha_respuesta_compromiso = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=20, choices=ESTADOS_CARTA, default='INGRESADA')
    pronunciamiento = models.TextField(blank=True)
    observaciones = models.TextField(blank=True)
    fecha_cierre = models.DateField(null=True, blank=True)

    @property
    def motivo_resumen(self):
        if self.asunto and self.asunto.strip():
            return self.asunto.strip()
        if self.materia and self.materia.strip():
            texto = self.materia.strip()
            return (texto[:95] + '...') if len(texto) > 95 else texto
        if self.archivo_pdf:
            return 'Documento PDF adjunto'
        return 'Sin asunto especificado'

    def save(self, *args, **kwargs):
        from .security_utils import calcular_sha256_archivo, sanitizar_nombre_archivo_uuid

        if not self.codigo:
            ultimo = TuboCarta.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"CA-{secuencia:04d}"
        if self.archivo_pdf and not getattr(self.archivo_pdf, '_committed', True):
            sanitizar_nombre_archivo_uuid(self.archivo_pdf, prefijo='carta')
            self.hash_sha256 = calcular_sha256_archivo(self.archivo_pdf)
        elif self.archivo_pdf and not self.hash_sha256:
            try:
                self.hash_sha256 = calcular_sha256_archivo(self.archivo_pdf)
            except Exception:
                pass
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo} (Carta N° {self.numero_carta}) - {self.remitente}"


class Evidencia(models.Model):
    ETAPAS_EVIDENCIA = [
        ('PROBLEMA', 'Evidencia del Problema (Antes)'),
        ('TERMINADO', 'Evidencia Terminada (Después)'),
        ('GENERAL', 'Respaldo General'),
    ]
    ESTADOS_REVISION = [
        ('PENDIENTE', 'Pendiente de Revisión'),
        ('APROBADA', 'Aprobada'),
        ('OBSERVADA', 'Solicita Antecedentes'),
        ('RECHAZADA', 'Rechazada'),
    ]
    codigo = models.CharField(max_length=30, unique=True, editable=False)
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, related_name='evidencias')
    archivo = models.FileField(upload_to='evidencias/%Y/%m/')
    etapa = models.CharField(max_length=20, choices=ETAPAS_EVIDENCIA, default='PROBLEMA')
    tipo_archivo = models.CharField(max_length=40, default='Fotografía / Documento')
    autor = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='evidencias_subidas')
    fecha_carga = models.DateTimeField(auto_now_add=True)
    observacion = models.TextField(blank=True)
    hash_sha256 = models.CharField(max_length=64, blank=True, default='', editable=False)
    estado_revision = models.CharField(max_length=25, choices=ESTADOS_REVISION, default='PENDIENTE')
    observacion_revision = models.TextField(blank=True, default='')
    revisado_por = models.ForeignKey(
        Funcionario, on_delete=models.SET_NULL, null=True, blank=True, related_name='evidencias_revisadas'
    )
    fecha_revision = models.DateTimeField(null=True, blank=True)

    @property
    def etapa_seguimiento_referencia(self):
        if self.etapa == 'PROBLEMA':
            return 'Etapa 2 · Problema (Antes)'
        if self.etapa == 'TERMINADO':
            return 'Etapa 4 · Terminada (Después)'
        return 'Etapa 3 · Proceso / Respaldo'

    def save(self, *args, **kwargs):
        from .security_utils import calcular_sha256_archivo, sanitizar_nombre_archivo_uuid

        if not self.codigo:
            cant = self.actividad.evidencias.count() + 1
            self.codigo = f"EV-{self.actividad.codigo}-{cant:02d}"
        if self.archivo and not getattr(self.archivo, '_committed', True):
            sanitizar_nombre_archivo_uuid(self.archivo, prefijo='ev')
            self.hash_sha256 = calcular_sha256_archivo(self.archivo)
        elif self.archivo and not self.hash_sha256:
            try:
                self.hash_sha256 = calcular_sha256_archivo(self.archivo)
            except Exception:
                pass
        super().save(*args, **kwargs)

    def __str__(self):
        return self.codigo


class HistorialTubo(models.Model):
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, null=True, blank=True, related_name='historial_tubo')
    carta = models.ForeignKey(TuboCarta, on_delete=models.CASCADE, null=True, blank=True, related_name='historial_carta')
    estado_anterior = models.CharField(max_length=40, blank=True)
    estado_nuevo = models.CharField(max_length=40)
    responsable_anterior = models.ForeignKey(
        Funcionario, on_delete=models.SET_NULL, null=True, blank=True, related_name='reasignaciones_salientes'
    )
    responsable_nuevo = models.ForeignKey(
        Funcionario, on_delete=models.SET_NULL, null=True, blank=True, related_name='reasignaciones_entrantes'
    )
    autor = models.ForeignKey(Funcionario, on_delete=models.PROTECT)
    motivo_observacion = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionDenied("El historial del Tubo es inmutable y no puede ser alterado (Ley N° 21.180 / N° 21.663).")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("El historial del Tubo es inmutable y no puede ser eliminado (Ley N° 21.180 / N° 21.663).")

    def __str__(self):
        return f"Cambio a {self.estado_nuevo} ({self.fecha.strftime('%d/%m/%Y %H:%M')})"


class BitacoraAuditoria(models.Model):
    NIVELES_EVENTO = [
        ('INFO', 'Informativo'),
        ('ADVERTENCIA', 'Advertencia'),
        ('ALERTA', 'Alerta de Seguridad'),
        ('CRITICO', 'Incidente Crítico'),
    ]
    usuario = models.ForeignKey(Funcionario, on_delete=models.SET_NULL, null=True, blank=True)
    actor_etiqueta = models.CharField(max_length=160, blank=True, default='')
    modulo = models.CharField(max_length=80)
    accion = models.CharField(max_length=120)
    detalle = models.TextField()
    ip_origen = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default='')
    nivel = models.CharField(max_length=15, choices=NIVELES_EVENTO, default='INFO')
    fecha_hora = models.DateTimeField(auto_now_add=True)

    @property
    def autor_display(self):
        if self.actor_etiqueta:
            return self.actor_etiqueta
        if self.usuario_id:
            try:
                if self.usuario.user.is_superuser:
                    return f"{self.usuario.nombre_completo} (Superusuario · @{self.usuario.user.username})"
            except Exception:
                pass
            return self.usuario.nombre_completo
        return "Sistema"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionDenied("La Bitácora de Auditoría es inmutable y no puede modificarse (Ley N° 21.663 / Ley N° 21.459).")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("La Bitácora de Auditoría es inmutable y debe conservarse por al menos 12 meses (Ley N° 21.663).")

    def __str__(self):
        return f"[{self.fecha_hora.strftime('%d/%m/%Y %H:%M')}] {self.modulo}: {self.accion}"


# ==============================================================================
# 6. MÓDULO DE GESTIONES SOCIALES (LAS 3 ETAPAS)
# ==============================================================================

class GestionSocial(models.Model):
    ESTADOS_GESTION = [
        ('INGRESADA', 'Ingresada (Pendiente Visita)'),
        ('VISITA_REALIZADA', 'Visita Realizada'),
        ('INFORME_EMITIDO', 'Informe Emitido'),
        ('BENEFICIO_ENTREGADO', 'Beneficio Entregado'),
        ('RECHAZADA', 'Rechazada / No Califica'),
    ]

    codigo = models.CharField(max_length=20, unique=True, editable=False)
    fecha_ingreso = models.DateField(default=timezone.now)
    vecino = models.ForeignKey(Vecino, on_delete=models.CASCADE, related_name='gestiones_sociales')
    territorio = models.ForeignKey(Territorio, on_delete=models.PROTECT)
    asistente_social = models.ForeignKey(Funcionario, on_delete=models.PROTECT, related_name='casos_sociales')
    requerimiento = models.TextField(help_text="Problema o solicitud inicial del vecino")

    fecha_visita = models.DateField(null=True, blank=True, help_text="Etapa 1: Visita Domiciliaria")
    fecha_informe = models.DateField(null=True, blank=True, help_text="Etapa 2: Informe Social Emitido")
    fecha_beneficio = models.DateField(null=True, blank=True, help_text="Etapa 3: Beneficio Entregado")

    estado = models.CharField(max_length=30, choices=ESTADOS_GESTION, default='INGRESADA')
    observaciones = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        if not self.codigo:
            ultimo = GestionSocial.objects.order_by('-id').first()
            secuencia = (ultimo.id + 1) if ultimo else 1
            self.codigo = f"GS-{secuencia:04d}"

        if self.estado != 'RECHAZADA':
            if self.fecha_beneficio:
                self.estado = 'BENEFICIO_ENTREGADO'
            elif self.fecha_informe:
                self.estado = 'INFORME_EMITIDO'
            elif self.fecha_visita:
                self.estado = 'VISITA_REALIZADA'
            else:
                self.estado = 'INGRESADA'

        super().save(*args, **kwargs)

    @property
    def dias_demora(self):
        if self.fecha_ingreso:
            fecha_fin = self.fecha_beneficio if self.fecha_beneficio else timezone.now().date()
            demora = (fecha_fin - self.fecha_ingreso).days
            return max(demora, 0)
        return 0

    def __str__(self):
        return f"{self.codigo} - {self.vecino.nombre_completo}"
