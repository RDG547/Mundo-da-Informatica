// ==========================================
// LOAD MORE POSTS
// ==========================================

(function () {
    if (window.PostsLoadMore && typeof window.PostsLoadMore.initAll === 'function') {
        window.PostsLoadMore.initAll();
        return;
    }

    function buildPostCard(post, isAuthenticated, mode = 'home') {
        const card = window.MdiPostCard.build(post, isAuthenticated, mode);
        card.style.opacity = '0';
        card.style.transform = 'translateY(20px)';
        return card;
    }

    function buildEndpoint(baseEndpoint, page) {
        const url = new URL(baseEndpoint, window.location.origin);
        url.searchParams.set('page', String(page));
        return url.toString();
    }

    function initGrid(grid) {
        if (!grid || grid.dataset.loadMoreInitialized === 'true') {
            return;
        }

        const button = document.getElementById('load-more-btn');
        const wrapper = document.getElementById('load-more-wrapper');
        const endpoint = grid.dataset.loadMoreEndpoint;

        if (!button || !wrapper || !endpoint) {
            return;
        }

        grid.dataset.loadMoreInitialized = 'true';

        let nextPage = Number.parseInt(grid.dataset.nextPage, 10) || 2;
        let hasNext = grid.dataset.hasNext === 'true';
        let isLoading = false;

        button.addEventListener('click', function () {
            if (isLoading || !hasNext) {
                return;
            }

            isLoading = true;
            button.disabled = true;
            button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Carregando...';

            fetch(buildEndpoint(endpoint, nextPage))
                .then(function (response) {
                    if (!response.ok) {
                        throw new Error('HTTP ' + response.status);
                    }
                    return response.json();
                })
                .then(function (data) {
                    if (!data.success) {
                        throw new Error('API error');
                    }

                    const appendedCards = [];
                    data.posts.forEach(function (post) {
                        // Categoria e /posts usam o mesmo card da página inicial.
                        const card = buildPostCard(post, data.is_authenticated, 'home');
                        grid.appendChild(card);
                        appendedCards.push(card);
                    });

                    appendedCards.forEach(function (card, index) {
                        setTimeout(function () {
                            card.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
                            card.style.opacity = '1';
                            card.style.transform = 'translateY(0)';
                        }, index * 60);
                    });

                    hasNext = Boolean(data.has_next);
                    nextPage = data.next_page || (nextPage + 1);
                    grid.dataset.nextPage = String(nextPage);
                    grid.dataset.hasNext = hasNext ? 'true' : 'false';

                    if (hasNext) {
                        button.disabled = false;
                        button.innerHTML = '<i class="fas fa-plus-circle"></i> Carregar Mais';
                    } else {
                        wrapper.style.display = 'none';
                    }

                    if (typeof window.setupDownloadButtons === 'function') {
                        window.setupDownloadButtons();
                    }

                    isLoading = false;
                })
                .catch(function (error) {
                    console.error('Erro ao carregar mais posts:', error);
                    button.disabled = false;
                    button.innerHTML = '<i class="fas fa-plus-circle"></i> Carregar Mais';
                    isLoading = false;
                });
        });
    }

    function initAll() {
        document.querySelectorAll('[data-load-more-endpoint]').forEach(initGrid);
    }

    window.PostsLoadMore = {
        buildPostCard: buildPostCard,
        initAll: initAll
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initAll);
    } else {
        initAll();
    }

    document.addEventListener('contentLoaded', initAll);
    document.addEventListener('pageLoaded', initAll);
})();
