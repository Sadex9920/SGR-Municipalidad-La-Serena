/* ==========================================================================
   SGR - CATÁLOGO DE AYUDA POR NIVELES Y GUIONES DETALLADOS DEL TOUR VIRTUAL
   Ilustre Municipalidad de La Serena
   ========================================================================== */
(function (window) {
    'use strict';

    // =========================================================================
    // 1. PASOS REUTILIZABLES (SIDEBAR, TOPBAR Y COMPONENTES COMUNES)
    // =========================================================================
    const PASOS_COMUNES = {
        sidebar_completo: {
            element: '[data-tour="sidebar-completo"]',
            popover: {
                title: 'Menú Lateral de Navegación',
                description:
                    'Desde esta barra lateral granate se accede a todos los módulos del SGR. ' +
                    '<strong>Las opciones visibles se adaptan automáticamente a su rol</strong> (Administrador, Delegado, Verificador o Funcionario), mostrando únicamente las herramientas autorizadas para su perfil.',
                side: 'right',
                align: 'start'
            }
        },
        sidebar_delegacion: {
            element: '[data-tour="sidebar-delegacion"]',
            popover: {
                title: 'Delegación Activa',
                description:
                    'Indica el alcance territorial con el que está operando actualmente. ' +
                    'Los perfiles <strong>Administrador</strong> y <strong>Desarrollador</strong> ven <em>Todas las Delegaciones</em>, mientras que los funcionarios y delegados operan sobre su delegación asignada.',
                side: 'right',
                align: 'center'
            }
        },
        sidebar_menu: {
            element: '[data-tour="sidebar-menu"]',
            popover: {
                title: 'Secciones Organizadas por Proceso',
                description:
                    'El menú agrupa el flujo institucional en bloques claros:<ul>' +
                    '<li><strong>Análisis y Control:</strong> Dashboard y Asignación de Metas.</li>' +
                    '<li><strong>Operación y Flujos:</strong> Actividades, Seguimiento de 5 Etapas, Tubo de Compromisos, Cartas, Gestiones Sociales e Hitos.</li>' +
                    '<li><strong>Revisión y Respaldo:</strong> Bandeja de Verificación y Reportes/Bitácora.</li>' +
                    '<li><strong>Mantenedores (CRUD):</strong> Vecinos, Juntas de Vecinos y Funcionarios.</li></ul>',
                side: 'right',
                align: 'start'
            }
        },
        topbar_barra: {
            element: '[data-tour="topbar-barra"]',
            popover: {
                title: 'Barra Superior de Estado y Perfil',
                description:
                    'Muestra en todo momento el nombre del sistema, el <strong>trimestre activo</strong> (cuando corresponde), su rol de acceso, su cargo/delegación y el botón de cierre seguro de sesión.',
                side: 'bottom',
                align: 'center'
            }
        },
        topbar_ayuda: {
            element: '[data-tour="topbar-ayuda"]',
            popover: {
                title: 'Botón de Centro de Ayuda (?)',
                description:
                    'Si en cualquier momento olvida cómo funciona una tarjeta KPI, un gráfico, un filtro o un formulario, haga clic en este círculo <strong>?</strong>. ' +
                    'Abrirá un menú <strong>organizado por niveles</strong> para repetir únicamente el tutorial puntual que necesite, sin interrumpir toda la pantalla.',
                side: 'bottom',
                align: 'end'
            }
        }
    };

    // =========================================================================
    // 2. DEFINICIÓN DE TODOS LOS TOURS (COMPLETOS POR VISTA Y MICRO-TOURS)
    // =========================================================================
    const TOURS = {
        // ---------------------------------------------------------------------
        // DASHBOARD PRINCIPAL (dashboard_inicio)
        // ---------------------------------------------------------------------
        dashboard_inicio: {
            titulo: 'Recorrido Completo: Dashboard Principal',
            steps: [
                PASOS_COMUNES.sidebar_completo,
                PASOS_COMUNES.sidebar_delegacion,
                PASOS_COMUNES.sidebar_menu,
                PASOS_COMUNES.topbar_ayuda,
                {
                    element: '[data-tour="dash-encabezado"]',
                    popover: {
                        title: 'Encabezado y Meta Esperada al Día',
                        description:
                            'Resume el alcance del panel que está visualizando y muestra la <strong>Meta Esperada Hoy (%)</strong>, calculada automáticamente según los días transcurridos del trimestre activo (con tope máximo aplicable del <strong>120%</strong>). Aquí también dispone de accesos directos para limpiar filtros o ir a registrar una nueva actividad.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-filtros"]',
                    popover: {
                        title: 'Filtros Dinámicos del Dashboard',
                        description:
                            'Al cambiar el <strong>Trimestre</strong>, la <strong>Delegación</strong> o el <strong>Funcionario</strong>, todas las tarjetas KPI, los 3 gráficos, las barras de metas y el semáforo se recalculan en vivo desde la base de datos. ' +
                            'Si selecciona una delegación, la lista de funcionarios se ajusta automáticamente a esa unidad.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-busqueda-tubo"]',
                    popover: {
                        title: 'Búsqueda Rápida en el Tubo',
                        description:
                            'Permite saltar directamente al <strong>Tubo de Compromisos</strong> buscando por código de actividad (ej: <em>AC-0001</em>), RUT del solicitante o nombre del vecino, sin tener que navegar primero al módulo.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="dash-kpis"]',
                    popover: {
                        title: '4 Tarjetas KPI Interactivas (Clickeables)',
                        description:
                            'Cada tarjeta no solo muestra el indicador en vivo: <strong>todas son botones clickeables</strong> que abren un <strong>Dashboard Exclusivo de Detalle</strong> conservando sus filtros actuales. ' +
                            'Al entrar por primera vez a cualquiera de ellas, verá también su propio tutorial detallado.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-cumplimiento"]',
                    popover: {
                        title: 'KPI 1: Cumplimiento General (Base 100%)',
                        description:
                            'Muestra el porcentaje ponderado de cumplimiento actual comparado contra la <strong>meta esperada al día</strong>. ' +
                            '<strong>Regla clave:</strong> únicamente contabiliza actividades dictaminadas como <em>Aprobada y Pondera</em> (tope 120% por meta individual). Haga clic aquí para ver la brecha y el desglose completo.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-aprobadas"]',
                    popover: {
                        title: 'KPI 2: Actividades Aprobadas',
                        description:
                            'Total de actividades que ya pasaron por el <strong>Verificador</strong> en estado <em>Aprobada y Pondera</em> y están sumando avance real a las metas. Al hacer clic podrá auditar el listado completo con sus archivos de evidencia.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-pendientes"]',
                    popover: {
                        title: 'KPI 3: Pendientes de Verificación',
                        description:
                            'Cantidad de actividades ingresadas que esperan revisión en la <strong>Bandeja del Verificador</strong>. Al entrar al detalle verá la cola ordenada por días de espera para priorizar las más antiguas.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-vencidos"]',
                    popover: {
                        title: 'KPI 4: Compromisos Vencidos',
                        description:
                            'Alerta inmediata sobre compromisos del <strong>Tubo de Gestión</strong> cuya fecha comprometida ya expiró sin cierre. Haga clic para revisar los días de atraso por responsable y gestionar cada caso.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="dash-grafico-tubo"]',
                    popover: {
                        title: 'Gráfico 1: Estado del Tubo de Compromisos',
                        description:
                            'Gráfico de barras verticales que distribuye los compromisos según su estado operativo: <strong>Pendiente</strong> (amarillo), <strong>En Proceso</strong> (azul), <strong>Realizado</strong> (verde claro), <strong>Cerrado</strong> (verde oscuro) y <strong>Vencido</strong> (rojo). Pase el cursor sobre cada barra para ver la cifra exacta.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-grafico-metas"]',
                    popover: {
                        title: 'Gráfico 2: Metas — Esperado Hoy vs. Real',
                        description:
                            'Compara horizontalmente cada meta asignada: la barra <strong>gris</strong> indica el porcentaje esperado a la fecha de hoy según el calendario del trimestre, y la barra <strong>granate</strong> muestra el cumplimiento real logrado (con tope visual de 120%).',
                        side: 'top',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="dash-grafico-tercero"]',
                    popover: {
                        title: 'Gráfico 3: Carga del Equipo o Verificación Personal',
                        description:
                            'Este gráfico se adapta a su perfil:<ul>' +
                            '<li><strong>Vista Equipo (Admin/Delegado/Verificador):</strong> barras apiladas con la carga de compromisos del Tubo por cada funcionario.</li>' +
                            '<li><strong>Vista Personal (Funcionario):</strong> gráfico de dona con el estado de verificación de sus propias actividades.</li></ul>',
                        side: 'top',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="dash-metas-detalle"]',
                    popover: {
                        title: 'Detalle de Metas Asignadas (Barras de Avance)',
                        description:
                            'Muestra cada meta individual con su responsable, <strong>ponderación (%)</strong>, relación <em>Aprobadas / Objetivo</em> y porcentaje aplicable (tope 120%). Así puede identificar exactamente qué meta impulsa o frena el cumplimiento.',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-tabla-tubo"]',
                    popover: {
                        title: 'Compromisos y Cartas Activas en el Tubo',
                        description:
                            'Resumen rápido de los compromisos ciudadanos y cartas con gestión vigente, mostrando código, solicitante/remitente, funcionario responsable, fecha comprometida y etiqueta de estado.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-semaforo"]',
                    popover: {
                        title: 'Semáforo de Cumplimiento (Base 100%)',
                        description:
                            'Evalúa automáticamente el desempeño normalizado al <strong>100%</strong> de cada funcionario según sus actividades <em>Aprobadas y Ponderan</em>:<ul>' +
                            '<li><strong style="color:#10B981;">Verde:</strong> al día o sobre lo esperado.</li>' +
                            '<li><strong style="color:#F59E0B;">Amarillo:</strong> avance intermedio, requiere seguimiento.</li>' +
                            '<li><strong style="color:#EF4444;">Rojo:</strong> bajo la meta esperada, requiere acción prioritaria.</li></ul>',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },

        // Micro-tours del Dashboard Principal (para el menú ? por niveles)
        dash_sidebar: {
            titulo: 'Menú Lateral y Barra Superior',
            steps: [
                PASOS_COMUNES.sidebar_completo,
                PASOS_COMUNES.sidebar_delegacion,
                PASOS_COMUNES.sidebar_menu,
                PASOS_COMUNES.topbar_barra,
                PASOS_COMUNES.topbar_ayuda
            ]
        },
        dash_filtros: {
            titulo: 'Filtros y Búsqueda Rápida del Dashboard',
            steps: [
                {
                    element: '[data-tour="dash-encabezado"]',
                    popover: {
                        title: 'Cabecera y Limpieza de Filtros',
                        description:
                            'Muestra la meta esperada al día de hoy y ofrece el botón <strong>Limpiar filtros</strong> para restaurar el trimestre activo y quitar cualquier filtro de delegación o funcionario.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-filtros"]',
                    popover: {
                        title: 'Filtros Combinables en Vivo',
                        description:
                            'Combine <strong>Trimestre</strong>, <strong>Delegación</strong> y <strong>Funcionario</strong>. Cada selección recarga automáticamente los KPIs, gráficos y semáforo. Además, los filtros elegidos se conservan al entrar a cualquier tarjeta KPI.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-busqueda-tubo"]',
                    popover: {
                        title: 'Buscador Directo al Tubo',
                        description:
                            'Escriba un código (<em>AC-0001</em>), un RUT o un nombre y presione <strong>Ir</strong> para abrir el Tubo de Compromisos ya filtrado por ese dato.',
                        side: 'bottom',
                        align: 'end'
                    }
                }
            ]
        },
        dash_kpis: {
            titulo: 'Tarjetas KPI del Dashboard',
            steps: [
                {
                    element: '[data-tour="dash-kpis"]',
                    popover: {
                        title: 'Panel de 4 Indicadores Clave',
                        description:
                            'Todas las tarjetas KPI son interactivas: al hacer clic en cualquiera de ellas ingresará a su <strong>Dashboard Exclusivo</strong> con gráficos propios, métricas de brecha/espera y listados detallados.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-cumplimiento"]',
                    popover: {
                        title: 'Cumplimiento General (%)',
                        description:
                            'Calculado en base al 100% ponderado usando <strong>solo actividades Aprobadas y que Ponderan</strong> (tope 120% por meta). Haga clic para abrir el análisis de brechas y ranking.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-aprobadas"]',
                    popover: {
                        title: 'Actividades Aprobadas',
                        description:
                            'Conteo de actividades validadas por el Verificador que aportan directamente a metas. Haga clic para consultar todas sus evidencias adjuntas.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-pendientes"]',
                    popover: {
                        title: 'Pendientes de Verificación',
                        description:
                            'Actividades que aún esperan dictamen. Haga clic para ver el tiempo de espera en días y priorizar las más antiguas.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="dash-kpi-vencidos"]',
                    popover: {
                        title: 'Compromisos Vencidos',
                        description:
                            'Compromisos del Tubo cuya fecha límite ya pasó sin cerrarse. Haga clic para identificar responsables y días de atraso.',
                        side: 'bottom',
                        align: 'end'
                    }
                }
            ]
        },
        dash_graficos: {
            titulo: 'Gráficos Interactivos del Dashboard',
            steps: [
                {
                    element: '[data-tour="dash-grafico-tubo"]',
                    popover: {
                        title: 'Gráfico 1: Estado del Tubo',
                        description:
                            'Distribución de compromisos por estado (Pendiente, En Proceso, Realizado, Cerrado y Vencido). Permite detectar cuellos de botella operativos de un vistazo.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-grafico-metas"]',
                    popover: {
                        title: 'Gráfico 2: Metas (Esperado vs. Real)',
                        description:
                            'Contrasta la barra gris (<strong>Esperado hoy %</strong> según calendario del trimestre) frente a la barra granate (<strong>Real %</strong>, hasta tope 120%). Si la barra granate supera a la gris, esa meta va adelantada.',
                        side: 'top',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="dash-grafico-tercero"]',
                    popover: {
                        title: 'Gráfico 3: Carga por Funcionario / Verificación',
                        description:
                            'Para jefaturas muestra la carga apilada de compromisos por funcionario (pendientes, en proceso, cerrados y vencidos). Para cuentas personales de funcionario muestra una dona con el estado de revisión de sus actividades.',
                        side: 'top',
                        align: 'end'
                    }
                }
            ]
        },
        dash_metas_tubo: {
            titulo: 'Detalle de Metas y Tabla del Tubo',
            steps: [
                {
                    element: '[data-tour="dash-metas-detalle"]',
                    popover: {
                        title: 'Progreso por Meta Individual',
                        description:
                            'Cada barra muestra el nombre de la meta, el funcionario, su porcentaje de ponderación, cuántas actividades aprobadas lleva sobre el objetivo y el porcentaje aplicable (máximo 120%).',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="dash-tabla-tubo"]',
                    popover: {
                        title: 'Compromisos y Cartas Activas',
                        description:
                            'Lista los casos activos del Tubo de Compromisos y del Tubo de Cartas con su código, solicitante/remitente, responsable, fecha límite y estado visual.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        dash_semaforo: {
            titulo: 'Semáforo de Avance por Funcionario',
            steps: [
                {
                    element: '[data-tour="dash-semaforo"]',
                    popover: {
                        title: 'Cómo se Calcula el Semáforo',
                        description:
                            'Se calcula normalizando a <strong>base 100%</strong> la suma ponderada de metas activas de cada funcionario, considerando solo actividades <strong>Aprobadas y que Ponderan</strong>. ' +
                            'Muestra cargo, delegación, total de ingresos, ponderación asignada y el punto de color (verde, amarillo o rojo) comparado contra la meta esperada del día.',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // LOS 4 DASHBOARDS DE KPI (EXCLUSIVOS AL HACER CLIC EN CADA TARJETA)
        // ---------------------------------------------------------------------
        dashboard_cumplimiento: {
            titulo: 'Dashboard de Cumplimiento General',
            steps: [
                {
                    element: '[data-tour="kpi-nav-tabs"]',
                    popover: {
                        title: 'Navegación Rápida entre los 4 Dashboards KPI',
                        description:
                            'Use estas pestañas para alternar directamente entre <strong>Cumplimiento</strong>, <strong>Aprobadas</strong>, <strong>Pendientes</strong> y <strong>Vencidos</strong> sin perder los filtros de trimestre, delegación o funcionario que ya aplicó.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-filtros"]',
                    popover: {
                        title: 'Filtros del Análisis de Cumplimiento',
                        description:
                            'Ajuste el trimestre, la delegación o el funcionario específico para recalcular tanto el gráfico comparativo como el ranking y la tabla de ponderaciones.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-tarjetas"]',
                    popover: {
                        title: 'Indicadores de Brecha y Cumplimiento Real',
                        description:
                            '<ul><li><strong>Cumplimiento Real (Base 100%):</strong> promedio normalizado del alcance actual.</li>' +
                            '<li><strong>Meta Esperada a Hoy:</strong> avance teórico esperado según la fecha del trimestre.</li>' +
                            '<li><strong>Brecha vs. Esperado:</strong> diferencia exacta (verde positivo si supera lo esperado; rojo negativo si está por debajo).</li></ul>',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-grafico"]',
                    popover: {
                        title: 'Gráfico: Cumplimiento Real vs. Esperado por Funcionario',
                        description:
                            'Compara directamente a cada funcionario en barras horizontales: gris para lo esperado a hoy y granate para el cumplimiento real alcanzado.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-ranking"]',
                    popover: {
                        title: 'Ranking Semáforo por Funcionario',
                        description:
                            'Ordena a los funcionarios mostrando cantidad de metas asignadas, ponderación total activa, porcentaje de cumplimiento y color de semáforo.',
                        side: 'left',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-tabla"]',
                    popover: {
                        title: 'Desglose Completo de Metas y Aporte Ponderado',
                        description:
                            'Muestra el cálculo exacto detrás del porcentaje: <em>Aprobadas / Objetivo</em>, <strong>Ponderación (%)</strong>, barra de cumplimiento aplicable y el <strong>Aporte Ponderado (%)</strong> que suma al resultado final del funcionario.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        kpi_cump_tarjetas: {
            titulo: 'Tarjetas de Brecha y Cumplimiento',
            steps: [
                {
                    element: '[data-tour="kpi-cump-tarjetas"]',
                    popover: {
                        title: 'Cumplimiento Real, Esperado y Brecha',
                        description:
                            'La <strong>Brecha</strong> resta la Meta Esperada a Hoy al Cumplimiento Real. Un valor positivo en verde indica que el equipo o funcionario va adelantado respecto al calendario del trimestre.',
                        side: 'bottom',
                        align: 'center'
                    }
                }
            ]
        },
        kpi_cump_grafico_tabla: {
            titulo: 'Gráfico, Ranking y Tabla de Aporte Ponderado',
            steps: [
                {
                    element: '[data-tour="kpi-cump-grafico"]',
                    popover: {
                        title: 'Comparativa Visual por Funcionario',
                        description: 'Contrasta el cumplimiento real (granate) frente a la referencia esperada a hoy (gris) en escala de 0% a 100%.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-ranking"]',
                    popover: {
                        title: 'Ranking Semáforo',
                        description: 'Resume en un listado compacto el desempeño ponderado y el estado de semáforo de cada funcionario.',
                        side: 'left',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-cump-tabla"]',
                    popover: {
                        title: 'Tabla Detallada de Aporte Ponderado',
                        description: 'Detalla cada meta individual y cuánto aporta exactamente (Cumplimiento × Ponderación) al total del funcionario.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        dashboard_aprobadas: {
            titulo: 'Dashboard de Actividades Aprobadas',
            steps: [
                {
                    element: '[data-tour="kpi-nav-tabs"]',
                    popover: {
                        title: 'Cambio Rápido entre Dashboards KPI',
                        description: 'Permite pasar a Cumplimiento, Pendientes o Vencidos manteniendo los mismos filtros activos.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-aprob-tarjetas"]',
                    popover: {
                        title: 'Métricas de Aprobación y Respaldo',
                        description:
                            'Diferencia tres cifras clave:<ul>' +
                            '<li><strong>Aprobadas y Ponderan:</strong> las únicas que suman porcentaje a metas.</li>' +
                            '<li><strong>Con Evidencia Adjunta:</strong> cuántas tienen foto o documento verificable.</li>' +
                            '<li><strong>Aprobadas (No Ponderan):</strong> gestiones validadas que no suman a meta cuantitativa.</li></ul>',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="kpi-aprob-grafico"]',
                    popover: {
                        title: 'Gráfico de Aprobadas por Funcionario',
                        description: 'Muestra el volumen de actividades aprobadas y ponderadas que acumula cada funcionario dentro del periodo filtrado.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-aprob-tabla"]',
                    popover: {
                        title: 'Listado Auditable con Evidencias Descargables',
                        description:
                            'Detalle de cada actividad aprobada: código, fecha, autor, meta, solicitante, <strong>enlaces directos para abrir/descargar cada evidencia</strong> y quién realizó la verificación junto con la fecha y hora exacta.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        dashboard_pendientes: {
            titulo: 'Dashboard de Pendientes de Verificación',
            steps: [
                {
                    element: '[data-tour="kpi-pend-tarjetas"]',
                    popover: {
                        title: 'Control de Espera en Revisión',
                        description:
                            'Resume el <strong>Total de Pendientes</strong>, cuántas ya cuentan con <strong>evidencia adjunta</strong> lista para revisar y la <strong>Mayor Espera Actual (en días)</strong> para detectar retrasos en la verificación.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="kpi-pend-grafico"]',
                    popover: {
                        title: 'Pendientes por Funcionario',
                        description: 'Identifica qué funcionarios tienen más actividades esperando revisión para equilibrar y agilizar el trabajo del Verificador.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-pend-tabla"]',
                    popover: {
                        title: 'Cola Priorizada por Antigüedad',
                        description:
                            'Ordena las actividades pendientes mostrando una etiqueta de alerta según los días en espera (gris, amarillo desde 2 días, rojo desde 5 días). ' +
                            'Desde el botón <strong>Revisar</strong> el Verificador salta directo a esa cola en la Bandeja de Verificación.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        dashboard_vencidos: {
            titulo: 'Dashboard de Compromisos Vencidos',
            steps: [
                {
                    element: '[data-tour="kpi-venc-tarjetas"]',
                    popover: {
                        title: 'Alertas de Atraso en el Tubo',
                        description:
                            'Muestra el total de <strong>Compromisos Vencidos</strong>, el <strong>Atraso Máximo (días)</strong> desde la fecha comprometida y cuántos compromisos siguen <strong>Activos en Plazo</strong>.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="kpi-venc-grafico"]',
                    popover: {
                        title: 'Vencidos por Responsable',
                        description: 'Visualiza cuántos compromisos vencidos tiene asignados cada funcionario responsable para facilitar reasignaciones o apoyos.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="kpi-venc-tabla"]',
                    popover: {
                        title: 'Detalle de Casos Vencidos y Acción Directa',
                        description:
                            'Lista el solicitante, territorio, responsable, área de apoyo, fecha de compromiso y <strong>días de atraso</strong>. El botón <strong>Gestionar</strong> lo lleva directo al Tubo de Compromisos filtrado por ese código.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // ASIGNACIÓN DE METAS (asignacion_metas)
        // ---------------------------------------------------------------------
        asignacion_metas: {
            titulo: 'Recorrido Completo: Asignación de Metas',
            steps: [
                {
                    element: '[data-tour="metas-formulario"]',
                    popover: {
                        title: 'Asignar Meta Individual y Regla del 100%',
                        description:
                            'Aquí el Administrador o Delegado asigna una meta del catálogo a un funcionario para un trimestre, definiendo su <strong>Meta Cuantitativa</strong> (objetivo) y su <strong>Ponderación (%)</strong>. ' +
                            '<strong>Validación automática:</strong> el sistema impide que la suma de ponderaciones activas de un funcionario en el mismo trimestre supere el <strong>100%</strong>.',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="metas-resumen"]',
                    popover: {
                        title: 'Control de Ponderaciones, Edición y Activación',
                        description:
                            'Muestra cada funcionario con su barra de <strong>Total Activo (%)</strong> y porcentaje <strong>Disponible</strong>. ' +
                            'En la tabla puede revisar el avance aprobado actual, <strong>editar</strong> una meta asignada o <strong>pausar/reactivar</strong> su estado (las metas inactivas liberan porcentaje de ponderación y no entran al cálculo trimestral).',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // ACTIVIDADES Y EVIDENCIAS (actividades_list)
        // ---------------------------------------------------------------------
        actividades_list: {
            titulo: 'Recorrido Completo: Actividades y Evidencias',
            steps: [
                {
                    element: '[data-tour="act-btn-nueva"]',
                    popover: {
                        title: 'Botón Registrar Nueva Actividad',
                        description:
                            'Haga clic aquí cada vez que desee ingresar una gestión diaria o solicitud ciudadana. En el siguiente paso desplegaremos automáticamente el formulario para explicarle cada bloque clave.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="act-form-campos"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Datos Principales de la Actividad',
                        description:
                            'Defina la <strong>Fecha</strong>, la <strong>Meta Asignada</strong> a la que aportará esta gestión, un <strong>Hito Asociado</strong> (opcional), el <strong>Tipo de Actividad</strong>, su <strong>Origen</strong> y el <strong>Territorio</strong>.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-tipo-solicitante"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Tipo de Solicitante: Vecino vs. Junta de Vecinos',
                        description:
                            'Elija si el requerimiento proviene de un <strong>Vecino Particular</strong>, una <strong>Junta de Vecinos (JJVV)</strong> o un requerimiento interno. El formulario cambia automáticamente el buscador correspondiente.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-buscador-vecino"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Buscador en Vivo por RUT + Registro Rápido',
                        description:
                            'Escriba el RUT o nombre del vecino para seleccionarlo y autocompletar sus datos de contacto. Si el vecino no existe todavía, use el botón granate <strong>+ Nuevo Vecino</strong> para crearlo en un modal sin salir ni perder lo escrito en este formulario.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="act-evidencia-inicial"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Evidencia Inicial del Problema (Avance Automático)',
                        description:
                            'Puede adjuntar de inmediato la fotografía o documento del problema (límite de <strong>15 MB</strong>). ' +
                            '<strong>Dato clave:</strong> si sube la evidencia del problema aquí mismo, la solicitud saltará automáticamente a la <strong>Etapa 2</strong> del Seguimiento de 5 Etapas.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-opcion-tubo"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Integración Directa con el Tubo de Compromisos',
                        description:
                            'Si activa <strong>¿Ingresar también al Tubo?</strong>, el registro aparecerá automáticamente en el Tubo de Compromisos con su responsable de seguimiento, área de apoyo y fecha comprometida.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-filtros"]',
                    closeCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Búsqueda y Filtro por Estado de Verificación',
                        description:
                            'Filtre su historial por código o nombre del solicitante, o seleccione un estado específico (Pendiente, Aprobada y Pondera, Solicita Antecedentes, Rechazada, etc.).',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="act-listado"]',
                    popover: {
                        title: 'Historial, Evidencias y Regla de Bloqueo',
                        description:
                            'Cada fila muestra el avance en las <strong>5 Etapas</strong>, las evidencias descargables, el estado de verificación y las observaciones del Verificador. ' +
                            'Desde la última columna puede entrar al <strong>Seguimiento</strong>, <strong>Editar</strong> o subir nuevas evidencias. Una vez <em>Aprobada y Pondera</em>, la actividad queda bloqueada para proteger la integridad de las metas.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        act_formulario: {
            titulo: 'Formulario de Nueva Actividad y Solicitantes',
            steps: [
                {
                    element: '[data-tour="act-form-campos"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Campos Base de Registro',
                        description: 'Complete fecha, meta a la que aporta, hito (opcional), tipo de actividad, origen y territorio correspondiente.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-tipo-solicitante"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Selector Vecino vs. Junta de Vecinos',
                        description: 'Permite separar claramente solicitudes individuales de vecinos frente a requerimientos colectivos de una Junta de Vecinos (JJVV).',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-buscador-vecino"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Buscador por RUT y Botón Nuevo Vecino',
                        description: 'Busque por RUT en tiempo real o cree un vecino nuevo al instante con el botón <strong>Nuevo Vecino</strong> sin recargar la pantalla.',
                        side: 'bottom',
                        align: 'center'
                    }
                }
            ]
        },
        act_evidencia_tubo: {
            titulo: 'Evidencia Inicial e Ingreso al Tubo',
            steps: [
                {
                    element: '[data-tour="act-evidencia-inicial"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Carga de Evidencia del Problema',
                        description: 'Adjunte foto o PDF (máx. 15 MB). Al adjuntarla en la creación, el caso pasa automáticamente a <strong>Etapa 2 (Evidencia del Problema)</strong>.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="act-opcion-tubo"]',
                    openCollapse: '#collapseNuevaActividad',
                    popover: {
                        title: 'Envío Simultáneo al Tubo de Compromisos',
                        description: 'Active esta casilla cuando la actividad implique un compromiso con fecha límite, responsable y área de apoyo/empresa.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        act_historial: {
            titulo: 'Filtros, Estados y Acciones del Historial',
            steps: [
                {
                    element: '[data-tour="act-filtros"]',
                    popover: {
                        title: 'Filtros de Actividades',
                        description: 'Combine búsqueda por texto (código/solicitante) con el estado de verificación para ubicar rápido casos con solicitud de antecedentes o pendientes.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="act-listado"]',
                    popover: {
                        title: 'Acciones por Fila y Bloqueo tras Aprobación',
                        description: 'Desde aquí accede al detalle de <strong>Seguimiento</strong>, edita datos mientras esté abierta y adjunta nuevas evidencias. Cuando el Verificador aprueba y pondera, el registro se bloquea automáticamente.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // SEGUIMIENTO DE SOLICITUDES - 5 ETAPAS (seguimiento_list & detalle)
        // ---------------------------------------------------------------------
        seguimiento_list: {
            titulo: 'Recorrido Completo: Seguimiento de Solicitudes (5 Etapas)',
            steps: [
                {
                    element: '[data-tour="seg-tarjetas-etapas"]',
                    popover: {
                        title: 'Resumen Clickeable de las 5 Etapas',
                        description:
                            'Muestra cuántas solicitudes se encuentran en cada fase del ciclo operativo:<ul>' +
                            '<li><strong>1. Entrada / Solicitud:</strong> requerimiento ingresado.</li>' +
                            '<li><strong>2. Evidencia Problema:</strong> verificación en terreno con foto/respaldo del antes.</li>' +
                            '<li><strong>3. En Proceso:</strong> derivada a empresa o unidad municipal reparadora.</li>' +
                            '<li><strong>4. Evidencia Terminada:</strong> trabajo verificado en terreno con respaldo del después.</li>' +
                            '<li><strong>5. Finalizado / Cierre:</strong> validada por el Verificador y sumando a la meta.</li></ul>' +
                            'Haga clic en cualquier tarjeta para filtrar directamente por esa etapa.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="seg-filtros"]',
                    popover: {
                        title: 'Buscador y Filtro de Etapas',
                        description: 'Busque por código, vecino o Junta de Vecinos, y filtre por una etapa puntual del flujo.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="seg-tabla"]',
                    popover: {
                        title: 'Indicador Visual de Avance y Botón Gestionar',
                        description:
                            'Los 5 círculos muestran de inmediato las etapas completadas (✓ en verde) y la etapa actual (resaltada en granate). ' +
                            'Haga clic en <strong>Gestionar</strong> en cualquier solicitud para entrar a su línea de tiempo interactiva y avanzar de etapa.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        seguimiento_detalle: {
            titulo: 'Recorrido Completo: Detalle de Seguimiento (5 Etapas)',
            steps: [
                {
                    element: '[data-tour="segdet-cabecera"]',
                    popover: {
                        title: 'Ficha de la Solicitud y Solicitante',
                        description:
                            'Identifica el código único, si corresponde a Vecino Particular o Junta de Vecinos, su dirección, territorio, funcionario responsable y la entidad/empresa asignada.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="segdet-aporte-meta"]',
                    popover: {
                        title: 'Impacto Exacto en la Meta (Tengo % / Falta %)',
                        description:
                            'Calcula en vivo cuánto porcentaje aporta esta única tarea al completarse y muestra la barra de avance actual de la meta (<strong>Tengo X%</strong> vs. <strong>Falta Y%</strong>).',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="segdet-linea-tiempo"]',
                    popover: {
                        title: 'Línea de Tiempo Horizontal (Entrada → Proceso → Salida)',
                        description:
                            'Muestra las 5 etapas con sus fechas reales y observaciones registradas en terreno: 1. Solicitud, 2. Evidencia Problema, 3. Asignación Reparación, 4. Evidencia Terminada y 5. Cierre Final.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="segdet-accion-etapa"]',
                    popover: {
                        title: 'Panel Dinámico del Siguiente Paso',
                        description:
                            'Muestra únicamente el formulario correspondiente a la etapa actual (subir evidencia del problema, derivar a unidad/empresa, subir evidencia terminada o, para el Verificador en Etapa 4, aprobar el cierre definitivo de Etapa 5 que suma a la meta).',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="segdet-evidencias-comparativa"]',
                    popover: {
                        title: 'Comparativa de Evidencias: Antes vs. Después',
                        description:
                            'Separa visualmente los respaldos fotográficos o PDF del <strong>Problema (Etapa 2)</strong> a la izquierda y del trabajo <strong>Terminado (Etapa 4)</strong> a la derecha, facilitando la auditoría rápida del Verificador.',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // TUBO DE COMPROMISOS (tubo_compromisos)
        // ---------------------------------------------------------------------
        tubo_compromisos: {
            titulo: 'Recorrido Completo: Tubo de Compromisos',
            steps: [
                {
                    element: '[data-tour="tubo-selector-vista"]',
                    popover: {
                        title: 'Alternar entre Vista Lista y Tablero Kanban',
                        description:
                            'Con este botón puede cambiar en un clic entre la <strong>Vista Lista</strong> tradicional y el nuevo <strong>Tablero Kanban</strong>, manteniendo siempre sus filtros activos y las mismas reglas de trazabilidad.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="tubo-btn-nuevo"]',
                    popover: {
                        title: 'Ingresar Nuevo Compromiso Directo al Tubo',
                        description:
                            'Despliega el formulario para registrar un compromiso directamente con su solicitante, territorio, responsable de seguimiento, área de apoyo y fecha comprometida.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="tubo-formulario"]',
                    openCollapse: '#collapseNuevoCompromiso',
                    popover: {
                        title: 'Formulario de Compromiso',
                        description:
                            'Asocie la meta correspondiente, identifique al vecino o JJVV, asigne al funcionario responsable y defina la <strong>Fecha Compromiso</strong> que controlará las alertas de vencimiento.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="tubo-buscador"]',
                    closeCollapse: '#collapseNuevoCompromiso',
                    popover: {
                        title: 'Buscador por Código, Vecino y Funcionario Encargado',
                        description:
                            'Funciona simultáneamente en <strong>Vista Lista y Tablero Kanban</strong> sin recargar la página. Permite buscar por código (<em>AC-0001</em>), RUT o solicitante, y filtrar directamente por <strong>Funcionario Encargado</strong> o por <strong>Estado</strong>.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="tubo-tabla"]',
                    tuboVista: 'lista',
                    popover: {
                        title: 'Vista Lista: Consulta Compartida y Reasignación',
                        description:
                            'Todo el equipo de la delegación puede consultar los casos del Tubo, pero la <strong>transición de estado y reasignación de responsable</strong> exige motivo obligatorio (grabado automáticamente en el <em>Historial del Tubo</em>) y respeta los permisos de propiedad y jefatura.',
                        side: 'top',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="tubo-kpis-kanban"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: 'Indicadores Ejecutivos del Tablero Kanban',
                        description:
                            'Resume en vivo las <strong>Gestiones en Tubo</strong>, las <strong>Realizadas / Concluidas</strong> (con su <em>tasa de resolución %</em>), las gestiones <strong>En Proceso Activo</strong> y las <strong>Pendientes / Alerta</strong>. Los 4 contadores se recalculan al instante al buscar o filtrar por funcionario.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="tubo-kanban-tablero"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: 'Tablero Kanban por Columnas de Estado',
                        description:
                            'Organiza visualmente cada compromiso en 4 columnas (<strong>1. Pendientes</strong>, <strong>2. En Proceso</strong>, <strong>3. Realizados</strong> y <strong>4. Vencidos / Alerta</strong>). ' +
                            'Desde cada tarjeta puede abrir el detalle en <strong>Ver</strong>, avanzar de columna con registro de auditoría o <strong>Reasignar</strong> responsable según su perfil.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        tubo_kanban: {
            titulo: 'Tablero Kanban y KPIs Visuales del Tubo',
            steps: [
                {
                    element: '[data-tour="tubo-selector-vista"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: 'Selector de Vista del Tubo',
                        description: 'Use estos botones para cambiar al instante entre el <strong>Tablero Kanban</strong> visual y la <strong>Vista Lista</strong> tradicional.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="tubo-buscador"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: 'Filtros en Vivo del Tablero',
                        description: 'Busque por código de actividad (ej: <em>AC-0001</em>) o seleccione un <strong>Funcionario Encargado</strong> para ver únicamente sus tarjetas y métricas en el tablero.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="tubo-kpis-kanban"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: '4 Tarjetas KPI en Tiempo Real',
                        description: 'Muestran el total filtrado, la tasa de resolución (%), los casos en proceso con apoyo y el foco de pendientes o vencidos.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="tubo-kanban-tablero"]',
                    tuboVista: 'kanban',
                    popover: {
                        title: 'Seguimiento Visual por Columnas y Acciones Rápidas',
                        description: 'Cada tarjeta muestra código, etapa de seguimiento, solicitante, territorio, área de apoyo y encargado, con accesos rápidos a <strong>Ver</strong>, <strong>A Proceso</strong>, <strong>Realizar</strong> o <strong>Reasignar</strong>.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        tubo_buscador_tabla: {
            titulo: 'Búsqueda en Vivo y Transiciones del Tubo',
            steps: [
                {
                    element: '[data-tour="tubo-buscador"]',
                    popover: {
                        title: 'Buscador Automático por Código y Funcionario',
                        description: 'Busque por código, RUT (con o sin puntos/guion) o nombre, y filtre por <strong>Funcionario Encargado</strong> o estado con actualización en tiempo real.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="tubo-tabla"]',
                    tuboVista: 'lista',
                    popover: {
                        title: 'Cambios de Estado y Reasignaciones con Historial',
                        description: 'Al cambiar el estado o reasignar a otro funcionario, ingrese siempre el motivo o avance y pulse <strong>OK</strong>. Cada movimiento queda auditado en Reportes y Bitácora.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // TUBO DE CARTAS (tubo_cartas)
        // ---------------------------------------------------------------------
        tubo_cartas: {
            titulo: 'Recorrido Completo: Tubo de Cartas y Oficios',
            steps: [
                {
                    element: '[data-tour="cartas-btn-nueva"]',
                    popover: {
                        title: 'Registrar Nueva Carta u Oficio',
                        description: 'Despliega el formulario documental para ingresar cartas redactadas en texto o subirlas directamente en formato <strong>PDF</strong>.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="cartas-tipo-doc"]',
                    openCollapse: '#collapseNuevaCarta',
                    popover: {
                        title: 'Selector de Formato: Carta Escrita vs. Documento PDF',
                        description:
                            'Elija cómo ingresará el documento:<ul>' +
                            '<li><strong>Carta Escrita:</strong> exige redactar el cuerpo de la carta sin pedir PDF.</li>' +
                            '<li><strong>Documento PDF:</strong> exige adjuntar únicamente un archivo <strong>.pdf</strong> (máx. 15 MB) sin exigir texto largo.</li></ul>' +
                            'En ambos formatos puede completar el campo breve <strong>Asunto / Motivo</strong> para identificar rápidamente cada carta en la tabla.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="cartas-formulario"]',
                    openCollapse: '#collapseNuevaCarta',
                    popover: {
                        title: 'Datos Documentales y Derivación',
                        description: 'Complete el número de carta/oficio, delegación, remitente, destinatario, responsable de seguimiento, área derivada y fecha comprometida de respuesta.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="cartas-tabla"]',
                    closeCollapse: '#collapseNuevaCarta',
                    popover: {
                        title: 'Lector Profesional de Cartas, Estados y Pronunciamiento',
                        description:
                            'El listado muestra el tipo de documento (<strong>Carta Escrita</strong> o <strong>PDF</strong>), el asunto resumido y el botón <strong>Leer Carta</strong>, que abre un <strong>visor institucional completo</strong> (formato documento o visor PDF integrado con descarga). Desde la columna derecha actualiza el estado y registra el pronunciamiento oficial.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // GESTIONES SOCIALES (gestiones_sociales)
        // ---------------------------------------------------------------------
        gestiones_sociales: {
            titulo: 'Recorrido Completo: Gestiones Sociales (DIDECO)',
            steps: [
                {
                    element: '[data-tour="social-btn-nuevo"]',
                    popover: {
                        title: 'Ingresar Nuevo Caso Social',
                        description: 'Despliega el formulario rápido para vincular un vecino previamente registrado con su requerimiento social (ayuda habitacional, insumos, apoyo asistencial, etc.).',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="social-formulario"]',
                    openCollapse: '#collapseNuevaSocial',
                    popover: {
                        title: 'Registro del Vecino y Requerimiento',
                        description: 'Seleccione al vecino desde el directorio y describa el requerimiento. El sistema asigna automáticamente el territorio y comienza el conteo de días de atención.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="social-tabla"]',
                    closeCollapse: '#collapseNuevaSocial',
                    popover: {
                        title: 'Flujo de 3 Etapas y Semáforo de Demora',
                        description:
                            'Controla el ciclo completo DIDECO: <strong>1. Visita Domiciliaria → 2. Informe Social → 3. Entrega de Beneficio</strong> (o caso rechazado). ' +
                            'La columna <strong>Demora</strong> calcula automáticamente los días transcurridos y alerta en <strong>rojo</strong> cuando supera los 15 días sin entrega. Use el botón <strong>Fechas</strong> para avanzar cada hito.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // HITOS PROGRAMADOS (hitos_list)
        // ---------------------------------------------------------------------
        hitos_list: {
            titulo: 'Recorrido Completo: Hitos Programados',
            steps: [
                {
                    element: '[data-tour="hitos-btn-nuevo"]',
                    popover: {
                        title: 'Programar Nuevo Hito',
                        description: 'Crea un hito territorial (anual, trimestral, mensual o único) con fechas de inicio/término, territorio y uno o más funcionarios responsables. Luego podrá asociar actividades a este hito.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="hitos-buscador"]',
                    popover: {
                        title: 'Buscador Instantáneo de Hitos',
                        description: 'Filtre en tiempo real por código (<em>HT-0001</em>), nombre del hito, territorio o funcionario responsable.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="hitos-tabla"]',
                    popover: {
                        title: 'Vigencia, Responsables y Estados de Hitos',
                        description: 'Muestra periodicidad, fechas de inicio y término, funcionarios asignados y el estado actual (Planificado, Próximo, En Ejecución, Finalizado, Vencido o Cancelado), con acceso directo a editar.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // VERIFICACIÓN Y EVIDENCIAS (bandeja_verificacion)
        // ---------------------------------------------------------------------
        bandeja_verificacion: {
            titulo: 'Recorrido Completo: Bandeja del Verificador',
            steps: [
                {
                    element: '[data-tour="verif-tarjetas"]',
                    popover: {
                        title: 'Contadores de Auditoría en Vivo',
                        description:
                            'Muestra el panorama inmediato del proceso de revisión: <strong>Pendientes de Revisión</strong>, <strong>Aprobadas y Ponderan</strong>, <strong>Aprobadas (No Ponderan)</strong> y <strong>Con Solicitud de Antecedentes</strong>.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="verif-filtros"]',
                    popover: {
                        title: 'Filtros por Funcionario y Estado',
                        description: 'Focalice la auditoría seleccionando un funcionario puntual o filtrando por cualquiera de los estados de verificación.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="verif-tabla"]',
                    popover: {
                        title: 'Auditoría de Evidencias y Dictamen (5 Decisiones)',
                        description:
                            'Puede revisar y aprobar/observar/rechazar cada evidencia individual por etapa sin cerrar la actividad. Al aprobar la evidencia de Etapa 4 (o si la actividad vence), se habilita el dictamen final:<ul>' +
                            '<li><strong>Aprobar, Pondera y Cerrar Etapa 5:</strong> suma a la meta y bloquea edición.</li>' +
                            '<li><strong>Aprobar y No Pondera:</strong> valida la gestión sin peso en meta.</li>' +
                            '<li><strong>Solicitar Antecedentes:</strong> devuelve el caso con observación al funcionario.</li>' +
                            '<li><strong>Rechazar / Anular:</strong> descarta el registro dejando trazabilidad en bitácora.</li></ul>',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // REPORTES Y BITÁCORA (reportes_bitacora)
        // ---------------------------------------------------------------------
        reportes_bitacora: {
            titulo: 'Recorrido Completo: Reportes y Bitácora de Auditoría',
            steps: [
                {
                    element: '[data-tour="rep-exportar"]',
                    popover: {
                        title: 'Exportación Oficial a Excel (CSV)',
                        description: 'Descargue al instante el <strong>Reporte de Actividades</strong> o la <strong>Bitácora de Auditoría</strong> en formato CSV listo para abrir en Excel, filtrado según el alcance de su rol y con fecha de generación.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="rep-resumen"]',
                    popover: {
                        title: 'Resumen Ejecutivo Consolidado',
                        description: 'Seis indicadores totales del sistema: Actividades registradas, Aprobadas y Ponderadas, Compromisos en el Tubo, Cartas, Hitos Programados y total de Eventos de Auditoría.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="rep-bitacora"]',
                    popover: {
                        title: 'Bitácora de Seguridad y Auditoría',
                        description: 'Registra inmutablemente cada movimiento del sistema (incluyendo modificaciones detalladas y acciones del Superusuario) con fecha/hora, actor, IP, módulo y cambios realizados. Incluye buscador instantáneo, filtro por módulo y filtro por días del calendario.',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="rep-historial-tubo"]',
                    popover: {
                        title: 'Historial de Movimientos en el Tubo',
                        description: 'Muestra la trazabilidad paso a paso de cada transición de estado y reasignación en el Tubo de Compromisos y de Cartas, indicando estado anterior → estado nuevo, autor y motivo.',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // MANTENEDORES (VECINOS, JUNTAS, FUNCIONARIOS, FORMULARIOS)
        // ---------------------------------------------------------------------
        vecinos_list: {
            titulo: 'Recorrido Completo: Directorio de Vecinos',
            steps: [
                {
                    element: '[data-tour="vecinos-btn-nuevo"]',
                    popover: {
                        title: 'Registrar Nuevo Vecino',
                        description: 'Agrega un vecino al catastro municipal con su RUT único, nombre completo, teléfono, correo opcional, dirección y territorio. Quedará disponible de inmediato en Actividades y Gestiones Sociales.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="vecinos-tabla"]',
                    popover: {
                        title: 'Catastro Completo de Vecinos',
                        description: 'Visualice todos los vecinos con su RUT, nombre, dirección, contacto, delegación y territorio. Por seguridad, la modificación de registros existentes está reservada exclusivamente al Superusuario técnico.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        juntas_list: {
            titulo: 'Recorrido Completo: Juntas de Vecinos (JJVV)',
            steps: [
                {
                    element: '[data-tour="juntas-kpis"]',
                    popover: {
                        title: 'Resumen de Organizaciones Comunitarias',
                        description: 'Muestra el total de Juntas de Vecinos catastradas y cuántas se encuentran actualmente activas.',
                        side: 'bottom',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="juntas-btn-nueva"]',
                    popover: {
                        title: 'Crear Nueva Junta de Vecinos',
                        description: 'Registra una nueva JJVV con código automático (<em>JJVV-001</em>), dirección, delegación, territorio y fecha de constitución.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="juntas-filtros"]',
                    popover: {
                        title: 'Filtros Combinables de JJVV',
                        description: 'Busque por código, nombre, dirección o territorio, y combine con filtros de <strong>Delegación</strong> y estado (<strong>Activas / Inactivas</strong>).',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="juntas-tabla"]',
                    popover: {
                        title: 'Catastro de Juntas de Vecinos',
                        description: 'Lista todas las organizaciones comunitarias disponibles para asociar como solicitantes en Actividades y Seguimiento.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        funcionarios_list: {
            titulo: 'Recorrido Completo: Gestión de Funcionarios',
            steps: [
                {
                    element: '[data-tour="func-buscador"]',
                    popover: {
                        title: 'Buscador de Funcionarios',
                        description: 'Encuentre rápidamente cuentas por nombre completo, RUT o correo institucional.',
                        side: 'bottom',
                        align: 'end'
                    }
                },
                {
                    element: '[data-tour="func-btn-nuevo"]',
                    popover: {
                        title: 'Crear Funcionario con Clave Temporal',
                        description:
                            'Al crear un nuevo funcionario, el sistema genera automáticamente una <strong>credencial temporal de un solo uso</strong> enviada a su correo y exige el cambio obligatorio de contraseña en su primer acceso.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="func-tabla"]',
                    popover: {
                        title: 'Control de Roles, Delegaciones y Estados',
                        description:
                            'Muestra usuario, RUT, cargo, delegación, <strong>Roles SGR</strong>, estado de cuenta y constancia de aceptación de Términos y Condiciones. Por seguridad, las modificaciones posteriores son exclusivas del Superusuario técnico.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },

        crud_form_generico: {
            titulo: 'Guía de Formulario de Registro / Edición',
            steps: [
                {
                    element: '[data-tour="crud-formulario"]',
                    popover: {
                        title: 'Formulario con Validación Institucional',
                        description:
                            'Complete los campos requeridos y haga clic en <strong>Guardar Registro</strong>. El sistema valida automáticamente formatos, unicidad de RUT/correos y relaciones con delegaciones o territorios antes de guardar en la base de datos.',
                        side: 'top',
                        align: 'center'
                    }
                }
            ]
        },

        // ---------------------------------------------------------------------
        // CENTRO DE ADMINISTRACIÓN INTEGRAL (SUPERUSER)
        // ---------------------------------------------------------------------
        admin_sgr_home: {
            titulo: 'Recorrido Completo: Dashboard General del Sistema',
            steps: [
                {
                    element: '[data-tour="admin-cabecera"]',
                    popover: {
                        title: 'Dashboard Técnico de Solo Lectura',
                        description: 'Acceso reservado para Superusuario. Resume en vivo el total de usuarios, catastro comunitario, volumen operativo, seguridad y registros almacenados en base de datos.',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="admin-modelos"]',
                    popover: {
                        title: 'Métricas del Sistema e Inventario de Base de Datos',
                        description:
                            'Muestra el estado de cuentas, seguridad (ARCOPB/ANCI), avance operativo, distribución por las 7 delegaciones y conteo por tabla. Para crear, editar o administrar cualquiera de los <strong>22 módulos</strong>, utilice el <strong>menú lateral izquierdo</strong>.',
                        side: 'right',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="admin-recientes"]',
                    popover: {
                        title: 'Monitor de Acciones Recientes',
                        description: 'Feed en vivo con los últimos eventos registrados en la bitácora del sistema (incluyendo acciones del Superusuario e IP de origen).',
                        side: 'left',
                        align: 'start'
                    }
                }
            ]
        },
        admin_sgr_list: {
            titulo: 'Listado de Tabla Maestra (Administración)',
            steps: [
                {
                    element: '[data-tour="adminlist-btn-nuevo"]',
                    popover: {
                        title: 'Crear Nuevo Registro',
                        description: 'Agrega una nueva entrada directamente en esta tabla maestra del SGR.',
                        side: 'left',
                        align: 'center'
                    }
                },
                {
                    element: '[data-tour="adminlist-buscador"]',
                    popover: {
                        title: 'Buscador del Módulo',
                        description: 'Filtra rápidamente entre los registros almacenados (mostrando hasta los 200 más recientes).',
                        side: 'bottom',
                        align: 'start'
                    }
                },
                {
                    element: '[data-tour="adminlist-tabla"]',
                    popover: {
                        title: 'Tabla con Edición y Eliminación Controlada',
                        description: 'Permite editar o eliminar registros respetando las restricciones de integridad referencial de la base de datos.',
                        side: 'top',
                        align: 'start'
                    }
                }
            ]
        },
        admin_sgr_form: {
            titulo: 'Formulario de Administración de Tabla Maestra',
            steps: [
                {
                    element: '[data-tour="adminform-card"]',
                    popover: {
                        title: 'Creación / Edición Directa en Base de Datos',
                        description: 'Los campos marcados con asterisco rojo (*) son obligatorios. Los interruptores activan o desactivan estados booleanos (como cerrar/reabrir un Trimestre o activar una Meta).',
                        side: 'top',
                        align: 'center'
                    }
                }
            ]
        }
    };

    // =========================================================================
    // 3. CATÁLOGO EN 2 NIVELES PARA EL CENTRO DE AYUDA (?)
    //    Nivel 1: Módulos del SGR -> Nivel 2: Subtemas precisos de cada módulo
    // =========================================================================
    const CATALOGO_MODULOS = [
        {
            id: 'dashboard_inicio',
            urlNames: ['dashboard_inicio'],
            rutaKey: 'dashboard_inicio',
            permiso: null,
            icono: 'bi-grid-1x2-fill',
            titulo: 'Dashboard Principal',
            descripcion: 'Menú lateral, filtros en vivo, 4 tarjetas KPI, 3 gráficos y semáforo.',
            tourCompleto: 'dashboard_inicio',
            subtemas: [
                { tourId: 'dash_sidebar', icono: 'bi-layout-sidebar-inset', titulo: 'Menú lateral y barra superior', desc: 'Navegación por roles, delegación activa y botón de ayuda (?).' },
                { tourId: 'dash_filtros', icono: 'bi-funnel-fill', titulo: 'Filtros y búsqueda rápida', desc: 'Trimestre, Delegación, Funcionario y buscador directo al Tubo.' },
                { tourId: 'dash_kpis', icono: 'bi-speedometer2', titulo: 'Las 4 tarjetas KPI clickeables', desc: 'Cumplimiento, Aprobadas, Pendientes y Vencidos.' },
                { tourId: 'dash_graficos', icono: 'bi-bar-chart-fill', titulo: 'Los 3 gráficos interactivos', desc: 'Estado del Tubo, Esperado vs. Real y Carga/Verificación.' },
                { tourId: 'dash_metas_tubo', icono: 'bi-list-task', titulo: 'Detalle de metas y tabla del Tubo', desc: 'Barras de avance con tope 120% y compromisos activos.' },
                { tourId: 'dash_semaforo', icono: 'bi-traffic-light', titulo: 'Semáforo de cumplimiento (Base 100%)', desc: 'Reglas de cálculo verde, amarillo y rojo por funcionario.' }
            ]
        },
        {
            id: 'dashboard_cumplimiento',
            urlNames: ['dashboard_cumplimiento'],
            rutaKey: 'dashboard_cumplimiento',
            permiso: null,
            icono: 'bi-pie-chart-fill',
            titulo: 'KPI: Dashboard de Cumplimiento',
            descripcion: 'Brecha vs. meta esperada hoy, ranking semáforo y aporte ponderado.',
            tourCompleto: 'dashboard_cumplimiento',
            subtemas: [
                { tourId: 'kpi_cump_tarjetas', icono: 'bi-percent', titulo: 'Tarjetas de Cumplimiento y Brecha', desc: 'Cómo interpretar Cumplimiento Real, Esperado y Brecha.' },
                { tourId: 'kpi_cump_grafico_tabla', icono: 'bi-table', titulo: 'Gráfico, ranking y aporte ponderado', desc: 'Comparativa visual y desglose exacto por meta.' }
            ]
        },
        {
            id: 'dashboard_aprobadas',
            urlNames: ['dashboard_aprobadas'],
            rutaKey: 'dashboard_aprobadas',
            permiso: null,
            icono: 'bi-file-earmark-check-fill',
            titulo: 'KPI: Actividades Aprobadas',
            descripcion: 'Aprobadas que ponderan vs. no ponderan y descarga de evidencias.',
            tourCompleto: 'dashboard_aprobadas',
            subtemas: [
                { tourId: 'dashboard_aprobadas', icono: 'bi-check2-all', titulo: 'Indicadores, gráfico y listado auditable', desc: 'Cómo revisar las actividades aprobadas y sus archivos adjuntos.' }
            ]
        },
        {
            id: 'dashboard_pendientes',
            urlNames: ['dashboard_pendientes'],
            rutaKey: 'dashboard_pendientes',
            permiso: null,
            icono: 'bi-hourglass-split',
            titulo: 'KPI: Pendientes de Verificación',
            descripcion: 'Cola de revisión ordenada por días de espera y acceso a dictamen.',
            tourCompleto: 'dashboard_pendientes',
            subtemas: [
                { tourId: 'dashboard_pendientes', icono: 'bi-clock-history', titulo: 'Tiempos de espera y cola prioritaria', desc: 'Cómo detectar demoras de revisión y saltar a verificar.' }
            ]
        },
        {
            id: 'dashboard_vencidos',
            urlNames: ['dashboard_vencidos'],
            rutaKey: 'dashboard_vencidos',
            permiso: null,
            icono: 'bi-exclamation-triangle-fill',
            titulo: 'KPI: Compromisos Vencidos',
            descripcion: 'Atraso máximo en días, responsables y gestión directa en el Tubo.',
            tourCompleto: 'dashboard_vencidos',
            subtemas: [
                { tourId: 'dashboard_vencidos', icono: 'bi-exclamation-octagon-fill', titulo: 'Alertas de atraso y gestión rápida', desc: 'Identificación de casos vencidos y salto al Tubo.' }
            ]
        },
        {
            id: 'asignacion_metas',
            urlNames: ['asignacion_metas', 'asignacion_meta_editar'],
            rutaKey: 'asignacion_metas',
            permiso: 'puede_asignar_metas',
            icono: 'bi-bullseye',
            titulo: 'Asignación de Metas',
            descripcion: 'Cantidad objetivo, regla del 100% de ponderación y activar/pausar.',
            tourCompleto: 'asignacion_metas',
            subtemas: [
                { tourId: 'asignacion_metas', icono: 'bi-sliders', titulo: 'Formulario, tope 100% y gestión de metas', desc: 'Cómo asignar, editar o pausar metas por funcionario y trimestre.' }
            ]
        },
        {
            id: 'actividades_list',
            urlNames: ['actividades_list', 'actividad_editar'],
            rutaKey: 'actividades_list',
            permiso: 'puede_operar_flujos',
            icono: 'bi-list-check',
            titulo: 'Actividades y Evidencias',
            descripcion: 'Registro de gestiones, buscador de vecinos por RUT, evidencias y estados.',
            tourCompleto: 'actividades_list',
            subtemas: [
                { tourId: 'act_formulario', icono: 'bi-ui-checks', titulo: 'Formulario, Vecino (RUT) vs. JJVV', desc: 'Campos base, buscador en vivo por RUT y modal Nuevo Vecino.' },
                { tourId: 'act_evidencia_tubo', icono: 'bi-paperclip', titulo: 'Evidencia inicial e ingreso al Tubo', desc: 'Avance automático a Etapa 2 y envío al Tubo de Compromisos.' },
                { tourId: 'act_historial', icono: 'bi-clock-history', titulo: 'Historial, filtros y bloqueo tras aprobación', desc: 'Cómo filtrar, subir nuevas evidencias y leer observaciones.' }
            ]
        },
        {
            id: 'seguimiento_list',
            urlNames: ['seguimiento_list', 'seguimiento_detalle'],
            rutaKey: 'seguimiento_list',
            permiso: 'puede_operar_o_verificar',
            icono: 'bi-diagram-3-fill',
            titulo: 'Seguimiento de Solicitudes (5 Etapas)',
            descripcion: 'Ciclo Entrada → Terreno → Proceso → Término → Cierre en Meta.',
            tourCompleto: 'seguimiento_list',
            subtemas: [
                { tourId: 'seguimiento_list', icono: 'bi-signpost-split-fill', titulo: 'Tablero general de las 5 etapas', desc: 'Tarjetas resumen por etapa, buscador e indicadores de avance.' }
            ]
        },
        {
            id: 'tubo_compromisos',
            urlNames: ['tubo_compromisos'],
            rutaKey: 'tubo_compromisos',
            permiso: 'puede_operar_o_verificar',
            icono: 'bi-kanban-fill',
            titulo: 'Tubo de Compromisos',
            descripcion: 'Vista Lista, Tablero Kanban visual, filtro por encargado y reasignaciones.',
            tourCompleto: 'tubo_compromisos',
            subtemas: [
                { tourId: 'tubo_kanban', icono: 'bi-kanban-fill', titulo: 'Tablero Kanban y KPIs visuales', desc: 'Alternar vista, 4 tarjetas KPI, columnas de estado y acciones rápidas.' },
                { tourId: 'tubo_compromisos', icono: 'bi-plus-circle-fill', titulo: 'Ingreso de compromiso y flujo completo', desc: 'Cómo registrar un nuevo compromiso con responsable y plazo.' },
                { tourId: 'tubo_buscador_tabla', icono: 'bi-search', titulo: 'Buscador por código/encargado y vista lista', desc: 'Filtros en vivo por código, funcionario encargado y cambios con motivo.' }
            ]
        },
        {
            id: 'tubo_cartas',
            urlNames: ['tubo_cartas'],
            rutaKey: 'tubo_cartas',
            permiso: 'puede_operar_flujos',
            icono: 'bi-envelope-paper-fill',
            titulo: 'Tubo de Cartas y Oficios',
            descripcion: 'Control documental, derivaciones, estados propios y pronunciamientos.',
            tourCompleto: 'tubo_cartas',
            subtemas: [
                { tourId: 'tubo_cartas', icono: 'bi-envelope-check-fill', titulo: 'Registro y transición de cartas', desc: 'Cómo ingresar oficios y actualizar estados con pronunciamiento.' }
            ]
        },
        {
            id: 'gestiones_sociales',
            urlNames: ['gestiones_sociales'],
            rutaKey: 'gestiones_sociales',
            permiso: 'puede_operar_flujos',
            icono: 'bi-people-fill',
            titulo: 'Gestiones Sociales (DIDECO)',
            descripcion: 'Flujo de 3 etapas (Visita, Informe, Beneficio) y control de demora.',
            tourCompleto: 'gestiones_sociales',
            subtemas: [
                { tourId: 'gestiones_sociales', icono: 'bi-heart-pulse-fill', titulo: 'Casos DIDECO, 3 etapas y días de demora', desc: 'Ingreso de caso social y registro de fechas de avance.' }
            ]
        },
        {
            id: 'hitos_list',
            urlNames: ['hitos_list', 'hitos_crear', 'hitos_editar'],
            rutaKey: 'hitos_list',
            permiso: 'puede_operar_flujos',
            icono: 'bi-flag-fill',
            titulo: 'Hitos Programados',
            descripcion: 'Planificación por fechas clave, periodicidad y responsables.',
            tourCompleto: 'hitos_list',
            subtemas: [
                { tourId: 'hitos_list', icono: 'bi-calendar-check-fill', titulo: 'Programación, buscador y estados', desc: 'Cómo crear, buscar y hacer seguimiento a hitos territoriales.' }
            ]
        },
        {
            id: 'bandeja_verificacion',
            urlNames: ['bandeja_verificacion'],
            rutaKey: 'bandeja_verificacion',
            permiso: 'puede_verificar',
            icono: 'bi-patch-check-fill',
            titulo: 'Verificación y Evidencias',
            descripcion: 'Auditoría de respaldos antes/después y dictamen de 5 estados.',
            tourCompleto: 'bandeja_verificacion',
            subtemas: [
                { tourId: 'bandeja_verificacion', icono: 'bi-shield-check', titulo: 'Contadores, filtros y dictamen oficial', desc: 'Cómo aprobar y ponderar, pedir antecedentes o rechazar.' }
            ]
        },
        {
            id: 'reportes_bitacora',
            urlNames: ['reportes_bitacora'],
            rutaKey: 'reportes_bitacora',
            permiso: 'puede_ver_reportes',
            icono: 'bi-bar-chart-line-fill',
            titulo: 'Reportes y Bitácora',
            descripcion: 'Exportación a Excel (CSV), bitácora de auditoría e historial del Tubo.',
            tourCompleto: 'reportes_bitacora',
            subtemas: [
                { tourId: 'reportes_bitacora', icono: 'bi-file-earmark-spreadsheet-fill', titulo: 'Exportación CSV y trazabilidad', desc: 'Cómo descargar reportes y auditar movimientos históricos.' }
            ]
        },
        {
            id: 'vecinos_list',
            urlNames: ['vecinos_list', 'vecinos_crear', 'vecinos_editar'],
            rutaKey: 'vecinos_list',
            permiso: 'puede_operar_flujos',
            icono: 'bi-person-vcard-fill',
            titulo: 'Directorio de Vecinos',
            descripcion: 'Mantenedor CRUD de vecinos con RUT único y territorio.',
            tourCompleto: 'vecinos_list',
            subtemas: [
                { tourId: 'vecinos_list', icono: 'bi-person-plus-fill', titulo: 'Registro y mantención de vecinos', desc: 'Cómo crear y editar registros del catastro de vecinos.' }
            ]
        },
        {
            id: 'juntas_list',
            urlNames: ['juntas_list', 'juntas_crear', 'juntas_editar'],
            rutaKey: 'juntas_list',
            permiso: 'puede_operar_flujos',
            icono: 'bi-houses-fill',
            titulo: 'Juntas de Vecinos (JJVV)',
            descripcion: 'Catastro de organizaciones comunitarias por delegación y territorio.',
            tourCompleto: 'juntas_list',
            subtemas: [
                { tourId: 'juntas_list', icono: 'bi-building-check', titulo: 'Catastro y filtros de JJVV', desc: 'Cómo crear, filtrar y mantener Juntas de Vecinos.' }
            ]
        },
        {
            id: 'funcionarios_list',
            urlNames: ['funcionarios_list', 'funcionarios_crear', 'funcionarios_editar'],
            rutaKey: 'funcionarios_list',
            permiso: 'puede_gestionar_usuarios',
            icono: 'bi-person-badge-fill',
            titulo: 'Gestión de Funcionarios',
            descripcion: 'Cuentas institucionales, credenciales temporales, cargos y roles.',
            tourCompleto: 'funcionarios_list',
            subtemas: [
                { tourId: 'funcionarios_list', icono: 'bi-person-lock', titulo: 'Altas, roles y estados de cuenta', desc: 'Cómo crear funcionarios y administrar sus roles SGR.' }
            ]
        },
        {
            id: 'admin_sgr_home',
            urlNames: ['admin_sgr_home', 'admin_sgr_list', 'admin_sgr_crear', 'admin_sgr_editar'],
            rutaKey: 'admin_sgr_home',
            permiso: 'is_superuser',
            icono: 'bi-gear-fill',
            titulo: 'Centro de Administración',
            descripcion: 'Control total de tablas maestras, trimestres y registros en MariaDB.',
            tourCompleto: 'admin_sgr_home',
            subtemas: [
                { tourId: 'admin_sgr_home', icono: 'bi-database-gear', titulo: 'Tablas maestras y monitor reciente', desc: 'Gestión integral de catálogos, cierre de trimestres y registros.' }
            ]
        }
    ];

    // Mapeo de cada url_name de Django al tour automático correspondiente en la primera visita
    const MAPA_URL_A_TOUR = {
        'dashboard_inicio': 'dashboard_inicio',
        'dashboard_cumplimiento': 'dashboard_cumplimiento',
        'dashboard_aprobadas': 'dashboard_aprobadas',
        'dashboard_pendientes': 'dashboard_pendientes',
        'dashboard_vencidos': 'dashboard_vencidos',
        'asignacion_metas': 'asignacion_metas',
        'asignacion_meta_editar': 'crud_form_generico',
        'actividades_list': 'actividades_list',
        'actividad_editar': 'crud_form_generico',
        'seguimiento_list': 'seguimiento_list',
        'seguimiento_detalle': 'seguimiento_detalle',
        'tubo_compromisos': 'tubo_compromisos',
        'tubo_cartas': 'tubo_cartas',
        'gestiones_sociales': 'gestiones_sociales',
        'hitos_list': 'hitos_list',
        'hitos_crear': 'crud_form_generico',
        'hitos_editar': 'crud_form_generico',
        'bandeja_verificacion': 'bandeja_verificacion',
        'reportes_bitacora': 'reportes_bitacora',
        'vecinos_list': 'vecinos_list',
        'vecinos_crear': 'crud_form_generico',
        'vecinos_editar': 'crud_form_generico',
        'juntas_list': 'juntas_list',
        'juntas_crear': 'crud_form_generico',
        'juntas_editar': 'crud_form_generico',
        'funcionarios_list': 'funcionarios_list',
        'funcionarios_crear': 'crud_form_generico',
        'funcionarios_editar': 'crud_form_generico',
        'admin_sgr_home': 'admin_sgr_home',
        'admin_sgr_list': 'admin_sgr_list',
        'admin_sgr_crear': 'admin_sgr_form',
        'admin_sgr_editar': 'admin_sgr_form'
    };

    window.SGR_TOUR_DATA = {
        TOURS: TOURS,
        CATALOGO_MODULOS: CATALOGO_MODULOS,
        MAPA_URL_A_TOUR: MAPA_URL_A_TOUR
    };
})(window);



