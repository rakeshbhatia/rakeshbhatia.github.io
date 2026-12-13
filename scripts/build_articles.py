#!/usr/bin/env python3
"""Generate static article HTML from Markdown without changing existing URLs.

Usage: python3 scripts/build_articles.py --slug my-article
       python3 scripts/build_articles.py --all     # ONLY after visual validation
"""
from __future__ import annotations

import argparse
import html
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

import markdown
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / 'content' / 'writing'
TEMPLATE = (ROOT / 'templates' / 'article.html').read_text(encoding='utf-8')
INDEX = ROOT / 'writing' / 'index.html'


def parse_source(path):
    raw = path.read_text(encoding='utf-8')
    if not raw.startswith('---\n'):
        raise ValueError(f'Missing YAML frontmatter: {path}')
    _, header, body = raw.split('---\n', 2)
    meta = yaml.safe_load(header)
    for key in ('title', 'description', 'date', 'slug', 'deck', 'tags', 'minutes'):
        if key not in meta:
            raise ValueError(f'{path}: required frontmatter key missing: {key}')
    return meta, body


def render(path):
    meta, body = parse_source(path)
    slug = str(meta['slug'])
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError(f'Unsafe slug: {slug}')
    if isinstance(meta['date'], date):
        publication_date = meta['date']
    else:
        publication_date = date.fromisoformat(str(meta['date']))
    tags = meta['tags']
    if not isinstance(tags, list):
        raise ValueError(f'{path}: tags must be a YAML list')
    body_html = markdown.markdown(body, extensions=['extra', 'sane_lists'])
    # The optional first Markdown H1 is the article title; the template renders it.
    body_html = re.sub(r'^\s*<h1>.*?</h1>\s*', '', body_html, count=1, flags=re.S)
    values = {
        'PAGE_TITLE': html.escape(str(meta['title'])),
        'DESCRIPTION': html.escape(str(meta['description']), quote=True),
        'CANONICAL': f'https://rakeshbhatia.github.io/writing/{slug}/',
        'DATE_ISO': publication_date.isoformat(),
        'DATE_HUMAN': f'{publication_date:%B} {publication_date.day}, {publication_date.year}',
        'READ_MINUTES': str(int(meta['minutes'])),
        'TYPE': html.escape(str(meta.get('type', 'Technical Note'))),
        'DECK': html.escape(str(meta['deck'])),
        'TAGS': ' · '.join(html.escape(str(x)) for x in tags),
        'BODY': body_html,
        'CTA_TITLE': html.escape(str(meta.get('cta_title', 'Building dependable data systems?'))),
        'CTA_BODY': html.escape(str(meta.get('cta_body', 'I work on practical backend and ML systems with an emphasis on reliability, correctness, and clear engineering tradeoffs.'))),
        'CTA_URL': 'mailto:rakeshbhatia22@proton.me?subject=' + quote(str(meta.get('cta_subject', 'Engineering Project'))),
    }
    output = TEMPLATE
    for name, value in values.items():
        output = output.replace('{{' + name + '}}', value)
    # Optional article-specific social preview.
    social_image = meta.get('social_image')
    if social_image:
        image_path = str(social_image)
        if not re.fullmatch(r'/assets/social-preview/[a-z0-9-]+\.png', image_path):
            raise ValueError(f'Invalid social_image path: {image_path}')
        if not (ROOT / image_path.lstrip('/')).is_file():
            raise ValueError(f'Missing social_image: {image_path}')
        image_url = html.escape('https://rakeshbhatia.github.io' + image_path, quote=True)
        old_card = '<meta name="twitter:card" content="summary" />'
        if output.count(old_card) != 1:
            raise ValueError('Expected exactly one summary card in template')
        output = output.replace(old_card, '\n'.join([
            f'<meta property="og:image" content="{image_url}" />',
            '<meta property="og:image:type" content="image/png" />',
            '<meta name="twitter:card" content="summary_large_image" />',
            f'<meta name="twitter:image" content="{image_url}" />',
        ]), 1)
    if re.search(r'{{[A-Z_]+}}', output):
        raise RuntimeError('Unresolved article template token')
    target = ROOT / 'writing' / slug / 'index.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output.rstrip('\n') + '\n', encoding='utf-8')
    return meta, slug


def index_card(meta, slug):
    d = meta['date'] if isinstance(meta['date'], date) else date.fromisoformat(str(meta['date']))
    e = html.escape
    date_str = f'{d:%B} {d.day}, {d.year}'
    return f'''          <article class="writing-card">
            <div class="article-meta">{e(str(meta.get('type', 'Technical Note')))} · {date_str} · {int(meta['minutes'])} min read</div>
            <h2><a href="{slug}/">{e(str(meta['title']))}</a></h2>
            <p>{e(str(meta['description']))}</p>
            <div class="tags">{' · '.join(e(str(tag)) for tag in meta['tags'])}</div>
            <a class="text-link" href="{slug}/">Read article →</a>
          </article>'''


def insert_into_index(meta, slug):
    original = INDEX.read_text(encoding='utf-8')
    card = index_card(meta, slug)

    # Replace an existing article card when metadata changes.
    pattern = r'          <article class="writing-card">.*?</article>'
    for match in re.finditer(pattern, original, flags=re.S):
        if f'href="{slug}/"' in match.group():
            updated = original[:match.start()] + card + original[match.end():]
            if updated != original:
                INDEX.write_text(updated, encoding='utf-8')
                return True
            return False

    # Otherwise prepend the new article.
    anchor = '<div class="writing-list">'
    if original.count(anchor) != 1:
        raise ValueError('Expected exactly one writing-list element')

    updated = original.replace(anchor, anchor + '\n' + card + '\n', 1)
    INDEX.write_text(updated, encoding='utf-8')
    return True


def update_homepage_feature():
    """Feature the newest Markdown article on the homepage."""
    articles = [parse_source(path)[0] for path in CONTENT.glob('*.md')]
    if not articles:
        raise ValueError('No Markdown articles found')

    def publication_date(meta):
        value = meta['date']
        return value if isinstance(value, date) else date.fromisoformat(str(value))

    latest = max(articles, key=lambda meta: (publication_date(meta), str(meta['slug'])))
    published = publication_date(latest)
    slug = str(latest['slug'])
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError(f'Unsafe slug: {slug}')

    feature = (
        '          <article class="writing-feature">\n'
        f'            <div class="writing-meta">{html.escape(str(latest.get("type", "Technical Note")))}'
        f' · {published:%B} {published.day}, {published.year}'
        f' · {int(latest["minutes"])} min read</div>\n'
        f'            <h2><a href="/writing/{slug}/">{html.escape(str(latest["title"]))}</a></h2>\n'
        f'            <p>{html.escape(str(latest["description"]))}</p>\n'
        f'            <a class="writing-link" href="/writing/{slug}/">Read article →</a>\n'
        '          </article>'
    )
    homepage = ROOT / 'index.html'
    original = homepage.read_text(encoding='utf-8')
    section = re.search(r'<section id="writing">.*?</section>', original, re.S)
    if section is None:
        raise ValueError('Homepage Writing section not found')
    matches = list(re.finditer(r'<article class="writing-feature">.*?</article>', section.group(), re.S))
    if len(matches) != 1:
        raise ValueError('Expected exactly one homepage Writing feature')

    match = matches[0]
    replacement = section.group()[:match.start()] + feature + section.group()[match.end():]
    updated = original[:section.start()] + replacement + original[section.end():]
    if updated != original:
        homepage.write_text(updated, encoding='utf-8')
        return True
    return False


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--slug')
    g.add_argument('--all', action='store_true')
    args = p.parse_args()
    paths = sorted(CONTENT.glob('*.md'))
    if args.slug:
        paths = [p for p in paths if p.stem == args.slug or p.stem.replace('isnt', 'isnt') == args.slug]
        # Some historical filename stems are not URL slugs: read frontmatter instead.
        if not paths:
            paths = [p for p in CONTENT.glob('*.md') if parse_source(p)[0].get('slug') == args.slug]
    if not paths:
        raise SystemExit('No matching Markdown source')
    for path in paths:
        meta, slug = render(path)
        new_card = insert_into_index(meta, slug)
        print(f'Generated writing/{slug}/index.html from {path.name}; index updated={new_card}')
    print(f'Homepage feature updated={update_homepage_feature()}')


if __name__ == '__main__':
    main()
