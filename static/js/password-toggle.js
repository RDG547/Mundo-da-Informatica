/** One delegated listener, including content inserted by dynamic navigation. */
(function () {
    'use strict';
    if (window.passwordToggleInitialized) return;
    window.passwordToggleInitialized = true;
    function togglePassword(id) {
        const field = document.getElementById(id);
        if (!field || !(field.type === 'password' || field.type === 'text')) return;
        const button = field.parentElement.querySelector('.password-toggle[data-target]');
        if (!button) return;
        const visible = field.type === 'password';
        field.type = visible ? 'text' : 'password';
        field.classList.toggle('has-toggle', visible);
        button.setAttribute('aria-label', visible ? 'Ocultar senha' : 'Mostrar senha');
        button.setAttribute('aria-pressed', String(visible));
        const icon = button.querySelector('i');
        icon?.classList.toggle('fa-eye', !visible);
        icon?.classList.toggle('fa-eye-slash', visible);
    }
    document.addEventListener('click', event => {
        const button = event.target.closest?.('.password-toggle[data-target]');
        if (!button) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        togglePassword(button.dataset.target);
    }, true);
    window.togglePassword = togglePassword;
    window.togglePasswordField = togglePassword;
})();
