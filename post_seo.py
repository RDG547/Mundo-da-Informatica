"""Deterministic, read-only metadata for technical catalog posts."""
import re
from html.parser import HTMLParser


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1
        elif not self.skip and tag in ('p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'td'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in ('p', 'div', 'li', 'h1', 'h2', 'h3', 'td'):
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(value):
    parser = _Text()
    parser.feed(str(value or ''))
    return ' '.join(''.join(parser.parts).split())


def shorten(value, limit=157):
    if len(value) <= limit:
        return value
    prefix = value[:limit - 3].rstrip()
    if len(value) > len(prefix) and value[len(prefix)] != ' ' and ' ' in prefix:
        candidate = prefix.rsplit(' ', 1)[0]
        if len(candidate) >= limit * 0.70:
            prefix = candidate
    return prefix.rstrip(' ,;:-') + '...'


def post_seo(post, site_name='Mundo da Informática'):
    def val(key):
        return plain(getattr(post, key, None))

    category = val('category_str') or plain(getattr(getattr(post, 'category_rel', None), 'name', ''))
    kind = val('file_type')
    if not kind or kind.casefold() in ('outros', 'outro'):
        kind = category or 'Recurso técnico'
    title = val('seo_title') or val('title') or kind
    model, board = val('model'), val('board_code')
    manufacturer = val('manufacturer') or val('brand')
    if kind.casefold() not in title.casefold():
        title = kind + ' ' + title
    # Keep the actual title, including chip/revision identifiers already present.
    for identifier in (manufacturer, model, board):
        if identifier and identifier.casefold() not in title.casefold():
            title += ' — ' + identifier
    if site_name and site_name.casefold() not in title.casefold() and len(title) + len(site_name) + 3 <= 60:
        title += ' | ' + site_name

    identity = model or val('title')
    if manufacturer and manufacturer.casefold() not in identity.casefold():
        identity = manufacturer + ' ' + identity
    summary = identity if kind.casefold() in identity.casefold() else kind + ' para ' + identity
    if board and board.casefold() not in summary.casefold():
        summary += ', placa ' + board
    revision = val('board_revision')
    if revision and revision.casefold() not in summary.casefold():
        summary += ', revisão ' + revision
    extension = val('file_extension')
    if extension and extension.casefold() not in summary.casefold():
        summary += ' (' + extension + ')'
    body = val('content')
    compatibility = val('compatibility')
    notes = val('technical_notes')
    details = compatibility or body or notes
    if not details or details.casefold() in summary.casefold():
        details = 'Consulte os detalhes técnicos e arquivos disponíveis.'
    description = val('seo_description') or (summary.rstrip('.') + '. ' + details)
    return {'title': title, 'description': shorten(description), 'description_full': description,
            'title_auto': not bool(val('seo_title')), 'description_auto': not bool(val('seo_description'))}


def audit_posts(posts, site_name='Mundo da Informática'):
    rows = []
    titles, descriptions = {}, {}
    for post in posts:
        meta = post_seo(post, site_name)
        row = {'id': post.id, 'title': post.title, 'meta': meta, 'issues': []}
        rows.append(row)
        for value, index in ((meta['title'], titles), (meta['description'], descriptions)):
            index.setdefault(value.casefold(), []).append(row)
        if len(meta['description']) < 70:
            row['issues'].append('Descrição curta')
        if len(plain(post.content)) < 80:
            row['issues'].append('Conteúdo técnico curto')
        if not plain(post.model) and not plain(post.board_code):
            row['issues'].append('Modelo/código não estruturado')
        if not plain(post.file_type):
            row['issues'].append('Tipo de arquivo não estruturado')
    for index, label in ((titles, 'Título SEO duplicado'), (descriptions, 'Descrição SEO duplicada')):
        for group in index.values():
            if len(group) > 1:
                for row in group:
                    row['issues'].append(label)
    return rows
