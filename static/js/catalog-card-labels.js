/* Only animate labels that do not fit their actual card width. */
(() => {
    if (window.catalogCardLabelsReady) return;
    window.catalogCardLabelsReady = true;
    const selector = '.post-card .download-types-badge';
    const observed = new WeakSet();
    const measure = badge => {
        const track = badge.querySelector('.file-types-track');
        if (!track) return;
        const label = track.firstElementChild;
        const overflow = label.scrollWidth > badge.clientWidth - 16;
        if (badge.dataset.overflow !== String(overflow)) badge.dataset.overflow = String(overflow);
        track.lastElementChild.hidden = !overflow;
        badge.style.setProperty('--file-types-duration', Math.max(8, label.scrollWidth / 28) + 's');
    };
    const resize = new ResizeObserver(entries => entries.forEach(entry => measure(entry.target)));
    function setup(root) {
        const badges = root.matches?.(selector) ? [root] : root.querySelectorAll?.(selector) || [];
        for (const badge of badges) {
            if (observed.has(badge)) continue;
            observed.add(badge);
            const label = badge.title || badge.textContent.trim();
            if (!label) continue;
            badge.title = label;
            const track = document.createElement('span');
            track.className = 'file-types-track';
            const first = document.createElement('span');
            first.textContent = label;
            const copy = first.cloneNode(true);
            copy.setAttribute('aria-hidden', 'true');
            copy.hidden = true;
            track.append(first, copy);
            badge.replaceChildren(track);
            resize.observe(badge);
            measure(badge);
        }
    }
    const observer = new MutationObserver(records => {
        for (const record of records) {
            for (const node of record.removedNodes) if (node.nodeType === 1) {
                if (node.matches(selector) && !node.isConnected) { resize.unobserve(node); observed.delete(node); }
                node.querySelectorAll(selector).forEach(el => { if (!el.isConnected) { resize.unobserve(el); observed.delete(el); } });
            }
            for (const node of record.addedNodes) if (node.nodeType === 1) setup(node);
        }
    });
    function init() { setup(document); observer.observe(document.body, {childList:true, subtree:true}); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once:true}); else init();
})();
