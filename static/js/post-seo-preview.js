/* Server-generated SEO preview for both admin post forms. */
(function () {
    if (window.PostSeoPreview) return;
    const states = new WeakMap();
    const forms = '#addPostForm, #editPostForm';
    function schedule(form) {
        if (!form || !form.querySelector('.step-content.active[data-step="3"]')) return;
        const state = states.get(form) || {seq: 0};
        states.set(form, state);
        clearTimeout(state.timer);
        if (state.controller) state.controller.abort();
        const seq = ++state.seq;
        const editing = form.id === 'editPostForm';
        const ids = editing
            ? ['editSeoPreviewTitle','editSeoPreviewDesc','editSeoPreviewUrl','editSeoStatus']
            : ['createSeoTitle','createSeoDesc','createSeoUrl','createSeoStatus'];
        const [title, desc, url, status] = ids.map(id => document.getElementById(id));
        if (!title || !desc || !url || !status) return;
        status.textContent = 'Atualizando prévia…';
        state.timer = setTimeout(async () => {
            if (!form.isConnected || !form.querySelector('.step-content.active[data-step="3"]')) return;
            const data = new FormData(form);
            const editor = document.getElementById(editing ? 'editPostContentEditor' : 'postContentEditor');
            if (editor) data.set('content', editor.innerHTML);
            // Mirror the wizard's download summary before the actual save.
            const entries = form.querySelectorAll('.download-entry');
            const files = Array.from(entries).map(entry => ({
                type: entry.querySelector('select')?.value || 'Outros',
                url: entry.querySelector('input[type="url"]')?.value.trim() || '',
                format: entry.querySelector('.download-format-input')?.value.trim() || ''
            })).filter(item => item.url);
            if (entries.length) data.set('download_files', JSON.stringify(files));
            // The preview requires only text, never uploaded files.
            for (const [key, value] of Array.from(data.entries())) {
                if (value instanceof File) data.delete(key);
            }
            state.controller = new AbortController();
            try {
                const token = document.querySelector('meta[name="csrf-token"]')?.content || data.get('csrf_token') || '';
                const response = await fetch('/admin/posts/seo-preview', {
                    method: 'POST', body: data, signal: state.controller.signal,
                    headers: {'X-CSRFToken': token, 'Accept': 'application/json'}
                });
                if (!response.ok) throw new Error('Preview unavailable');
                const result = await response.json();
                if (seq !== state.seq || !form.isConnected) return;
                title.textContent = result.title;
                desc.textContent = result.description;
                url.textContent = result.url;
                status.textContent = (result.title_auto ? 'Título automático' : 'Título personalizado') + ' · ' +
                    (result.description_auto ? 'Descrição automática' : 'Descrição personalizada');
            } catch (error) {
                if (error.name === 'AbortError' || seq !== state.seq) return;
                status.textContent = 'Não foi possível atualizar a prévia. Os metadados serão gerados ao publicar.';
            }
        }, 650);
    }
    window.PostSeoPreview = {schedule};
    for (const event of ['input','change']) {
        document.addEventListener(event, e => schedule(e.target.closest?.(forms)));
    }
    // Observe only changes to active step, including programmatic wizard navigation.
    const seen = new WeakSet();
    function init() {
        document.querySelectorAll(forms).forEach(form => {
            if (seen.has(form)) return;
            seen.add(form);
            const step = form.querySelector('.step-content[data-step="3"]');
            if (step) new MutationObserver(() => schedule(form)).observe(step, {attributes:true, attributeFilter:['class']});
            schedule(form);
        });
    }
    document.addEventListener('DOMContentLoaded', init);
    document.addEventListener('adminPageLoaded', init);
    init();
})();
