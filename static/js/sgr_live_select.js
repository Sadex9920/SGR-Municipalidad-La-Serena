(function () {
    'use strict';

    var DEFAULT_PAGE_SIZE = 6;

    function normalizarTexto(str) {
        return (str || '')
            .toString()
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function esOpcionFiltroTodos(opt) {
        if (!opt || opt.value !== '') return false;
        var norm = normalizarTexto(opt.textContent);
        return /^tod[oa]s(\s|$)/.test(norm);
    }

    function esOpcionPlaceholder(opt) {
        if (!opt) return false;
        if (opt.value === '' && !esOpcionFiltroTodos(opt)) {
            return true;
        }
        return false;
    }

    function esTextoGenericoOIngles(textoLimpio) {
        var norm = normalizarTexto(textoLimpio);
        if (!norm) return true;
        if (/^[-–—_.]+$/.test(norm)) return true;
        if (
            norm === 'select an option' ||
            norm === 'select option' ||
            norm === 'select' ||
            norm === 'choose an option' ||
            norm === 'choose option' ||
            norm === 'choose' ||
            norm === 'none' ||
            norm.indexOf('select an option') !== -1 ||
            norm.indexOf('choose an option') !== -1
        ) {
            return true;
        }
        return false;
    }

    function limpiarTextoPlaceholder(textoRaw, placeholderBusqueda) {
        var limpio = (textoRaw || '')
            .toString()
            .replace(/^[\s\-–—]+|[\s\-–—]+$/g, '')
            .trim();

        if (!esTextoGenericoOIngles(limpio)) {
            return limpio;
        }

        if (placeholderBusqueda) {
            var pb = placeholderBusqueda.toString().trim();
            if (/^buscar\s+/i.test(pb)) {
                return pb.replace(/^buscar\s+/i, 'Seleccionar ');
            }
            if (!/^escribir\s+/i.test(pb)) {
                return pb;
            }
        }
        return 'Seleccione una opción...';
    }

    function crearTextoResaltado(textoOriginal, terminoNorm) {
        var frag = document.createDocumentFragment();
        if (!terminoNorm) {
            frag.appendChild(document.createTextNode(textoOriginal));
            return frag;
        }
        var normOriginal = '';
        var mapaIndices = [];
        for (var i = 0; i < textoOriginal.length; i++) {
            var chNorm = textoOriginal[i]
                .normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '')
                .toLowerCase();
            for (var j = 0; j < chNorm.length; j++) {
                normOriginal += chNorm[j];
                mapaIndices.push(i);
            }
        }
        var pos = normOriginal.indexOf(terminoNorm);
        if (pos === -1) {
            frag.appendChild(document.createTextNode(textoOriginal));
            return frag;
        }
        var startIdx = mapaIndices[pos];
        var endIdx = mapaIndices[pos + terminoNorm.length - 1] + 1;
        if (startIdx > 0) {
            frag.appendChild(document.createTextNode(textoOriginal.slice(0, startIdx)));
        }
        var mark = document.createElement('mark');
        mark.textContent = textoOriginal.slice(startIdx, endIdx);
        frag.appendChild(mark);
        if (endIdx < textoOriginal.length) {
            frag.appendChild(document.createTextNode(textoOriginal.slice(endIdx)));
        }
        return frag;
    }

    var instanciaAbierta = null;

    function inicializarLiveSelect(select, opcionesExtra) {
        if (!select || select.disabled || select.dataset.sgrLsInit === '1') {
            return;
        }
        select.dataset.sgrLsInit = '1';

        var extra = opcionesExtra || {};
        var placeholderBusqueda = extra.placeholder || select.dataset.placeholder || 'Escribir para buscar...';
        var pageSize = parseInt(extra.pageSize || select.dataset.pageSize || DEFAULT_PAGE_SIZE, 10);
        if (!pageSize || pageSize < 1) pageSize = DEFAULT_PAGE_SIZE;

        var opcionVacia = null;
        Array.prototype.forEach.call(select.options, function (opt) {
            if (opt.value === '' && !opcionVacia) {
                opcionVacia = opt;
            }
        });
        var tieneOpcionVacia = Boolean(opcionVacia);
        var esFiltroTodos = esOpcionFiltroTodos(opcionVacia);

        // Sanear en el <select> nativo cualquier texto en inglés o guiones decorativos
        if (opcionVacia && !esFiltroTodos) {
            opcionVacia.textContent = limpiarTextoPlaceholder(opcionVacia.textContent, placeholderBusqueda);
        }

        var textoPlaceholderTrigger = esFiltroTodos
            ? opcionVacia.textContent.trim()
            : limpiarTextoPlaceholder(opcionVacia ? opcionVacia.textContent : '', placeholderBusqueda);

        var wrap = document.createElement('div');
        wrap.className = 'sgr-ls-wrap';
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        select.classList.add('sgr-ls-native-hidden');
        select.setAttribute('tabindex', '-1');
        select.setAttribute('aria-hidden', 'true');

        var trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'sgr-ls-trigger';
        trigger.setAttribute('role', 'combobox');
        trigger.setAttribute('aria-haspopup', 'listbox');
        trigger.setAttribute('aria-expanded', 'false');

        var triggerLeft = document.createElement('span');
        triggerLeft.className = 'sgr-ls-trigger-left';

        var iconSearch = document.createElement('i');
        iconSearch.className = 'bi bi-search sgr-ls-icon';
        triggerLeft.appendChild(iconSearch);

        var labelSpan = document.createElement('span');
        labelSpan.className = 'sgr-ls-label';
        triggerLeft.appendChild(labelSpan);

        var actionsSpan = document.createElement('span');
        actionsSpan.className = 'sgr-ls-actions';

        var clearBtn = document.createElement('span');
        clearBtn.className = 'sgr-ls-clear';
        clearBtn.title = esFiltroTodos ? 'Quitar filtro' : 'Limpiar selección';
        clearBtn.setAttribute('role', 'button');
        clearBtn.setAttribute('aria-label', clearBtn.title);
        clearBtn.innerHTML = '<i class="bi bi-x"></i>';
        clearBtn.style.display = 'none';
        actionsSpan.appendChild(clearBtn);

        var caretIcon = document.createElement('i');
        caretIcon.className = 'bi bi-chevron-down sgr-ls-caret';
        actionsSpan.appendChild(caretIcon);

        trigger.appendChild(triggerLeft);
        trigger.appendChild(actionsSpan);
        wrap.appendChild(trigger);

        // Panel desplegable en document.body (nunca recortado por overflow:hidden)
        var panel = document.createElement('div');
        panel.className = 'sgr-ls-panel';

        var searchBox = document.createElement('div');
        searchBox.className = 'sgr-ls-search-box';

        var searchInput = document.createElement('input');
        searchInput.type = 'text';
        searchInput.className = 'sgr-ls-search-input';
        searchInput.placeholder = placeholderBusqueda;
        searchInput.autocomplete = 'off';
        searchBox.appendChild(searchInput);

        var countSpan = document.createElement('span');
        countSpan.className = 'sgr-ls-count';
        searchBox.appendChild(countSpan);

        var listEl = document.createElement('ul');
        listEl.className = 'sgr-ls-list';
        listEl.setAttribute('role', 'listbox');

        panel.appendChild(searchBox);
        panel.appendChild(listEl);
        document.body.appendChild(panel);

        var opcionesVisibles = [];
        var opcionesRenderizadas = [];
        var limiteMostrado = pageSize;
        var activeIndex = -1;

        function actualizarTextoTrigger() {
            var optSel = select.options[select.selectedIndex];
            if (!select.value || !optSel || esOpcionPlaceholder(optSel)) {
                labelSpan.textContent = textoPlaceholderTrigger;
                labelSpan.classList.add('is-placeholder');
                clearBtn.style.display = 'none';
            } else {
                labelSpan.textContent = optSel.textContent.trim();
                labelSpan.classList.remove('is-placeholder');
                clearBtn.style.display = tieneOpcionVacia ? 'inline-flex' : 'none';
            }
        }

        function posicionarPanel() {
            var rect = trigger.getBoundingClientRect();
            var ancho = Math.max(rect.width, 250);
            if (ancho > window.innerWidth - 16) {
                ancho = window.innerWidth - 16;
            }
            var left = rect.left;
            if (left + ancho > window.innerWidth - 8) {
                left = Math.max(8, window.innerWidth - ancho - 8);
            }
            panel.style.width = ancho + 'px';
            panel.style.left = left + 'px';

            var espacioAbajo = window.innerHeight - rect.bottom - 12;
            var altoPanel = Math.min(panel.scrollHeight || 310, 340);
            if (espacioAbajo < 190 && rect.top > espacioAbajo) {
                panel.style.top = Math.max(8, rect.top - altoPanel - 4) + 'px';
            } else {
                panel.style.top = (rect.bottom + 4) + 'px';
            }
        }

        function renderOpciones(termino, mantenerLimite) {
            var termNorm = normalizarTexto(termino);
            if (!mantenerLimite) {
                limiteMostrado = pageSize;
            }

            listEl.innerHTML = '';
            opcionesVisibles = [];
            opcionesRenderizadas = [];
            activeIndex = -1;

            Array.prototype.forEach.call(select.options, function (opt) {
                // Excluir textos de fondo / placeholders vacíos y opciones deshabilitadas del menú desplegable
                if (esOpcionPlaceholder(opt) || opt.disabled || opt.hidden) {
                    return;
                }
                var texto = opt.textContent.trim();
                var textoNorm = normalizarTexto(texto);
                if (!termNorm || textoNorm.indexOf(termNorm) !== -1) {
                    opcionesVisibles.push(opt);
                }
            });

            var totalCoincidencias = opcionesVisibles.length;
            var aMostrar = Math.min(totalCoincidencias, limiteMostrado);
            countSpan.textContent = aMostrar + '/' + totalCoincidencias;

            if (!totalCoincidencias) {
                var emptyLi = document.createElement('li');
                emptyLi.className = 'sgr-ls-empty';
                emptyLi.textContent = termino.trim()
                    ? ('Sin coincidencias para "' + termino.trim() + '"')
                    : 'No hay opciones disponibles';
                listEl.appendChild(emptyLi);
                return;
            }

            opcionesRenderizadas = opcionesVisibles.slice(0, aMostrar);

            opcionesRenderizadas.forEach(function (opt, idx) {
                var li = document.createElement('li');
                li.className = 'sgr-ls-option';
                li.setAttribute('role', 'option');
                li.dataset.value = opt.value;
                li.dataset.idx = String(idx);

                var isSelected = (opt.value === select.value);
                if (isSelected) {
                    li.classList.add('is-selected');
                    li.setAttribute('aria-selected', 'true');
                    activeIndex = idx;
                } else {
                    li.setAttribute('aria-selected', 'false');
                }

                var spanTxt = document.createElement('span');
                spanTxt.appendChild(crearTextoResaltado(opt.textContent.trim(), termNorm));
                li.appendChild(spanTxt);

                if (isSelected) {
                    var chk = document.createElement('i');
                    chk.className = 'bi bi-check2 sgr-ls-check';
                    li.appendChild(chk);
                }

                li.addEventListener('mousedown', function (ev) {
                    ev.preventDefault();
                    seleccionarValor(opt.value);
                });

                listEl.appendChild(li);
            });

            // Botón "Cargar más" cuando superan el límite de 6
            if (totalCoincidencias > aMostrar) {
                var restantes = totalCoincidencias - aMostrar;
                var siguienteLote = Math.min(pageSize, restantes);
                var moreLi = document.createElement('li');
                moreLi.className = 'sgr-ls-more-row';

                var moreBtn = document.createElement('button');
                moreBtn.type = 'button';
                moreBtn.className = 'sgr-ls-more-btn';
                moreBtn.innerHTML =
                    '<i class="bi bi-plus-circle"></i> ' +
                    'Cargar ' + siguienteLote + ' más (quedan ' + restantes + ')';

                moreBtn.addEventListener('mousedown', function (ev) {
                    ev.preventDefault();
                    ev.stopPropagation();
                    limiteMostrado += pageSize;
                    renderOpciones(searchInput.value, true);
                    posicionarPanel();
                    searchInput.focus();
                });

                moreLi.appendChild(moreBtn);
                listEl.appendChild(moreLi);
            }

            if (activeIndex === -1 && opcionesRenderizadas.length > 0) {
                activeIndex = 0;
            }
            marcarActivo();
        }

        function marcarActivo() {
            var items = listEl.querySelectorAll('.sgr-ls-option');
            items.forEach(function (el, idx) {
                if (idx === activeIndex) {
                    el.classList.add('is-active');
                    if (el.scrollIntoView) {
                        el.scrollIntoView({ block: 'nearest' });
                    }
                } else {
                    el.classList.remove('is-active');
                }
            });
        }

        function seleccionarValor(nuevoValor) {
            var cambio = (select.value !== nuevoValor);
            select.value = nuevoValor;
            trigger.classList.remove('is-invalid');
            actualizarTextoTrigger();
            cerrar();
            if (cambio) {
                select.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }

        function abrir() {
            if (instanciaAbierta && instanciaAbierta !== api) {
                instanciaAbierta.cerrar();
            }
            searchInput.value = '';
            renderOpciones('', false);
            panel.classList.add('is-open');
            trigger.classList.add('is-open');
            trigger.setAttribute('aria-expanded', 'true');
            posicionarPanel();
            instanciaAbierta = api;
            setTimeout(function () {
                searchInput.focus();
            }, 10);
        }

        function cerrar() {
            panel.classList.remove('is-open');
            trigger.classList.remove('is-open');
            trigger.setAttribute('aria-expanded', 'false');
            if (instanciaAbierta === api) {
                instanciaAbierta = null;
            }
        }

        var api = {
            cerrar: cerrar,
            reposicionar: posicionarPanel,
            panel: panel,
            wrap: wrap,
            actualizar: actualizarTextoTrigger
        };

        select.addEventListener('invalid', function () {
            trigger.classList.add('is-invalid');
        });

        trigger.addEventListener('click', function (ev) {
            if (ev.target.closest('.sgr-ls-clear')) {
                return;
            }
            if (panel.classList.contains('is-open')) {
                cerrar();
            } else {
                abrir();
            }
        });

        clearBtn.addEventListener('click', function (ev) {
            ev.stopPropagation();
            ev.preventDefault();
            seleccionarValor('');
        });

        searchInput.addEventListener('input', function () {
            renderOpciones(searchInput.value, false);
            posicionarPanel();
        });

        searchInput.addEventListener('keydown', function (ev) {
            if (ev.key === 'ArrowDown') {
                ev.preventDefault();
                if (opcionesRenderizadas.length) {
                    activeIndex = (activeIndex + 1) % opcionesRenderizadas.length;
                    marcarActivo();
                }
            } else if (ev.key === 'ArrowUp') {
                ev.preventDefault();
                if (opcionesRenderizadas.length) {
                    activeIndex = (activeIndex - 1 + opcionesRenderizadas.length) % opcionesRenderizadas.length;
                    marcarActivo();
                }
            } else if (ev.key === 'Enter') {
                ev.preventDefault();
                if (activeIndex >= 0 && opcionesRenderizadas[activeIndex]) {
                    seleccionarValor(opcionesRenderizadas[activeIndex].value);
                }
            } else if (ev.key === 'Escape') {
                ev.preventDefault();
                cerrar();
                trigger.focus();
            }
        });

        actualizarTextoTrigger();
        return api;
    }

    // Sanear también cualquier <select> nativo (sin SGRLiveSelect) para eliminar textos en inglés
    // y evitar que un placeholder vacío sea seleccionable en campos obligatorios
    function sanearSelectsNativosEnEspanol() {
        document.querySelectorAll('select').forEach(function (sel) {
            if (sel.dataset.sgrLsInit === '1') return;
            Array.prototype.forEach.call(sel.options, function (opt) {
                if (esOpcionPlaceholder(opt)) {
                    opt.textContent = limpiarTextoPlaceholder(opt.textContent, sel.dataset.placeholder || '');
                    if (sel.required) {
                        opt.disabled = true;
                        opt.hidden = true;
                    }
                }
            });
        });
    }

    // Filtro en vivo instantáneo para tablas y listas de tarjetas
    function inicializarFiltrosEnVivoDom() {
        document.querySelectorAll('input[data-sgr-live-table]').forEach(function (input) {
            if (input.dataset.sgrLiveInit === '1') return;
            input.dataset.sgrLiveInit = '1';

            var tabla = document.querySelector(input.dataset.sgrLiveTable);
            if (!tabla || !tabla.tBodies.length) return;

            var tbody = tabla.tBodies[0];
            var badgeEl = input.dataset.sgrLiveCount ? document.querySelector(input.dataset.sgrLiveCount) : null;
            var colCount = tabla.tHead && tabla.tHead.rows[0] ? tabla.tHead.rows[0].cells.length : 6;

            var filasDatos = Array.prototype.filter.call(tbody.rows, function (row) {
                return !row.querySelector('td[colspan]');
            });

            var emptyRow = document.createElement('tr');
            emptyRow.className = 'sgr-live-empty-row';
            emptyRow.style.display = 'none';
            var emptyTd = document.createElement('td');
            emptyTd.colSpan = colCount;
            emptyTd.className = 'text-center text-muted py-4 small';
            emptyRow.appendChild(emptyTd);
            tbody.appendChild(emptyRow);

            function filtrar() {
                var term = normalizarTexto(input.value);
                var visibles = 0;
                filasDatos.forEach(function (row) {
                    var ok = !term || normalizarTexto(row.textContent).indexOf(term) !== -1;
                    row.style.display = ok ? '' : 'none';
                    if (ok) visibles++;
                });
                if (filasDatos.length > 0 && visibles === 0) {
                    emptyTd.textContent = 'No se encontraron registros que coincidan con "' + input.value.trim() + '".';
                    emptyRow.style.display = '';
                } else {
                    emptyRow.style.display = 'none';
                }
                if (badgeEl) {
                    badgeEl.textContent = term
                        ? ('Mostrando ' + visibles + ' de ' + filasDatos.length)
                        : (filasDatos.length + ' registro' + (filasDatos.length === 1 ? '' : 's'));
                }
            }

            input.addEventListener('input', filtrar);
            filtrar();
        });

        document.querySelectorAll('input[data-sgr-live-list]').forEach(function (input) {
            if (input.dataset.sgrLiveInit === '1') return;
            input.dataset.sgrLiveInit = '1';

            var cont = document.querySelector(input.dataset.sgrLiveList);
            if (!cont) return;

            var badgeEl = input.dataset.sgrLiveCount ? document.querySelector(input.dataset.sgrLiveCount) : null;
            var unitLabel = input.dataset.sgrLiveUnit || 'registro';
            var items = Array.prototype.slice.call(cont.querySelectorAll('[data-sgr-live-item]'));

            var emptyMsg = document.createElement('div');
            emptyMsg.className = 'text-muted small text-center py-4 mb-0 border rounded-3 bg-light';
            emptyMsg.style.display = 'none';
            cont.appendChild(emptyMsg);

            function pluralizar(n, palabra) {
                if (n === 1) return palabra;
                if (palabra.endsWith('d')) return palabra + 'es';
                return palabra + 's';
            }

            function filtrarLista() {
                var term = normalizarTexto(input.value);
                var visibles = 0;
                items.forEach(function (el) {
                    var searchable = el.dataset.sgrSearch || el.textContent;
                    var ok = !term || normalizarTexto(searchable).indexOf(term) !== -1;
                    el.classList.toggle('d-none', !ok);
                    if (ok) visibles++;
                });
                if (items.length > 0 && visibles === 0) {
                    emptyMsg.innerHTML = '<i class="bi bi-search me-1"></i>No se encontraron coincidencias para "<strong>' + input.value.trim().replace(/</g, '&lt;') + '</strong>".';
                    emptyMsg.style.display = '';
                } else {
                    emptyMsg.style.display = 'none';
                }
                if (badgeEl) {
                    badgeEl.textContent = term
                        ? ('Mostrando ' + visibles + ' de ' + items.length)
                        : (items.length + ' ' + pluralizar(items.length, unitLabel));
                }
            }

            input.addEventListener('input', filtrarLista);
            filtrarLista();
        });
    }

    // Mover todos los modales Bootstrap fuera de .muni-main hacia document.body
    // para evitar recorte/solapamiento bajo la barra lateral y superior fijas
    function portarModalesAlBody() {
        var mainEl = document.querySelector('.muni-main');
        if (!mainEl) return;
        mainEl.querySelectorAll('.modal').forEach(function (modalEl) {
            if (modalEl.parentElement !== document.body) {
                document.body.appendChild(modalEl);
            }
        });
    }

    window.SGRLiveSelect = {
        init: inicializarLiveSelect,
        initBySelector: function (selector, opciones) {
            document.querySelectorAll(selector).forEach(function (el) {
                inicializarLiveSelect(el, opciones);
            });
        }
    };

    document.addEventListener('mousedown', function (ev) {
        if (!instanciaAbierta) return;
        if (!instanciaAbierta.panel.contains(ev.target) && !instanciaAbierta.wrap.contains(ev.target)) {
            instanciaAbierta.cerrar();
        }
    });

    window.addEventListener('resize', function () {
        if (instanciaAbierta) instanciaAbierta.reposicionar();
    });

    window.addEventListener('scroll', function (ev) {
        if (!instanciaAbierta) return;
        if (ev && ev.target && instanciaAbierta.panel && instanciaAbierta.panel.contains(ev.target)) {
            return;
        }
        instanciaAbierta.reposicionar();
    }, true);

    document.addEventListener('DOMContentLoaded', function () {
        portarModalesAlBody();
        document.querySelectorAll('select[data-sgr-live-select]').forEach(function (sel) {
            inicializarLiveSelect(sel);
        });
        // Ejecutar después de otros DOMContentLoaded que inicialicen SGRLiveSelect manualmente
        setTimeout(sanearSelectsNativosEnEspanol, 0);
        inicializarFiltrosEnVivoDom();
    });
})();
