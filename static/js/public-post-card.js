/* Shared DOM renderer for public cards returned by catalogue APIs. */
(() => {
    'use strict';
    if (window.MdiPostCard) return;
    function createElement(tagName) {
        return document.createElement(tagName);
    }

    // Mesma regra de html_to_card_text no servidor: blocos e <br> viram espaço,
    // para não juntar palavras ("InformaçõesRT8206").
    const BLOCK_TAG = /<\s*(?:br|hr|\/?\s*(?:p|div|li|ul|ol|h[1-6]|tr|td|th|dd|dt|dl|table|blockquote|pre|section|article|header|footer))\b[^>]*>/gi;
    function stripHtml(html) {
        const temp = createElement('div');
        temp.innerHTML = String(html || '').replace(BLOCK_TAG, ' $& ');
        return (temp.textContent || temp.innerText || '').replace(/\s+/g, ' ').trim();
    }

    function buildPostCard(post, isAuthenticated, mode = 'home') {
        const card = createElement('div');
        card.className = 'post-card';
        card.dataset.postCardId = post.id;

        const imageWrapper = createElement('div');
        imageWrapper.className = 'post-image';
        const image = createElement('img');
        image.src = post.thumbnail_url || post.image_url;
        image.loading = 'lazy';
        image.decoding = 'async';
        image.width = 640;
        image.height = 360;
        image.alt = 'Miniatura de ' + post.title;
        if (mode === 'all' && post.has_image === false) {
            const placeholder = createElement('div');
            placeholder.className = 'post-card-image-placeholder';
            placeholder.innerHTML = '<i class="fas fa-file-alt" aria-hidden="true"></i>';
            imageWrapper.appendChild(placeholder);
        } else imageWrapper.appendChild(image);
        card.appendChild(imageWrapper);

        const categoryBar = createElement('div');
        categoryBar.className = 'post-category';
        const categoryIcon = createElement('i');
        categoryIcon.className = post.category_icon;
        const categoryLabel = createElement('span');
        categoryLabel.textContent = post.category_name || post.category_str;
        categoryBar.appendChild(categoryIcon);
        categoryBar.appendChild(categoryLabel);

        const downloadFiles = post.download_files || [];
        if (downloadFiles.length) {
            const badge = createElement('span');
            badge.className = 'download-types-badge';
            badge.textContent = downloadFiles.map(function (file) {
                return file.type;
            }).join('/');
            categoryBar.appendChild(badge);
        }
        card.appendChild(categoryBar);

        const content = createElement('div');
        content.className = 'post-content';

        const title = createElement('h3');
        const titleLink = createElement('a');
        titleLink.href = post.post_url;
        titleLink.className = 'post-card-title-link';
        titleLink.textContent = post.title;
        title.appendChild(titleLink);
        content.appendChild(title);
        if (post.board_code) {
            const board = createElement('div'); board.className = 'post-board-code';
            board.innerHTML = '<i class="fas fa-microchip" aria-hidden="true"></i> ';
            board.append(document.createTextNode(post.board_code)); content.appendChild(board);
        }
        if (post.is_verified_file) {
            const verified = createElement('span'); verified.className = 'verified-resource-badge';
            verified.innerHTML = '<i class="fas fa-check-circle" aria-hidden="true"></i> Arquivo verificado'; content.appendChild(verified);
        }

        const meta = createElement('div');
        meta.className = 'post-meta';
        const date = createElement('span');
        date.innerHTML = '<i class="far fa-calendar-alt"></i> ';
        date.append(document.createTextNode(post.date_posted || ''));
        const views = createElement('span');
        views.innerHTML = '<i class="far fa-eye"></i> ';
        views.append(document.createTextNode(String(post.views || 0)));
        meta.appendChild(date);
        meta.appendChild(views);
        content.appendChild(meta);

        const descriptionSection = createElement('div');
        descriptionSection.className = 'post-description-section';
        const descriptionTitle = createElement('div');
        descriptionTitle.className = 'post-description-title';
        descriptionTitle.textContent = 'Descrição';
        const descriptionText = createElement('div');
        descriptionText.className = 'post-description-text';
        descriptionText.textContent = (post.card_descriptions || {})[mode] ?? stripHtml(post.content);
        descriptionSection.appendChild(descriptionTitle);
        descriptionSection.appendChild(descriptionText);
        content.appendChild(descriptionSection);

        const buttons = createElement('div');
        buttons.className = 'post-card-actions';

        if (post.download_link) {
            if (downloadFiles.length > 1) {
                const downloadButton = createElement('button');
                downloadButton.type = 'button';
                downloadButton.className = 'btn btn-download download-btn multi-download-trigger';
                downloadButton.dataset.postId = post.id;
                downloadButton.dataset.postTitle = post.title;
                downloadButton.dataset.downloadFiles = JSON.stringify(downloadFiles);
                downloadButton.innerHTML = '<i class="fas fa-download"></i> Download';
                buttons.appendChild(downloadButton);
            } else {
                const downloadLink = createElement('a');
                downloadLink.href = post.download_link;
                downloadLink.className = 'btn btn-download download-btn';
                downloadLink.dataset.action = 'download';
                if (post.datasheet_access === 'page') {
                    // Datasheet sem PDF direto: abre a página oficial em outra aba.
                    downloadLink.target = '_blank';
                    downloadLink.rel = 'noopener';
                    downloadLink.title = 'Abre a página oficial do datasheet em outra aba';
                    downloadLink.innerHTML = '<i class="fas fa-external-link-alt"></i> Abrir';
                } else {
                    downloadLink.innerHTML = '<i class="fas fa-download"></i> Download';
                }
                buttons.appendChild(downloadLink);
                if (post.datasheet_pdf) {
                    // Datasheet com PDF: abre na janela flutuante do site.
                    const openLink = createElement('a');
                    openLink.href = post.datasheet_pdf.page;
                    openLink.className = 'btn btn-open-pdf download-btn';
                    openLink.dataset.action = 'download';
                    openLink.dataset.pdfViewer = 'true';
                    openLink.dataset.pdfSrc = post.datasheet_pdf.src;
                    openLink.dataset.pdfTitle = post.title;
                    openLink.dataset.pdfDownload = post.download_link;
                    openLink.dataset.pdfSource = post.datasheet_pdf.source_url || '';
                    openLink.dataset.pdfSourceHost = post.datasheet_pdf.source_host || '';
                    openLink.title = 'Abrir o PDF numa janela do site';
                    openLink.innerHTML = '<i class="fas fa-book-open"></i> Abrir';
                    buttons.classList.add('has-pdf-actions');
                    buttons.appendChild(openLink);
                }
            }
        }

        const detailLink = createElement('a');
        detailLink.href = post.post_url;
        detailLink.className = 'btn post-card-details';
        detailLink.innerHTML = '<i class="fas fa-eye"></i> Ver Detalhes';
        buttons.appendChild(detailLink);

        if (isAuthenticated) {
            const favoriteButton = createElement('button');
            favoriteButton.type = 'button';
            favoriteButton.dataset.postId = post.id;
            favoriteButton.setAttribute('onclick', 'toggleFavorite(' + post.id + ')');
            favoriteButton.className = 'favorite-btn-card' + (post.is_favorited ? ' favorited' : '');
            favoriteButton.title = post.is_favorited ? 'Remover dos favoritos' : 'Adicionar aos favoritos';
            favoriteButton.innerHTML = '<i class="' + (post.is_favorited ? 'fas' : 'far') + ' fa-star"></i>';
            buttons.appendChild(favoriteButton);
        }

        content.appendChild(buttons);
        card.appendChild(content);

        return card;
    }

    window.MdiPostCard = Object.freeze({ build: buildPostCard });
})();
