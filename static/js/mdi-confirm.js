/* Native confirmation controller shared across administrative routes. */
(() => {
    'use strict';
    if (window.MdiConfirm) return;
    const controllers = new WeakMap();
    const icons = {primary:'fa-info-circle',success:'fa-check-circle',warning:'fa-exclamation-circle',danger:'fa-exclamation-triangle'};
    const safeIcon = (value, fallback) => /^fa-[a-z0-9-]+$/.test(value || '') ? value : fallback;
    function bind(dialog) {
        if (!dialog) return null;
        if (controllers.has(dialog)) return controllers.get(dialog);
        const accept = dialog.querySelector('[data-mdi-confirm-accept]');
        const cancel = dialog.querySelectorAll('[data-mdi-confirm-cancel]');
        if (!accept) return null;
        let pending = null;
        function finish(result = dialog.returnValue === 'confirm') {
            const active = pending;
            pending = null;
            if (!active) return;
            if (active.focus?.isConnected) active.focus.focus({preventScroll:true});
            active.resolve(result);
        }
        function close(result) {
            if (!dialog.open) return;
            dialog.close(result ? 'confirm' : 'cancel');
            finish(result);
        }
        accept.addEventListener('click', () => close(true));
        cancel.forEach(button => button.addEventListener('click', () => close(false)));
        dialog.addEventListener('click', event => {
            if (event.target !== dialog) return;
            const box = dialog.getBoundingClientRect();
            if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) close(false);
        });
        dialog.addEventListener('cancel', event => {
            event.preventDefault();
            close(false);
        });
        dialog.addEventListener('close', () => { if (!dialog.open) finish(); });
        const controller = {
            show(options = {}) {
                if (!dialog.isConnected || dialog.open) return Promise.resolve(false);
                if (pending) finish();
                const intent = Object.hasOwn(icons, options.intent) ? options.intent : 'primary';
                dialog.dataset.intent = intent;
                dialog.querySelector('[data-mdi-confirm-title]').textContent = options.title || 'Confirmar ação';
                dialog.querySelector('[data-mdi-confirm-message]').textContent = options.message || 'Deseja continuar?';
                dialog.querySelector('[data-mdi-confirm-icon]').className = 'fas ' + safeIcon(options.icon, icons[intent]);
                accept.querySelector('span').textContent = options.confirmLabel || 'Confirmar';
                accept.querySelector('i').className = 'fas ' + safeIcon(options.confirmIcon, 'fa-check');
                accept.className = 'btn-admin btn-admin-' + intent;
                return new Promise(resolve => {
                    pending = {resolve, focus:document.activeElement};
                    dialog.returnValue = 'cancel';
                    try {
                        dialog.showModal();
                        dialog.querySelector('[data-mdi-confirm-focus]')?.focus();
                    } catch (error) {
                        pending = null;
                        resolve(false);
                    }
                });
            }
        };
        controllers.set(dialog, controller);
        return controller;
    }
    const approvedForms = new WeakSet();
    document.addEventListener('submit', async event => {
        const form = event.target;
        if (!form.matches?.('form[data-mdi-confirm-message]')) return;
        if (approvedForms.delete(form)) return;
        if (event.defaultPrevented) return;
        event.preventDefault();
        const submitter = event.submitter;
        const confirmed = await window.showAdminConfirm({
            title:form.dataset.mdiConfirmTitle || 'Confirmar ação',
            message:form.dataset.mdiConfirmMessage,
            intent:'danger', confirmLabel:'Excluir', confirmIcon:'fa-trash-alt'
        });
        if (!confirmed || !form.isConnected) return;
        approvedForms.add(form);
        try { form.requestSubmit(submitter?.form === form ? submitter : undefined); }
        finally { approvedForms.delete(form); }
    });
    window.MdiConfirm = Object.freeze({bind});
    window.showAdminConfirm = options => bind(document.getElementById('adminConfirmModal'))?.show(options) ?? Promise.resolve(false);
})();
