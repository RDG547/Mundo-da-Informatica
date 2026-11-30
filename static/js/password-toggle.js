/* Persistent, delegated password controls also work after AJAX navigation. */
(() => {
    'use strict';
    if (window.passwordToggleInitialized) return;
    window.passwordToggleInitialized = true;
    function togglePassword(id) {
        const field = document.getElementById(id);
        if (!field || !['password','text'].includes(field.type)) return;
        const control = field.parentElement.querySelector('.password-toggle');
        if (!control || control.dataset.target !== id) return;
        const visible = field.type === 'password';
        field.type = visible ? 'text' : 'password';
        field.classList.add('has-toggle');
        control.setAttribute('aria-pressed', String(visible));
        control.setAttribute('aria-label', visible ? 'Ocultar senha' : 'Mostrar senha');
        const icon = control.querySelector('i');
        icon?.classList.toggle('fa-eye', !visible);
        icon?.classList.toggle('fa-eye-slash', visible);
    }
    document.addEventListener('click', event => {
        const control = event.target.closest?.('.password-toggle[data-target]');
        if (!control) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        togglePassword(control.dataset.target);
    }, true);
    window.togglePassword = togglePassword;
    window.togglePasswordField = togglePassword;
})();
