/**
 * Search Suggestions Functionality
 * Provides real-time search suggestions for categories and posts
 */

// Verificar se já foi carregado
if (typeof window.SearchSuggestions !== 'undefined') {
} else {

window.SearchSuggestions = class SearchSuggestions {
    constructor(inputSelector, suggestionsSelector) {
        this.input = document.querySelector(inputSelector);
        this.suggestionsContainer = suggestionsSelector ? document.querySelector(suggestionsSelector) : this.input?.parentElement?.querySelector('.search-suggestions-dropdown, .search-suggestions');

        if (!this.input) {
            return;
        }

        if (this.input.id === 'home-search-input' || this.input.dataset.searchSuggestionsSkip === 'true') {
            return;
        }

        if (this.input.dataset.sharedSuggestionsBound === 'true') return;
        this.input.dataset.sharedSuggestionsBound = 'true';
        this.createSuggestionsContainer();
        this.bindEvents();
        this.debounceTimer = null;
        this.queryVersion = 0;
        this.results = [];
        this.nextPage = 1;
        this.hasMore = false;
        this.loading = false;
    }

    createSuggestionsContainer() {
        if (!this.suggestionsContainer) {
            this.suggestionsContainer = document.createElement('div');
            this.suggestionsContainer.className = 'search-suggestions';

            // Garantir que o container pai tenha position relative
            let parent = this.input.parentNode;

            // Se o pai for .search-input-wrapper, use ele; senão, use o próprio input parent
            if (!parent.classList.contains('search-input-wrapper')) {
                // Criar wrapper se não existir
                const wrapper = document.createElement('div');
                wrapper.className = 'search-input-wrapper';
                wrapper.style.position = 'relative';
                wrapper.style.width = '100%';

                this.input.parentNode.insertBefore(wrapper, this.input);
                wrapper.appendChild(this.input);
                parent = wrapper;
            }

            parent.style.position = 'relative';
            parent.appendChild(this.suggestionsContainer);
        }
    }

    bindEvents() {
        this.input.addEventListener('input', (e) => {
            this.handleInput(e.target.value);
        });

        this.input.addEventListener('focus', (e) => {
            if (e.target.value.trim().length >= 1) {  // Mudado de 2 para 1
                this.handleInput(e.target.value);
            }
        });

        this.suggestionsContainer.addEventListener('scroll', () => {
            const box = this.suggestionsContainer;
            if (this.hasMore && box.scrollHeight - box.scrollTop - box.clientHeight < 80) {
                this.fetchSuggestions(this.input.value.trim(), true);
            }
        });
        this.suggestionsContainer.addEventListener('click', event => {
            if (event.target.closest('[data-suggestion-more]')) {
                event.preventDefault();
                this.fetchSuggestions(this.input.value.trim(), true);
            }
        });

        // Handle keyboard navigation
        this.input.addEventListener('keydown', (e) => {
            this.handleKeyNavigation(e);
        });

        // Hide suggestions when clicking outside
        const outside = (e) => {
            if (!this.input.isConnected) { document.removeEventListener('click', outside); this.hideSuggestions(); return; }
            if (!this.input.contains(e.target) && !this.suggestionsContainer.contains(e.target)) {
                this.hideSuggestions();
            }
        };
        document.addEventListener('click', outside);
    }

    handleInput(value) {
        const query = value.trim();
        this.queryVersion++;
        this.hasMore = false;
        this.loading = false;

        // Clear previous timer
        if (this.debounceTimer) {
            clearTimeout(this.debounceTimer);
        }

        if (query.length < 1) {  // Mudado para 1 para pesquisar desde a primeira letra
            this.hideSuggestions();
            return;
        }

        // Debounce the search request (reduzido para resposta mais rápida)
        this.debounceTimer = setTimeout(() => {
            this.fetchSuggestions(query);
        }, 200);  // Reduzido de 300 para 200ms
    }

    async fetchSuggestions(query, append = false) {
        if (!query || (append && (this.loading || !this.hasMore))) return;
        if (!append) {
            this.results = [];
            this.nextPage = 1;
            this.hasMore = false;
        }
        const version = ++this.queryVersion;
        const page = this.nextPage;
        this.loading = true;
        try {
            const response = await fetch(`/api/search/suggestions?q=${encodeURIComponent(query)}&page=${page}`);
            if (!response.ok) throw new Error('Failed to fetch suggestions');
            const payload = await response.json();
            if (!this.input.isConnected || version !== this.queryVersion || query !== this.input.value.trim()) return;
            this.results = this.results.concat(payload.items || []);
            this.nextPage = page + 1;
            this.hasMore = Boolean(payload.has_more);
            const scroll = append ? this.suggestionsContainer.scrollTop : 0;
            this.displaySuggestions(this.results);
            this.suggestionsContainer.scrollTop = scroll;
        } catch (error) {
            if (version !== this.queryVersion) return;
            console.error('Error fetching suggestions:', error);
            if (!append) this.hideSuggestions();
        } finally {
            if (version === this.queryVersion) this.loading = false;
        }
    }

    displaySuggestions(suggestions) {
        if (!suggestions || suggestions.length === 0) {
            this.hideSuggestions();
            return;
        }

        let html = '';
        suggestions.forEach((suggestion, index) => {
            const typeClass = suggestion.type === 'category' ? 'suggestion-category' : 'suggestion-post';
            const fileTypes = Array.isArray(suggestion.file_types)
                ? suggestion.file_types.filter(Boolean).join('/')
                : '';
            html += `
                <div class="suggestion-item ${typeClass}" data-index="${index}" data-url="${this.escapeHtml(suggestion.url)}">
                    ${this.renderSuggestionLeading(suggestion)}
                    <div class="suggestion-content">
                        <div class="suggestion-title">${this.highlightQuery(suggestion.title, this.input.value)}</div>
                        ${fileTypes ? `<span class="suggestion-file-types">${this.escapeHtml(fileTypes)}</span>` : ''}
                        <div class="suggestion-description">${this.escapeHtml(suggestion.description)}</div>
                    </div>
                    <div class="suggestion-type">
                        ${({category:'Categoria',post:'Post',board:'Placa',datasheet:'Datasheet'})[suggestion.type] || 'Post'}
                    </div>
                </div>
            `;
        });

        if (this.hasMore) html += '<button type="button" class="suggestion-load-more" data-suggestion-more>Carregar mais resultados</button>';
        this.suggestionsContainer.innerHTML = html;
        this.suggestionsContainer.style.display = 'block';

        // Bind click events to suggestions
        this.bindSuggestionEvents();
    }

    renderSuggestionLeading(suggestion) {
        if (suggestion.type === 'post' && suggestion.image_url) {
            return `
                <div class="suggestion-thumb">
                    <img src="${suggestion.image_url}" alt="${this.escapeHtml(suggestion.title)}" loading="lazy">
                </div>
            `;
        }

        return `
            <div class="suggestion-icon">
                <i class="${suggestion.icon}"></i>
            </div>
        `;
    }

    bindSuggestionEvents() {
        const items = this.suggestionsContainer.querySelectorAll('.suggestion-item');
        items.forEach(item => {
            item.addEventListener('click', (e) => {
                e.preventDefault();
                const url = item.dataset.url;
                if (url) {
                    window.location.href = url;
                }
            });

            item.addEventListener('mouseenter', () => {
                this.clearActiveItem();
                item.classList.add('active');
            });
        });
    }

    handleKeyNavigation(e) {
        const items = this.suggestionsContainer.querySelectorAll('.suggestion-item');
        if (items.length === 0) return;

        const activeItem = this.suggestionsContainer.querySelector('.suggestion-item.active');
        let currentIndex = activeItem ? parseInt(activeItem.dataset.index) : -1;

        switch (e.key) {
            case 'ArrowDown':
                e.preventDefault();
                currentIndex = Math.min(currentIndex + 1, items.length - 1);
                this.setActiveItem(currentIndex);
                break;

            case 'ArrowUp':
                e.preventDefault();
                currentIndex = Math.max(currentIndex - 1, 0);
                this.setActiveItem(currentIndex);
                break;

            case 'Enter':
                e.preventDefault();
                if (activeItem) {
                    const url = activeItem.dataset.url;
                    if (url) {
                        window.location.href = url;
                    }
                } else {
                    // Submit the form normally
                    this.input.closest('form').requestSubmit();
                }
                break;

            case 'Escape':
                this.hideSuggestions();
                if (this.input.closest('dialog[open]')) this.input.closest('dialog[open]').close();
                else this.input.blur();
                break;
        }
    }

    setActiveItem(index) {
        this.clearActiveItem();
        const items = this.suggestionsContainer.querySelectorAll('.suggestion-item');
        if (items[index]) {
            items[index].classList.add('active');
            items[index].scrollIntoView({block:'nearest'});
        }
    }

    clearActiveItem() {
        const activeItem = this.suggestionsContainer.querySelector('.suggestion-item.active');
        if (activeItem) {
            activeItem.classList.remove('active');
        }
    }

    highlightQuery(text, query) {
        if (!query) return this.escapeHtml(text);

        const regex = new RegExp(`(${query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
        return String(text || '').split(regex).map((part, index) => index % 2 ? '<mark>' + this.escapeHtml(part) + '</mark>' : this.escapeHtml(part)).join('');
    }

    escapeHtml(value) {
        return String(value || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    hideSuggestions() {
        this.queryVersion++;
        clearTimeout(this.debounceTimer);
        this.hasMore = false;
        this.loading = false;
        this.suggestionsContainer.style.display = 'none';
        this.suggestionsContainer.innerHTML = '';
    }
};

} // Fim da verificação de carregamento

// Initialize search suggestions when DOM is loaded
function initializeSearchSuggestions() {
    if (typeof window.SearchSuggestions === 'undefined') {
        return;
    }

        const homeSearchInput = document.getElementById('home-search-input');
        if (homeSearchInput) {
            homeSearchInput.setAttribute('data-search-suggestions-skip', 'true');
            homeSearchInput.setAttribute('data-suggestions-initialized', 'true');
            return;
        }

        // Initialize for hero search bar
        const heroInput = document.querySelector('.hero .search-bar input[name="q"]:not(#home-search-input)');

        if (heroInput) {
            const input = heroInput;
            if (!input.hasAttribute('data-suggestions-initialized')) {
                new window.SearchSuggestions(`#${input.id || 'home-search-input'}`);
                input.setAttribute('data-suggestions-initialized', 'true');
            }
        }

        // Initialize for any other search inputs
        const otherSearchInputs = document.querySelectorAll('input[name="q"]:not([data-suggestions-initialized]):not(#home-search-input)');
        otherSearchInputs.forEach(input => {
            if (input.id) {
                new window.SearchSuggestions(`#${input.id}`, input.id === "search-input-results" ? "#search-suggestions-results" : null);
                input.setAttribute('data-suggestions-initialized', 'true');
            }
        });

}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeSearchSuggestions);
} else {
    initializeSearchSuggestions();
}

document.addEventListener('pageLoaded', initializeSearchSuggestions);
window.initializeSearchSuggestions = initializeSearchSuggestions;
