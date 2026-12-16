/* ==========================================================================
   SGR - MOTOR DE TOUR VIRTUAL PROGRESIVO Y CENTRO DE AYUDA POR NIVELES
   Ilustre Municipalidad de La Serena
   ========================================================================== */
(function (window, document) {
    'use strict';

    const configEl = document.getElementById('sgr-tour-config');
    if (!configEl || !window.SGR_TOUR_DATA) {
        return;
    }

    let CONFIG = null;
    try {
        CONFIG = JSON.parse(configEl.textContent);
    } catch (e) {
        console.error('SGR Tour: error al leer configuración JSON.', e);
        return;
    }

    const DATA = window.SGR_TOUR_DATA;
    const vistosState = Object.assign({}, CONFIG.vistos || {});
    let activeDriver = null;
    let drawerModuloActual = null; // null = Nivel 1; objeto módulo = Nivel 2

    // =========================================================================
    // UTILIDADES GENERALES
    // =========================================================================
    function getCsrfToken() {
        const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (match) return decodeURIComponent(match[1]);
        const hidden = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return hidden ? hidden.value : '';
    }

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text == null ? '' : String(text);
        return div.innerHTML;
    }

    function mostrarToast(mensaje) {
        const toastEl = document.getElementById('toastAyudaSGR');
        const textoEl = document.getElementById('toastAyudaSGRTexto');
        if (!toastEl || !textoEl || !window.bootstrap) return;
        textoEl.innerHTML = mensaje;
        const t = window.bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 4200 });
        t.show();
    }

    function pulsarBotonAyuda() {
        const btn = document.getElementById('btnCentroAyudaSGR');
        if (!btn) return;
        btn.classList.remove('sgr-help-pulse');
        void btn.offsetWidth;
        btn.classList.add('sgr-help-pulse');
    }

    async function marcarTutorialVisto(claves) {
        const lista = Array.isArray(claves) ? claves : [claves];
        const nuevas = lista.filter(c => c && !vistosState[c]);
        if (!nuevas.length) return;

        nuevas.forEach(c => { vistosState[c] = true; });
        if (drawerModuloActual === null) {
            renderHelpDrawer();
        }

        try {
            await fetch(CONFIG.endpoints.marcar, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken()
                },
                body: JSON.stringify({ claves: nuevas })
            });
        } catch (err) {
            console.warn('SGR Tour: no se pudo sincronizar estado de tutorial.', err);
        }
    }

    async function reiniciarTodosLosTutoriales() {
        try {
            const resp = await fetch(CONFIG.endpoints.reiniciar, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken()
                },
                body: JSON.stringify({})
            });
            if (resp.ok) {
                Object.keys(vistosState).forEach(k => delete vistosState[k]);
                cerrarCentroAyuda();
                const esSuper = Boolean(CONFIG.permisos && CONFIG.permisos.is_superuser);
                const homeUrlName = esSuper ? 'admin_sgr_home' : 'dashboard_inicio';
                const homeRuta = esSuper ? CONFIG.rutas.admin_sgr_home : CONFIG.rutas.dashboard_inicio;
                if (CONFIG.url_name === homeUrlName) {
                    mostrarModalBienvenida();
                } else {
                    window.location.href = homeRuta + '?bienvenida=1';
                }
            }
        } catch (err) {
            mostrarToast('No se pudieron reiniciar los tutoriales. Intente nuevamente.');
        }
    }

    function tienePermisoModulo(modulo) {
        const p = CONFIG.permisos || {};
        // El Superusuario solo accede al Centro de Administración Integral
        if (p.is_superuser) {
            return modulo.permiso === 'is_superuser';
        }
        if (!modulo.permiso) return true;
        if (modulo.permiso === 'puede_operar_o_verificar') {
            return Boolean(p.puede_operar_flujos || p.puede_verificar);
        }
        return Boolean(p[modulo.permiso]);
    }

    function obtenerModulosPermitidos() {
        return DATA.CATALOGO_MODULOS.filter(tienePermisoModulo);
    }

    function obtenerModuloActual() {
        const actual = CONFIG.url_name || '';
        return obtenerModulosPermitidos().find(m => m.urlNames.includes(actual)) || null;
    }

    // =========================================================================
    // MANEJO DE COLLAPSES DE BOOTSTRAP DURANTE EL TOUR
    // =========================================================================
    function prepararCollapseParaPaso(paso) {
        if (!paso) return;
        if (paso.tuboVista && typeof window.cambiarVistaTubo === 'function') {
            window.cambiarVistaTubo(paso.tuboVista, { skipUrl: true });
        }
        if (paso.openCollapse) {
            const col = document.querySelector(paso.openCollapse);
            if (col && !col.classList.contains('show')) {
                col.classList.add('show');
                col.style.height = '';
            }
        }
        if (paso.closeCollapse) {
            const col = document.querySelector(paso.closeCollapse);
            if (col && col.classList.contains('show')) {
                col.classList.remove('show');
            }
        }
    }

    function elementoEsSeleccionable(paso) {
        if (!paso.element) return true;
        const el = document.querySelector(paso.element);
        if (!el) return false;
        // Si el paso cambia automáticamente de vista en el Tubo (Lista <-> Kanban), es válido
        if (paso.tuboVista && typeof window.cambiarVistaTubo === 'function') {
            return true;
        }
        // Si vive dentro de un collapse que este paso abrirá, es válido
        if (paso.openCollapse) {
            const col = document.querySelector(paso.openCollapse);
            if (col && col.contains(el)) return true;
        }
        const style = window.getComputedStyle(el);
        return style.display !== 'none' && style.visibility !== 'hidden';
    }

    // =========================================================================
    // CONTROL EXCLUSIVO DE SCROLL SOBRE .muni-main Y ESCUDO DE BARRA SUPERIOR
    // =========================================================================
    const nativeScrollIntoView = Element.prototype.scrollIntoView;
    const nativeFocus = HTMLElement.prototype.focus;
    let bloqueoScrollDriverActivo = false;

    function activarBloqueoScrollDriver() {
        if (bloqueoScrollDriverActivo) return;
        bloqueoScrollDriverActivo = true;

        // 1. Neutraliza cualquier scrollIntoView interno de Driver.js
        Element.prototype.scrollIntoView = function () {
            if (bloqueoScrollDriverActivo) {
                return;
            }
            return nativeScrollIntoView.apply(this, arguments);
        };

        // 2. Impide que .focus() sobre botones o popovers dispare auto-scroll del navegador
        HTMLElement.prototype.focus = function (options) {
            if (bloqueoScrollDriverActivo) {
                try {
                    return nativeFocus.call(this, Object.assign({}, options || {}, { preventScroll: true }));
                } catch (e) {
                    return nativeFocus.call(this);
                }
            }
            return nativeFocus.apply(this, arguments);
        };
    }

    function desactivarBloqueoScrollDriver() {
        if (!bloqueoScrollDriverActivo) return;
        bloqueoScrollDriverActivo = false;
        Element.prototype.scrollIntoView = nativeScrollIntoView;
        HTMLElement.prototype.focus = nativeFocus;
    }

    function obtenerContenedorScroll() {
        return document.querySelector('.muni-main');
    }

    function obtenerAlturaTopbar() {
        const topbar = document.querySelector('.muni-topbar');
        return topbar ? Math.ceil(topbar.getBoundingClientRect().height) : 70;
    }

    function actualizarEscudoTopbar(selectorOElemento) {
        const el = typeof selectorOElemento === 'string'
            ? document.querySelector(selectorOElemento)
            : selectorOElemento;
        const esElementoFijo = !el || Boolean(el.closest('.muni-topbar') || el.closest('.muni-sidebar'));
        document.body.classList.toggle('sgr-tour-in-main', !esElementoFijo);
    }

    function asegurarVisibilidadBajoTopbar(selectorOElemento, sidePreferido) {
        const el = typeof selectorOElemento === 'string'
            ? document.querySelector(selectorOElemento)
            : selectorOElemento;
        if (!el) return;

        // Asegurar siempre que window nunca esté desplazado
        if (window.scrollY !== 0 || window.scrollX !== 0) {
            window.scrollTo(0, 0);
        }

        actualizarEscudoTopbar(el);

        // Elementos fijos (barra superior y menú lateral) no mueven el contenido principal
        if (el.closest('.muni-topbar') || el.closest('.muni-sidebar')) {
            return;
        }

        const main = obtenerContenedorScroll();
        if (!main) return;

        const mainRect = main.getBoundingClientRect();
        const elRect = el.getBoundingClientRect();

        // Posición exacta del elemento dentro del contenido scrolleable de .muni-main
        const elTopDentroMain = (elRect.top - mainRect.top) + main.scrollTop;
        const altoEl = elRect.height;
        const altoMain = mainRect.height;

        const paddingSup = 24; // Aire fijo debajo del borde inferior de la barra roja
        const paddingInf = 24;
        const espacioUtil = Math.max(120, altoMain - paddingSup - paddingInf);
        const lado = sidePreferido || 'bottom';
        const altoPopoverEstimado = 235;

        // Tope máximo absoluto: si scrollTop supera este valor, el elemento tocaría el borde superior de .muni-main
        const maxScrollSeguro = Math.max(0, Math.floor(elTopDentroMain - paddingSup));
        const topActualRel = elRect.top - mainRect.top;
        const bottomActualRel = elRect.bottom - mainRect.top;

        let destino = null;

        if (altoEl >= espacioUtil - 20) {
            // Bloque muy alto (ej: tabla o formulario largo): alinear su parte superior justo bajo la barra roja
            destino = maxScrollSeguro;
        } else if (lado === 'bottom') {
            const cabeAqui = (topActualRel >= paddingSup) && ((bottomActualRel + altoPopoverEstimado + 14) <= altoMain);
            if (!cabeAqui) {
                const offsetIdeal = (altoEl + altoPopoverEstimado + 20 <= espacioUtil)
                    ? paddingSup + Math.min(24, Math.floor((espacioUtil - altoEl - altoPopoverEstimado) / 3))
                    : paddingSup;
                destino = Math.min(maxScrollSeguro, Math.max(0, Math.round(elTopDentroMain - offsetIdeal)));
            }
        } else if (lado === 'top') {
            const minTopParaPopoverArriba = paddingSup + altoPopoverEstimado + 14;
            const cabeAqui = (topActualRel >= minTopParaPopoverArriba) && (bottomActualRel <= altoMain - paddingInf);
            if (!cabeAqui) {
                if (altoEl + altoPopoverEstimado + 20 <= espacioUtil) {
                    destino = Math.min(maxScrollSeguro, Math.max(0, Math.round(elTopDentroMain - minTopParaPopoverArriba)));
                } else {
                    destino = maxScrollSeguro;
                }
            }
        } else {
            const cabeAqui = (topActualRel >= paddingSup) && (bottomActualRel <= altoMain - paddingInf);
            if (!cabeAqui) {
                const offsetCentro = paddingSup + Math.max(0, Math.floor((espacioUtil - altoEl) / 2));
                destino = Math.min(maxScrollSeguro, Math.max(0, Math.round(elTopDentroMain - offsetCentro)));
            }
        }

        // Garantía estricta: nunca permitir que el elemento quede más arriba que paddingSup debajo de la barra roja
        if (destino === null && topActualRel < paddingSup) {
            destino = maxScrollSeguro;
        }

        if (destino !== null) {
            destino = Math.min(maxScrollSeguro, Math.max(0, Math.round(destino)));
            if (Math.abs(main.scrollTop - destino) > 1) {
                main.scrollTop = destino;
                return true;
            }
        }
        return false;
    }

    // =========================================================================
    // EJECUTOR PRINCIPAL DE DRIVER.JS (POSICIONAMIENTO ESTABLE SIN SALTOS)
    // =========================================================================
    function iniciarTour(tourId, opciones) {
        const opts = Object.assign({ marcarClave: null, silenciosoSiVacio: false }, opciones || {});
        const definicion = DATA.TOURS[tourId];
        if (!definicion || !Array.isArray(definicion.steps)) {
            if (!opts.silenciosoSiVacio) {
                mostrarToast('No se encontró un guion interactivo para esa sección.');
            }
            return;
        }

        const driverFactory = window.driver && window.driver.js && window.driver.js.driver;
        if (!driverFactory) {
            console.warn('SGR Tour: Driver.js no está disponible (revise conexión CDN).');
            return;
        }

        if (activeDriver) {
            try { activeDriver.destroy(); } catch (e) {}
            activeDriver = null;
        }
        desactivarBloqueoScrollDriver();
        document.body.classList.remove('sgr-tour-in-main', 'sgr-tour-no-anim', 'sgr-tour-switching');
        cerrarCentroAyuda();

        const pasosValidos = definicion.steps.filter(elementoEsSeleccionable);
        if (!pasosValidos.length) {
            if (opts.marcarClave) {
                marcarTutorialVisto(opts.marcarClave);
            }
            if (!opts.silenciosoSiVacio) {
                mostrarToast('En esta vista no hay elementos visibles para ese tutorial en este momento.');
            }
            return;
        }

        const main = obtenerContenedorScroll();
        let scrollProgramatico = false;
        let revealRaf = null;

        function prepararPasoSincrono(paso) {
            document.body.classList.add('sgr-tour-switching');
            prepararCollapseParaPaso(paso);
            // Forzar reflujo síncrono tras abrir/cerrar collapses para medir coordenadas reales finales
            if (main) void main.offsetHeight;
            void document.body.offsetHeight;
            scrollProgramatico = true;
            asegurarVisibilidadBajoTopbar(paso.element, paso.popover && paso.popover.side);
            window.setTimeout(() => { scrollProgramatico = false; }, 60);
        }

        function revelarPopoverEstable() {
            if (revealRaf) window.cancelAnimationFrame(revealRaf);
            revealRaf = window.requestAnimationFrame(() => {
                document.body.classList.remove('sgr-tour-switching');
                revealRaf = null;
            });
        }

        // Congelar animaciones de entrada ANTES de medir la posición del primer paso
        document.body.classList.add('sgr-tour-no-anim', 'sgr-tour-switching');
        void document.body.offsetHeight;
        prepararPasoSincrono(pasosValidos[0]);

        const pasosDriver = pasosValidos.map((paso, idx) => {
            return {
                element: paso.element,
                popover: Object.assign({}, paso.popover, {
                    onNextClick: function () {
                        if (idx + 1 < pasosValidos.length) {
                            const siguiente = pasosValidos[idx + 1];
                            prepararPasoSincrono(siguiente);
                            if (activeDriver) {
                                activeDriver.moveNext();
                            }
                        } else {
                            if (activeDriver) activeDriver.destroy();
                        }
                    },
                    onPrevClick: function () {
                        if (idx - 1 >= 0) {
                            const anterior = pasosValidos[idx - 1];
                            prepararPasoSincrono(anterior);
                            if (activeDriver) {
                                activeDriver.movePrevious();
                            }
                        }
                    }
                })
            };
        });

        let yaMarcado = false;
        function finalizarMarcado() {
            if (yaMarcado) return;
            yaMarcado = true;
            if (opts.marcarClave) {
                marcarTutorialVisto(opts.marcarClave);
            }
        }

        let rafRefresh = null;
        const onViewportChange = function () {
            if (!activeDriver || scrollProgramatico) return;
            if (rafRefresh) window.cancelAnimationFrame(rafRefresh);
            rafRefresh = window.requestAnimationFrame(() => {
                if (activeDriver && !scrollProgramatico) activeDriver.refresh();
            });
        };

        window.addEventListener('resize', onViewportChange);
        if (main) {
            main.addEventListener('scroll', onViewportChange, { passive: true });
        }

        function limpiarListeners() {
            desactivarBloqueoScrollDriver();
            scrollProgramatico = false;
            document.body.classList.remove('sgr-tour-in-main', 'sgr-tour-no-anim', 'sgr-tour-switching');
            window.removeEventListener('resize', onViewportChange);
            if (main) {
                main.removeEventListener('scroll', onViewportChange);
            }
            if (rafRefresh) {
                window.cancelAnimationFrame(rafRefresh);
                rafRefresh = null;
            }
            if (revealRaf) {
                window.cancelAnimationFrame(revealRaf);
                revealRaf = null;
            }
        }

        activarBloqueoScrollDriver();

        activeDriver = driverFactory({
            showProgress: true,
            allowClose: true,
            animate: false,
            smoothScroll: false,
            overlayColor: 'rgba(15, 23, 42, 0.72)',
            stagePadding: 6,
            stageRadius: 10,
            popoverClass: 'sgr-driver-popover',
            nextBtnText: 'Siguiente →',
            prevBtnText: '← Anterior',
            doneBtnText: 'Entendido ✓',
            progressText: 'Paso {{current}} de {{total}}',
            steps: pasosDriver,
            onHighlightStarted: function (element, step) {
                document.body.classList.add('sgr-tour-switching');
                if (element) {
                    const lado = step && step.popover ? step.popover.side : 'bottom';
                    scrollProgramatico = true;
                    asegurarVisibilidadBajoTopbar(element, lado);
                    window.setTimeout(() => { scrollProgramatico = false; }, 60);
                }
            },
            onHighlighted: function (element, step) {
                actualizarEscudoTopbar(element);
                if (element && !element.closest('.muni-topbar') && !element.closest('.muni-sidebar')) {
                    const limite = obtenerAlturaTopbar() + 16;
                    const rect = element.getBoundingClientRect();
                    if (rect.top < limite) {
                        const lado = step && step.popover ? step.popover.side : 'bottom';
                        scrollProgramatico = true;
                        const seMovio = asegurarVisibilidadBajoTopbar(element, lado);
                        if (seMovio && activeDriver) {
                            activeDriver.refresh();
                        }
                        window.setTimeout(() => { scrollProgramatico = false; }, 60);
                    }
                }
                revelarPopoverEstable();
            },
            onDestroyStarted: function () {
                finalizarMarcado();
                limpiarListeners();
                if (activeDriver) {
                    activeDriver.destroy();
                }
            },
            onDestroyed: function () {
                finalizarMarcado();
                limpiarListeners();
                activeDriver = null;
            }
        });

        try {
            activeDriver.drive();
        } catch (err) {
            limpiarListeners();
            throw err;
        }
    }

    // =========================================================================
    // MODAL DE BIENVENIDA (PRIMER ACCESO DEL USUARIO)
    // =========================================================================
    function mostrarModalBienvenida() {
        const modalEl = document.getElementById('modalBienvenidaSGR');
        if (!modalEl || !window.bootstrap) return;

        const u = CONFIG.usuario || {};
        const tituloEl = document.getElementById('welcomeTituloUsuario');
        const subEl = document.getElementById('welcomeSubtituloUsuario');
        const msgEl = document.getElementById('welcomeMensajePrincipal');
        const perfilEl = document.getElementById('welcomeInfoPerfil');

        if (tituloEl) {
            tituloEl.textContent = 'Bienvenido/a, ' + (u.nombre || 'Usuario');
        }
        if (subEl) {
            subEl.textContent = (u.cargo || 'Funcionario Municipal') + ' · ' + (u.delegacion || 'La Serena');
        }
        if (msgEl) {
            msgEl.innerHTML =
                'Hola <strong>' + escapeHtml(u.nombre || '') + '</strong>, le damos la bienvenida al ' +
                '<strong>Sistema de Gestión de Resultados (SGR)</strong> de la <strong>Ilustre Municipalidad de La Serena</strong>. ' +
                'Hemos preparado un recorrido visual interactivo que le explicará con claridad cada panel, gráfico y flujo de trabajo.';
        }
        if (perfilEl) {
            perfilEl.innerHTML =
                '<div class="d-flex flex-wrap align-items-center justify-content-between gap-2">' +
                '<span><i class="bi bi-shield-check me-1 text-danger"></i><strong>Rol asignado:</strong> ' + escapeHtml(u.rol || 'Usuario') + '</span>' +
                '<span><i class="bi bi-geo-alt-fill me-1 text-danger"></i><strong>Delegación:</strong> ' + escapeHtml(u.delegacion || 'La Serena') + '</span>' +
                '</div>';
        }

        const modal = window.bootstrap.Modal.getOrCreateInstance(modalEl);

        const btnComenzar = document.getElementById('btnBienvenidaComenzar');
        const btnOmitir = document.getElementById('btnBienvenidaOmitir');

        if (btnComenzar) {
            btnComenzar.onclick = function () {
                modal.hide();
                marcarTutorialVisto('bienvenida');
                const tourPagina = DATA.MAPA_URL_A_TOUR[CONFIG.url_name] || 'dashboard_inicio';
                window.setTimeout(() => {
                    iniciarTour(tourPagina, { marcarClave: tourPagina });
                }, 360);
            };
        }

        if (btnOmitir) {
            btnOmitir.onclick = function () {
                modal.hide();
                const tourPagina = DATA.MAPA_URL_A_TOUR[CONFIG.url_name] || 'dashboard_inicio';
                marcarTutorialVisto(['bienvenida', tourPagina]);
                pulsarBotonAyuda();
                mostrarToast(
                    '<strong>Recorrido omitido.</strong> Puede abrir el botón <strong>?</strong> arriba a la derecha en cualquier momento para ver tutoriales por tema.'
                );
            };
        }

        modal.show();
    }

    // =========================================================================
    // CENTRO DE AYUDA POR NIVELES (?)
    // =========================================================================
    function abrirCentroAyuda() {
        const drawer = document.getElementById('panelCentroAyudaSGR');
        const backdrop = document.getElementById('sgrHelpBackdrop');
        const searchInput = document.getElementById('inputBuscarAyudaSGR');
        if (!drawer || !backdrop) return;

        drawerModuloActual = null;
        if (searchInput) searchInput.value = '';
        renderHelpDrawer();

        backdrop.classList.add('open');
        drawer.classList.add('open');
        drawer.setAttribute('aria-hidden', 'false');
    }

    function cerrarCentroAyuda() {
        const drawer = document.getElementById('panelCentroAyudaSGR');
        const backdrop = document.getElementById('sgrHelpBackdrop');
        if (!drawer || !backdrop) return;
        backdrop.classList.remove('open');
        drawer.classList.remove('open');
        drawer.setAttribute('aria-hidden', 'true');
    }

    function ejecutarDesdeCentroAyuda(modulo, tourId) {
        const estaEnMismaVista = modulo && modulo.urlNames.includes(CONFIG.url_name);
        if (estaEnMismaVista || (tourId === 'seguimiento_detalle' && CONFIG.url_name === 'seguimiento_detalle')) {
            iniciarTour(tourId, { marcarClave: null });
            return;
        }
        const rutaDestino = CONFIG.rutas[modulo.rutaKey] || '/';
        const separador = rutaDestino.includes('?') ? '&' : '?';
        window.location.href = rutaDestino + separador + 'tour=' + encodeURIComponent(tourId);
    }

    function renderHelpDrawer() {
        const body = document.getElementById('sgrHelpBody');
        const searchInput = document.getElementById('inputBuscarAyudaSGR');
        if (!body) return;

        const termino = (searchInput ? searchInput.value : '').trim().toLowerCase();
        const modulos = obtenerModulosPermitidos();

        // MODO BÚSQUEDA GLOBAL (busca en módulos y en todos los subtemas)
        if (termino) {
            const resultados = [];
            modulos.forEach(mod => {
                mod.subtemas.forEach(sub => {
                    const hay = (mod.titulo + ' ' + sub.titulo + ' ' + sub.desc).toLowerCase();
                    if (hay.includes(termino)) {
                        resultados.push({ mod, sub });
                    }
                });
            });

            if (!resultados.length) {
                body.innerHTML =
                    '<div class="text-center text-muted py-5 small">' +
                    '<i class="bi bi-search fs-2 d-block mb-2 opacity-50"></i>' +
                    'No se encontraron tutoriales para <strong>"' + escapeHtml(termino) + '"</strong>.' +
                    '</div>';
                return;
            }

            let html = '<div class="sgr-help-section-label">Resultados de búsqueda (' + resultados.length + ')</div>';
            resultados.forEach((r, i) => {
                html +=
                    '<button type="button" class="sgr-help-topic-btn" data-search-idx="' + i + '">' +
                    '<span class="sgr-help-module-icon"><i class="bi ' + r.sub.icono + '"></i></span>' +
                    '<div class="sgr-help-module-info">' +
                    '<div class="sgr-topic-title">' + escapeHtml(r.sub.titulo) + '</div>' +
                    '<div class="sgr-topic-desc"><strong>' + escapeHtml(r.mod.titulo) + ':</strong> ' + escapeHtml(r.sub.desc) + '</div>' +
                    '</div>' +
                    '</button>';
            });
            body.innerHTML = html;

            body.querySelectorAll('[data-search-idx]').forEach(btn => {
                btn.addEventListener('click', () => {
                    const item = resultados[Number(btn.dataset.searchIdx)];
                    ejecutarDesdeCentroAyuda(item.mod, item.sub.tourId);
                });
            });
            return;
        }

        // NIVEL 2: SUBTEMAS DE UN MÓDULO SELECCIONADO
        if (drawerModuloActual) {
            const mod = drawerModuloActual;
            const estaAqui = mod.urlNames.includes(CONFIG.url_name);

            let html =
                '<button type="button" class="sgr-help-back-btn" id="btnHelpVolverNivel1">' +
                '<i class="bi bi-arrow-left"></i> Volver a todas las secciones' +
                '</button>' +
                '<div class="d-flex align-items-center gap-2 mb-3">' +
                '<span class="sgr-help-module-icon"><i class="bi ' + mod.icono + '"></i></span>' +
                '<div>' +
                '<div class="fw-bold text-dark" style="font-size: 0.94rem;">' + escapeHtml(mod.titulo) + '</div>' +
                '<div class="text-muted" style="font-size: 0.74rem;">' + escapeHtml(mod.descripcion) + '</div>' +
                '</div>' +
                '</div>';

            if (!estaAqui) {
                html +=
                    '<div class="alert alert-light border py-2 px-3 small mb-3 text-muted">' +
                    '<i class="bi bi-box-arrow-up-right me-1 text-danger"></i>Al elegir un tema, el sistema abrirá <strong>' +
                    escapeHtml(mod.titulo) + '</strong> e iniciará automáticamente la guía.' +
                    '</div>';
            }

            html +=
                '<div class="sgr-help-section-label">Recorrido Guiado Completo</div>' +
                '<button type="button" class="sgr-help-topic-btn sgr-topic-full" data-run-tour="' + mod.tourCompleto + '">' +
                '<i class="bi bi-play-circle-fill fs-5 mt-1"></i>' +
                '<div>' +
                '<div class="sgr-topic-title">Ver recorrido completo de esta sección</div>' +
                '<div class="sgr-topic-desc">Explica paso a paso todos los elementos visibles en ' + escapeHtml(mod.titulo) + '.</div>' +
                '</div>' +
                '</button>';

            html += '<div class="sgr-help-section-label">Tutoriales Puntuales por Tema</div>';
            mod.subtemas.forEach(sub => {
                html +=
                    '<button type="button" class="sgr-help-topic-btn" data-run-tour="' + sub.tourId + '">' +
                    '<i class="bi ' + sub.icono + ' fs-5 text-danger mt-1"></i>' +
                    '<div>' +
                    '<div class="sgr-topic-title">' + escapeHtml(sub.titulo) + '</div>' +
                    '<div class="sgr-topic-desc">' + escapeHtml(sub.desc) + '</div>' +
                    '</div>' +
                    '</button>';
            });

            body.innerHTML = html;

            const backBtn = document.getElementById('btnHelpVolverNivel1');
            if (backBtn) {
                backBtn.addEventListener('click', () => {
                    drawerModuloActual = null;
                    renderHelpDrawer();
                });
            }
            body.querySelectorAll('[data-run-tour]').forEach(btn => {
                btn.addEventListener('click', () => {
                    ejecutarDesdeCentroAyuda(mod, btn.dataset.runTour);
                });
            });
            return;
        }

        // NIVEL 1: TARJETA CONTEXTUAL DE LA PÁGINA ACTUAL + TODOS LOS MÓDULOS
        const modActual = obtenerModuloActual();
        const tourActualAuto = DATA.MAPA_URL_A_TOUR[CONFIG.url_name];
        let html = '';

        if (tourActualAuto && DATA.TOURS[tourActualAuto]) {
            const nombreActual = CONFIG.url_name === 'seguimiento_detalle'
                ? 'Detalle de Seguimiento (5 Etapas)'
                : (modActual ? modActual.titulo : DATA.TOURS[tourActualAuto].titulo);

            html +=
                '<div class="sgr-help-current-card">' +
                '<div class="d-flex justify-content-between align-items-center mb-1">' +
                '<span class="badge bg-danger" style="font-size: 0.65rem;">ESTÁS EN ESTA SECCIÓN</span>' +
                '</div>' +
                '<div class="sgr-help-current-title mb-2">' + escapeHtml(nombreActual) + '</div>' +
                '<button type="button" class="btn btn-sm text-white fw-semibold w-100 mb-2" style="background: var(--muni-crimson);" id="btnTourVistaActual">' +
                '<i class="bi bi-play-fill me-1"></i>Repetir tutorial completo de esta pantalla' +
                '</button>';

            if (modActual && modActual.subtemas.length > 1 && CONFIG.url_name !== 'seguimiento_detalle') {
                html += '<div class="d-flex flex-wrap gap-1">';
                modActual.subtemas.forEach(sub => {
                    html +=
                        '<button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.72rem;" data-quick-tour="' + sub.tourId + '">' +
                        '<i class="bi ' + sub.icono + ' me-1"></i>' + escapeHtml(sub.titulo) +
                        '</button>';
                });
                html += '</div>';
            }
            html += '</div>';
        }

        html += '<div class="sgr-help-section-label">Explorar Tutoriales por Sección (Nivel 1)</div>';
        modulos.forEach(mod => {
            const visto = Boolean(vistosState[mod.tourCompleto]);
            const badgeVisto = visto
                ? '<span class="badge bg-success bg-opacity-10 text-success border border-success border-opacity-25" style="font-size:0.64rem;">Visto ✓</span>'
                : '<span class="badge bg-light text-secondary border" style="font-size:0.64rem;">' + mod.subtemas.length + ' tema' + (mod.subtemas.length === 1 ? '' : 's') + '</span>';

            html +=
                '<button type="button" class="sgr-help-module-btn" data-open-mod="' + mod.id + '">' +
                '<span class="sgr-help-module-icon"><i class="bi ' + mod.icono + '"></i></span>' +
                '<div class="sgr-help-module-info">' +
                '<div class="sgr-help-module-title">' + escapeHtml(mod.titulo) + ' ' + badgeVisto + '</div>' +
                '<div class="sgr-help-module-desc">' + escapeHtml(mod.descripcion) + '</div>' +
                '</div>' +
                '<i class="bi bi-chevron-right text-muted"></i>' +
                '</button>';
        });

        body.innerHTML = html;

        const btnActual = document.getElementById('btnTourVistaActual');
        if (btnActual && tourActualAuto) {
            btnActual.addEventListener('click', () => {
                iniciarTour(tourActualAuto, { marcarClave: null });
            });
        }
        body.querySelectorAll('[data-quick-tour]').forEach(btn => {
            btn.addEventListener('click', () => {
                iniciarTour(btn.dataset.quickTour, { marcarClave: null });
            });
        });
        body.querySelectorAll('[data-open-mod]').forEach(btn => {
            btn.addEventListener('click', () => {
                const encontrado = modulos.find(m => m.id === btn.dataset.openMod);
                if (encontrado) {
                    drawerModuloActual = encontrado;
                    renderHelpDrawer();
                }
            });
        });
    }

    // =========================================================================
    // INICIALIZACIÓN AL CARGAR LA PÁGINA
    // =========================================================================
    function init() {
        const btnAyuda = document.getElementById('btnCentroAyudaSGR');
        const btnCerrar = document.getElementById('btnCerrarAyudaSGR');
        const backdrop = document.getElementById('sgrHelpBackdrop');
        const searchInput = document.getElementById('inputBuscarAyudaSGR');
        const btnReiniciar = document.getElementById('btnReiniciarTutorialesSGR');

        if (btnAyuda) btnAyuda.addEventListener('click', abrirCentroAyuda);
        if (btnCerrar) btnCerrar.addEventListener('click', cerrarCentroAyuda);
        if (backdrop) backdrop.addEventListener('click', cerrarCentroAyuda);
        if (searchInput) searchInput.addEventListener('input', renderHelpDrawer);
        if (btnReiniciar) btnReiniciar.addEventListener('click', reiniciarTodosLosTutoriales);

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                cerrarCentroAyuda();
            }
        });

        // 1. Revisar si la URL solicita un micro-tutorial puntual (?tour=...) o bienvenida (?bienvenida=1)
        const params = new URLSearchParams(window.location.search);
        const tourSolicitado = params.get('tour');
        const forzarBienvenida = params.get('bienvenida');

        if (tourSolicitado || forzarBienvenida) {
            params.delete('tour');
            params.delete('bienvenida');
            const nuevaUrl = window.location.pathname + (params.toString() ? '?' + params.toString() : '') + window.location.hash;
            window.history.replaceState({}, '', nuevaUrl);
        }

        if (forzarBienvenida === '1') {
            window.setTimeout(mostrarModalBienvenida, 320);
            return;
        }

        if (tourSolicitado && DATA.TOURS[tourSolicitado]) {
            window.setTimeout(() => {
                iniciarTour(tourSolicitado, { marcarClave: null });
            }, 520);
            return;
        }

        // 2. Primer acceso histórico del usuario -> Modal de Bienvenida
        if (!vistosState.bienvenida) {
            window.setTimeout(mostrarModalBienvenida, 420);
            return;
        }

        // 3. Onboarding progresivo -> si es la primera vez que visita esta vista, lanzar su tour automáticamente
        const tourAuto = DATA.MAPA_URL_A_TOUR[CONFIG.url_name];
        if (tourAuto && DATA.TOURS[tourAuto] && !vistosState[tourAuto]) {
            window.setTimeout(() => {
                iniciarTour(tourAuto, { marcarClave: tourAuto, silenciosoSiVacio: true });
            }, 560);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})(window, document);

