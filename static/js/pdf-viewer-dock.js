/* Visualizador de PDF do Mundo da Informática.
 *
 * - MdiPdfViewer.open(opts): janela flutuante, não-modal, presa ao <body>.
 *   Continua aberta durante a navegação dinâmica (só o <main> é trocado) e pode
 *   ser minimizada para seguir usando o site. Após recarregar a página, volta
 *   minimizada e só baixa o PDF de novo quando o usuário a expande.
 * - MdiPdfViewer.mount(root, opts): mesmo leitor dentro de uma página
 *   (fallback /download/<id>?modo=visualizar).
 *
 * O PDF vem da mesma origem (/download/<id>?modo=pdf), que exige login e
 * aplica o limite do plano. Renderização com PDF.js (cdnjs).
 */
(() => {
    'use strict';
    if (window.MdiPdfViewer) return;

    const PDFJS_SRC = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';
    const PDFJS_WORKER = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
    const STORE_KEY = 'mdiPdfDock';
    const ZOOM_STEPS = [0.6, 0.8, 1, 1.25, 1.5, 2, 2.5];
    let pdfjsPromise = null;

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }

    function icon(name) {
        const i = el('i', 'fas ' + name);
        i.setAttribute('aria-hidden', 'true');
        return i;
    }

    function loadPdfjs() {
        if (window.pdfjsLib) {
            window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
            return Promise.resolve(window.pdfjsLib);
        }
        if (!pdfjsPromise) {
            pdfjsPromise = new Promise((resolve, reject) => {
                const script = el('script');
                script.src = PDFJS_SRC;
                script.async = true;
                script.dataset.staticBaseScript = 'true';
                script.addEventListener('load', () => {
                    window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
                    resolve(window.pdfjsLib);
                });
                script.addEventListener('error', () => {
                    pdfjsPromise = null;
                    reject(new Error('Não foi possível carregar o leitor de PDF.'));
                });
                document.head.appendChild(script);
            });
        }
        return pdfjsPromise;
    }

    function fetchPdf(src) {
        return fetch(src, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
            .then((response) => {
                if (response.ok) return response.arrayBuffer();
                return response.json().catch(() => ({})).then((data) => {
                    const error = new Error(data.message || 'Não foi possível abrir o PDF agora.');
                    error.limit = response.status === 403;
                    error.sourceUrl = data.source_url;
                    throw error;
                });
            });
    }

    /* Leitor: páginas em canvas, renderizadas sob demanda, com zoom. */
    function createReader(scrollEl, pagesEl, pageInfoEl, onChange) {
        let doc = null;
        let sheets = [];
        let zoomIndex = 2;
        let observer = null;
        const tasks = new Map();

        function availableWidth() {
            const style = getComputedStyle(pagesEl);
            const padding = parseFloat(style.paddingLeft || 0) + parseFloat(style.paddingRight || 0);
            return Math.max(220, Math.min((scrollEl.clientWidth || 600) - padding - 4, 1000));
        }

        function layout(sheet) {
            sheet.scale = (availableWidth() / sheet.base.width) * ZOOM_STEPS[zoomIndex];
            sheet.node.style.width = Math.floor(sheet.base.width * sheet.scale) + 'px';
            sheet.node.style.height = Math.floor(sheet.base.height * sheet.scale) + 'px';
        }

        function render(sheet) {
            if (!doc || sheet.renderedScale === sheet.scale) return;
            const running = tasks.get(sheet.number);
            if (running) running.cancel();
            doc.getPage(sheet.number).then((page) => {
                const ratio = Math.min(window.devicePixelRatio || 1, 2);
                const viewport = page.getViewport({ scale: sheet.scale * ratio });
                const canvas = sheet.node.querySelector('canvas') || el('canvas');
                canvas.width = Math.floor(viewport.width);
                canvas.height = Math.floor(viewport.height);
                if (!canvas.parentNode) sheet.node.appendChild(canvas);
                const task = page.render({ canvasContext: canvas.getContext('2d'), viewport });
                tasks.set(sheet.number, task);
                return task.promise.then(() => {
                    sheet.renderedScale = sheet.scale;
                    tasks.delete(sheet.number);
                });
            }).catch(() => { /* cancelada por zoom ou fechamento */ });
        }

        function currentPage() {
            const visible = sheets.filter((sheet) => sheet.visible);
            return visible.length ? visible[0].number : 1;
        }

        function updateInfo() {
            if (!doc) return;
            pageInfoEl.textContent = currentPage() + ' / ' + doc.numPages;
            onChange();
        }

        function relayout() {
            sheets.forEach((sheet) => { layout(sheet); sheet.renderedScale = null; });
            sheets.filter((sheet) => sheet.visible).forEach(render);
            onChange();
        }

        return {
            load(pdfDoc, startPage) {
                doc = pdfDoc;
                return doc.getPage(1).then((first) => {
                    const base = first.getViewport({ scale: 1 });
                    observer = new IntersectionObserver((entries) => {
                        entries.forEach((entry) => {
                            const sheet = sheets[Number(entry.target.dataset.page) - 1];
                            if (!sheet) return;
                            sheet.visible = entry.isIntersecting;
                            if (entry.isIntersecting) render(sheet);
                        });
                        updateInfo();
                    }, { root: scrollEl === document.scrollingElement ? null : scrollEl, rootMargin: '600px 0px' });
                    for (let number = 1; number <= doc.numPages; number += 1) {
                        const node = el('div', 'mdi-pdf-sheet');
                        node.dataset.page = String(number);
                        node.setAttribute('aria-label', 'Página ' + number);
                        const sheet = { number, node, base, scale: 1, renderedScale: null, visible: false };
                        sheets.push(sheet);
                        layout(sheet);
                        pagesEl.appendChild(node);
                        observer.observe(node);
                    }
                    pageInfoEl.textContent = '1 / ' + doc.numPages;
                    if (startPage > 1 && sheets[startPage - 1]) {
                        sheets[startPage - 1].node.scrollIntoView({ block: 'start' });
                    }
                    onChange();
                });
            },
            zoom(step) {
                const next = zoomIndex + step;
                if (!doc || next < 0 || next >= ZOOM_STEPS.length) return;
                zoomIndex = next;
                relayout();
            },
            relayout() { if (doc) relayout(); },
            canZoom(step) {
                const next = zoomIndex + step;
                return Boolean(doc) && next >= 0 && next < ZOOM_STEPS.length;
            },
            currentPage,
            destroy() {
                if (observer) observer.disconnect();
                tasks.forEach((task) => task.cancel());
                tasks.clear();
                sheets = [];
                pagesEl.textContent = '';
                if (doc) doc.destroy();
                doc = null;
            },
        };
    }

    function statusMessage(statusEl, message, action) {
        statusEl.textContent = '';
        statusEl.appendChild(icon(action ? 'fa-exclamation-circle' : 'fa-spinner fa-spin'));
        statusEl.appendChild(el('p', '', message));
        if (action) statusEl.appendChild(action);
        statusEl.hidden = false;
    }

    function actionLink(href, iconName, label, external) {
        const link = el('a', 'mdi-pdf-btn primary');
        link.href = href;
        if (external) { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
        link.append(icon(iconName), el('span', 'mdi-pdf-label', label));
        return link;
    }

    function openDocument(src, reader, statusEl, startPage) {
        statusMessage(statusEl, 'Carregando o PDF…');
        return fetchPdf(src)
            .then((buffer) => loadPdfjs().then((pdfjs) => pdfjs.getDocument({ data: new Uint8Array(buffer), isEvalSupported: false }).promise))
            .then((doc) => reader.load(doc, startPage))
            .then(() => { statusEl.hidden = true; })
            .catch((error) => {
                if (error && error.limit) {
                    statusMessage(statusEl, error.message, actionLink('/planos', 'fa-crown', 'Ver planos', false));
                    return;
                }
                const source = error && error.sourceUrl;
                statusMessage(statusEl, (error && error.message) || 'Não foi possível abrir o PDF agora.',
                    source ? actionLink(source, 'fa-external-link-alt', 'Abrir na fonte oficial', true) : null);
            });
    }

    /* ---------- Janela flutuante ---------- */
    const dock = {
        root: null, reader: null, opts: null, state: 'closed', loaded: false,

        build() {
            if (this.root && this.root.isConnected) return;
            const root = el('div', 'mdi-pdf-dock');
            root.setAttribute('role', 'dialog');
            root.setAttribute('aria-modal', 'false');
            root.setAttribute('aria-label', 'Visualizador de PDF');
            root.hidden = true;

            const bar = el('div', 'mdi-pdf-dock-bar');
            const titleBtn = el('button', 'mdi-pdf-dock-title');
            titleBtn.type = 'button';
            titleBtn.title = 'Expandir ou minimizar';
            const titleText = el('span', 'mdi-pdf-dock-name');
            const pageInfo = el('span', 'mdi-pdf-dock-page', '–');
            titleBtn.append(icon('fa-file-pdf'), titleText, pageInfo);

            const tools = el('div', 'mdi-pdf-dock-tools');
            const mk = (iconName, label, action) => {
                const b = el('button', 'mdi-pdf-btn');
                b.type = 'button';
                b.dataset.dockAction = action;
                b.setAttribute('aria-label', label);
                b.title = label;
                b.appendChild(icon(iconName));
                return b;
            };
            const zoomOut = mk('fa-search-minus', 'Diminuir zoom', 'zoom-out');
            const zoomIn = mk('fa-search-plus', 'Aumentar zoom', 'zoom-in');
            const download = el('a', 'mdi-pdf-btn download-btn');
            download.dataset.action = 'download';
            download.title = 'Baixar PDF';
            download.setAttribute('aria-label', 'Baixar PDF');
            download.appendChild(icon('fa-download'));
            const source = el('a', 'mdi-pdf-btn mdi-pdf-dock-source');
            source.target = '_blank';
            source.rel = 'noopener noreferrer';
            source.title = 'Abrir na fonte oficial';
            source.setAttribute('aria-label', 'Abrir na fonte oficial');
            source.appendChild(icon('fa-external-link-alt'));
            const expand = mk('fa-expand', 'Tela cheia', 'expand');
            const minimize = mk('fa-window-minimize', 'Minimizar e continuar navegando', 'minimize');
            const close = mk('fa-times', 'Fechar PDF', 'close');
            tools.append(zoomOut, zoomIn, download, source, expand, minimize, close);
            bar.append(titleBtn, tools);

            const body = el('div', 'mdi-pdf-dock-body');
            const status = el('div', 'mdi-pdf-status');
            const pages = el('div', 'mdi-pdf-pages');
            body.append(status, pages);
            root.append(bar, body);
            document.body.appendChild(root);

            this.root = root;
            this.els = { titleBtn, titleText, pageInfo, zoomOut, zoomIn, download, source, expand, body, status, pages };
            this.reader = createReader(body, pages, pageInfo, () => this.sync());

            titleBtn.addEventListener('click', () => {
                if (this.state === 'min') this.setState('open'); else this.setState('min');
            });
            tools.addEventListener('click', (event) => {
                const action = event.target.closest('[data-dock-action]')?.dataset.dockAction;
                if (!action) return;
                if (action === 'zoom-in') this.reader.zoom(1);
                if (action === 'zoom-out') this.reader.zoom(-1);
                if (action === 'expand') this.setState(this.state === 'max' ? 'open' : 'max');
                if (action === 'minimize') this.setState('min');
                if (action === 'close') this.close();
            });
            root.addEventListener('keydown', (event) => {
                if (event.key === 'Escape' && this.state !== 'min') { event.stopPropagation(); this.setState('min'); }
            });
            let resizeTimer = null;
            window.addEventListener('resize', () => {
                if (this.state === 'closed' || this.state === 'min') return;
                clearTimeout(resizeTimer);
                resizeTimer = setTimeout(() => this.reader.relayout(), 200);
            });
        },

        fill(opts) {
            this.opts = opts;
            this.els.titleText.textContent = opts.title || 'PDF';
            this.els.download.href = opts.downloadUrl || '#';
            this.els.download.hidden = !opts.downloadUrl;
            this.els.source.href = opts.sourceUrl || '#';
            this.els.source.hidden = !opts.sourceUrl;
            if (opts.sourceHost) this.els.source.title = 'Abrir na fonte oficial (' + opts.sourceHost + ')';
            // O botão de baixar passa pelo controle de limite do plano (download-control.js).
            if (typeof window.setupDownloadButtons === 'function') window.setupDownloadButtons();
        },

        open(opts) {
            this.build();
            const same = this.opts && this.loaded && this.opts.src === opts.src;
            if (!same) {
                this.reader.destroy();
                this.loaded = false;
            }
            this.fill(Object.assign({}, opts, { page: same ? this.reader.currentPage() : (opts.startPage || 1) }));
            this.setState(this.state === 'max' ? 'max' : 'open');
            this.els.titleBtn.focus({ preventScroll: true });
        },

        load(startPage) {
            this.loaded = true;
            openDocument(this.opts.src, this.reader, this.els.status, startPage).then(() => this.sync());
        },

        setState(state) {
            if (!this.root) return;
            this.state = state;
            this.root.hidden = state === 'closed';
            this.root.dataset.state = state;
            document.documentElement.classList.toggle('mdi-pdf-dock-open', state === 'open' || state === 'max');
            document.documentElement.classList.toggle('mdi-pdf-dock-max', state === 'max');
            this.els.expand.firstChild.className = 'fas ' + (state === 'max' ? 'fa-compress' : 'fa-expand');
            this.els.expand.title = state === 'max' ? 'Sair da tela cheia' : 'Tela cheia';
            if ((state === 'open' || state === 'max') && !this.loaded && this.opts) this.load(this.opts.page || 1);
            if (state === 'open' || state === 'max') setTimeout(() => this.reader.relayout(), 220);
            this.sync();
        },

        sync() {
            if (!this.root) return;
            this.els.zoomIn.disabled = !this.reader.canZoom(1);
            this.els.zoomOut.disabled = !this.reader.canZoom(-1);
            try {
                if (this.state === 'closed' || !this.opts) sessionStorage.removeItem(STORE_KEY);
                else sessionStorage.setItem(STORE_KEY, JSON.stringify(Object.assign({}, this.opts, {
                    page: this.loaded ? this.reader.currentPage() : (this.opts.page || 1),
                    state: this.state === 'max' ? 'open' : this.state,
                })));
            } catch (_error) { /* armazenamento indisponível */ }
        },

        close() {
            if (!this.root) return;
            this.reader.destroy();
            this.loaded = false;
            this.opts = null;
            this.setState('closed');
        },

        restore() {
            let saved = null;
            try { saved = JSON.parse(sessionStorage.getItem(STORE_KEY) || 'null'); } catch (_error) { saved = null; }
            if (!saved || !saved.src) return;
            this.build();
            this.fill(saved);
            this.loaded = false;
            // Volta minimizada; o PDF só é buscado de novo quando o usuário expande.
            this.setState('min');
            this.els.pageInfo.textContent = 'pág. ' + (saved.page || 1);
        },
    };

    /* ---------- Leitor dentro de uma página ---------- */
    function mount(root, opts) {
        if (!root || root.dataset.pdfMounted === 'true') return;
        root.dataset.pdfMounted = 'true';
        const status = root.querySelector('[data-pdf-status]');
        const pages = root.querySelector('[data-pdf-pages]');
        const pageInfo = root.querySelector('[data-pdf-page-info]');
        const zoomButtons = root.querySelectorAll('[data-pdf-zoom]');
        const reader = createReader(document.scrollingElement, pages, pageInfo, () => {
            zoomButtons.forEach((button) => { button.disabled = !reader.canZoom(Number(button.dataset.pdfZoom)); });
        });
        zoomButtons.forEach((button) => button.addEventListener('click', () => reader.zoom(Number(button.dataset.pdfZoom))));
        let resizeTimer = null;
        window.addEventListener('resize', () => {
            if (!root.isConnected) return;
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(() => reader.relayout(), 200);
        });
        openDocument(opts.src, reader, status, 1);
    }

    window.MdiPdfViewer = Object.freeze({
        open: (opts) => dock.open(opts),
        close: () => dock.close(),
        mount,
    });

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => dock.restore(), { once: true });
    else dock.restore();
})();
