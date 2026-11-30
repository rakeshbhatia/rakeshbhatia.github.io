#!/usr/bin/env python3
"""One-time source migration. Never modifies published HTML.

Existing content/writing/*.md bodies remain authoritative when present.
Missing Markdown files are reconstructed from their published HTML once.
Review reconstructed pages before enabling --all regeneration.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup
from markdownify import markdownify as to_markdown
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'content' / 'writing'
PUBLISHED = ROOT / 'writing'
# Legacy filename differs from its public URL slug.
SOURCE_ALIASES = {
    'semantic-similarity-event-identity': 'semantic-similarity-isnt-event-identity',
}


def meta_from_html(page, slug):
    soup = BeautifulSoup(page, 'html.parser')
    heading = soup.select_one('article.article-shell h1')
    deck = soup.select_one('article.article-shell .article-deck')
    description = soup.find('meta', attrs={'name': 'description'})
    dt = soup.select_one('article.article-shell time[datetime]')
    duration = soup.select_one('article.article-shell .article-meta')
    tags = soup.select_one('article.article-shell .tags')
    cta_h = soup.select_one('aside.article-cta h2')
    cta_p = soup.select_one('aside.article-cta p')
    cta_link = soup.select_one('aside.article-cta a.button')
    if not all((heading, dt, description, duration)):
        raise ValueError(f'Article HTML lacks required metadata: {slug}')
    minutes = re.search(r'(\d+)\s*min read', duration.get_text(' ', strip=True))
    return {
        'title': heading.get_text(' ', strip=True),
        'slug': slug,
        'description': str(description.get('content', '')),
        'deck': deck.get_text(' ', strip=True) if deck else str(description.get('content', '')),
        'date': str(dt.get('datetime')),
        'type': 'Technical Note',
        'minutes': int(minutes.group(1)) if minutes else 5,
        'tags': [t.strip() for t in tags.get_text(' ', strip=True).split('·')] if tags else [],
        'cta_title': cta_h.get_text(' ', strip=True) if cta_h else 'Building dependable data systems?',
        'cta_body': cta_p.get_text(' ', strip=True) if cta_p else 'I build practical engineering systems.',
        'cta_subject': 'Engineering Project',
    }, soup


def body_to_markdown(soup):
    body = soup.select_one('article.article-shell .article-body')
    if body is None:
        raise ValueError('Article body not found')
    # Protect bespoke visual components as valid raw HTML in Markdown.
    # They remain intact rather than being flattened by the converter.
    protected = {}
    for el in list(body.select('figure, .pipeline-figure, .signal-diagram, .domain-grid')):
        if el.find_parent(['figure']) is not None or (el.parent and any('pipeline-figure' in (parent.get('class') or []) for parent in el.parents)):
            continue
        token = f'ARTICLEVISUALBLOCK{len(protected)}PLACEHOLDER'
        protected[token] = '\n\n' + str(el) + '\n\n'
        el.replace_with(soup.new_string(token))
    text = to_markdown(str(body), heading_style='ATX', bullets='-', strong_em_symbol='*').strip()
    for token, visual in protected.items():
        text = text.replace(token, visual)
    return re.sub(r'\n{4,}', '\n\n\n', text).strip()


def main():
    SOURCE.mkdir(parents=True, exist_ok=True)
    count_new = count_existing = 0
    for folder in sorted(PUBLISHED.iterdir()):
        if not folder.is_dir() or not (folder / 'index.html').exists():
            continue
        slug = folder.name
        meta, soup = meta_from_html((folder/'index.html').read_text(encoding='utf-8'), slug)
        md_path = SOURCE / (SOURCE_ALIASES.get(slug, slug) + '.md')
        if md_path.exists():
            original = md_path.read_text(encoding='utf-8')
            if original.startswith('---\n'):
                _, old_header, body = original.split('---\n', 2)
                old = yaml.safe_load(old_header) or {}
                # Keep old custom fields, but ensure metadata that the renderer needs.
                meta = {**meta, **old}
                meta['slug'] = slug
            else:
                body = original
            count_existing += 1
        else:
            body = '# ' + meta['title'] + '\n\n' + body_to_markdown(soup) + '\n'
            count_new += 1
        header = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000).strip()
        md_path.write_text('---\n' + header + '\n---\n\n' + body.lstrip(), encoding='utf-8')
        print(f'{slug} -> {md_path.relative_to(ROOT)}')
    print(f'Prepared {count_existing} existing and {count_new} reconstructed Markdown sources. Published HTML unchanged.')


if __name__ == '__main__':
    main()
