(function () {
    if (window.__mdiGoogleAuthInstalled) return;
    window.__mdiGoogleAuthInstalled = true;
    let sdkPromise = null;
    function loadSdkScript(src) {
        return new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = src;
            script.dataset.staticBaseScript = 'true';
            const timeout = setTimeout(() => { script.remove(); reject(new Error('Firebase SDK timeout')); }, 10000);
            script.onload = () => { clearTimeout(timeout); resolve(); };
            script.onerror = () => { clearTimeout(timeout); script.remove(); reject(new Error('Firebase SDK indisponível')); };
            document.head.appendChild(script);
        });
    }
    function ensureFirebaseSdk() {
        if (window.firebase?.auth) return Promise.resolve();
        if (!sdkPromise) sdkPromise = (async () => {
            const base = 'https://www.gstatic.com/firebasejs/10.14.1/';
            if (!window.firebase?.initializeApp) await loadSdkScript(base + 'firebase-app-compat.js');
            if (!window.firebase?.auth) await loadSdkScript(base + 'firebase-auth-compat.js');
        })().catch(error => { sdkPromise = null; throw error; });
        return sdkPromise;
    }
    let retryTimer = null;
    let retryCount = 0;
    const MAX_RETRIES = 20;

    function readFirebaseConfig() {
        const configScript = document.getElementById('firebase-config');
        if (!configScript) return null;

        try {
            const parsed = JSON.parse(configScript.textContent || '{}');
            if (!parsed || !parsed.apiKey || !parsed.authDomain || !parsed.projectId || !parsed.appId) {
                return null;
            }
            return parsed;
        } catch (error) {
            console.error('[GOOGLE-AUTH] Config Firebase inválida:', error);
            return null;
        }
    }

    function setButtonsState(disabled, text) {
        document.querySelectorAll('[data-google-auth-button]').forEach((btn) => {
            btn.disabled = disabled;
            if (disabled) {
                btn.classList.add('is-disabled');
                if (text) btn.setAttribute('title', text);
            } else {
                btn.classList.remove('is-disabled');
                btn.removeAttribute('title');
            }
        });
    }

    function showError(message) {
        if (typeof window.showNotification === 'function') {
            window.showNotification(message, 'error');
            return;
        }
        alert(message);
    }

    async function authenticateWithBackend(idToken) {
        const csrfToken = (window.csrfUtils && window.csrfUtils.getCsrfToken && window.csrfUtils.getCsrfToken())
            || document.querySelector('meta[name="csrf-token"]')?.getAttribute('content')
            || '';

        const selectedPlan = document.querySelector('input[name="selected_plan"]')?.value || '';
        const next = new URLSearchParams(window.location.search).get('next')
            || (['premium', 'vip'].includes(selectedPlan) ? `/planos?checkout=${encodeURIComponent(selectedPlan)}` : '');

        const response = await fetch('/auth/google', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': csrfToken
            },
            credentials: 'same-origin',
            body: JSON.stringify({ idToken, next })
        });

        const data = await response.json();
        if (!response.ok || !data.success) {
            throw new Error(data.message || 'Falha na autenticação com Google.');
        }
        return data;
    }

    async function initializeGoogleAuth() {
        const buttons = document.querySelectorAll('[data-google-auth-button]');
        if (!buttons.length) return;

        const firebaseConfig = readFirebaseConfig();
        if (!firebaseConfig) {
            setButtonsState(true, 'Google Sign-In não configurado no servidor.');
            return;
        }

        if (!window.firebase?.auth) {
            setButtonsState(true, 'Carregando autenticação Google...');
            try { await ensureFirebaseSdk(); }
            catch (error) { setButtonsState(true, 'Biblioteca do Firebase não carregada.'); return; }
            if (!document.querySelector('[data-google-auth-button]')) return;
            return initializeGoogleAuth();
        }

        retryCount = 0;
        clearTimeout(retryTimer);

        if (!firebase.apps.length) {
            firebase.initializeApp(firebaseConfig);
        }

        const auth = firebase.auth();
        const provider = new firebase.auth.GoogleAuthProvider();
        provider.setCustomParameters({ prompt: 'select_account' });

        buttons.forEach((button) => {
            if (button.dataset.googleBound === 'true') return;
            button.dataset.googleBound = 'true';

            button.addEventListener('click', async function (event) {
                event.preventDefault();

                const originalLabel = button.innerHTML;
                button.disabled = true;
                button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Conectando...';

                try {
                    const result = await auth.signInWithPopup(provider);
                    const idToken = await result.user.getIdToken(true);
                    const backendResponse = await authenticateWithBackend(idToken);

                    if (backendResponse.redirect_url) {
                        window.location.href = backendResponse.redirect_url;
                        return;
                    }

                    window.location.href = '/';
                } catch (error) {
                    console.error('[GOOGLE-AUTH] Erro:', error);
                    showError(error.message || 'Não foi possível entrar com Google.');
                    button.disabled = false;
                    button.innerHTML = originalLabel;
                }
            });
        });

        // Libera botão caso tenha sido desabilitado durante tentativas de retry
        setButtonsState(false);
    }

    function bootGoogleAuth() {
        clearTimeout(retryTimer);
        retryCount = 0;
        initializeGoogleAuth();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bootGoogleAuth);
    } else {
        bootGoogleAuth();
    }

    // Reexecutar após carregamento dinâmico de páginas (dynamic-loading.js)
    document.addEventListener('pageLoaded', () => {
        setTimeout(bootGoogleAuth, 60);
    });
})();
