#!/usr/bin/env python3
"""Check published feedback outcomes, including full SCOA downloads and news."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import quote, unquote
from urllib.error import HTTPError
from editorial_fit import read
from urllib.request import Request, urlopen

from build_news import load_items

REPO = Path(__file__).resolve().parents[1]


def run(base, site_dir=None):
    def fetch(path):
        if site_dir:
            target = (site_dir / unquote(path).lstrip('/')).resolve()
            if target.is_dir():
                target /= 'index.html'
            if site_dir not in target.parents:
                raise ValueError('Path outside the assembled site')
            return target.read_bytes()
        request = Request(base.rstrip('/') + quote(path, safe='/:@-._~'),
                          headers={'User-Agent': 'PSTA-public-feedback-acceptance/1.0'})
        with urlopen(request, timeout=40) as response:
            if response.status != 200:
                raise ValueError(f'HTTP {response.status}: {path}')
            return response.read()

    jobs = []
    for item in load_items(REPO / 'content/news'):
        path = '/news/' + item.slug + '/'
        jobs.append((path, item.title, item.primary_link))
    jobs += [('/tools/', 'Commissioning tools', '/tools/adult-social-care-options-appraisal/'),
             ('/tools/adult-social-care-options-appraisal/', 'Strategic Commissioning Options Appraisal (SCOA)', '/tools/commissioning-compass/reading/original-toolkit/'),
             ('/tools/commissioning-compass/reading/original-toolkit/', 'The original strategic commissioning options appraisal toolkit', '/assets/compass/reading/worksheets/'),
             ('/tools/commissioning-compass/reading/assessment-instructions/', 'Instructions for the system assessment', '')]

    def check_page(job):
        path, title, link = job
        text = fetch(path).decode('utf-8')
        match = re.search(r'<h1\b[^>]*>(.*?)</h1>', text, re.S | re.I)
        actual = html.unescape(re.sub(r'<[^>]+>', '', match[1])).strip() if match else ''
        # The existing reader pass changes dash typography on generated news.
        expected = title.replace('—', ', ').replace('–', '-') if path.startswith('/news/') else title
        if actual != expected:
            raise ValueError(f'{path}: expected H1 {title!r}, found {actual!r}')
        if link and html.escape(link, quote=True) not in text and link not in text:
            raise ValueError(f'{path}: expected source/toolkit link missing: {link}')
        return {'path': path, 'title': actual, 'status': 'pass'}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_page, jobs))
    # A successful build alone cannot show that stale pages have disappeared.
    withdrawals = read('psta-withdrawals.json')
    routes = ['/news/' + x['slug'] + '/' for x in withdrawals['withdrawn_news']]
    routes += ['/community/practice/resources/' + x['id'] + '/'
               for x in withdrawals['withdrawn_resources']]
    for index in ('/news/', '/news/feed.xml', '/sitemap.xml', '/community/practice/'):
        data = fetch(index).decode('utf-8')
        if any(path in data for path in routes):
            raise ValueError('Withdrawn route still listed in ' + index)
        results.append({'path': index, 'status': 'withdrawals absent'})

    def check_absent(path):
        try:
            fetch(path)
        except FileNotFoundError:
            if not site_dir:
                raise
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
        else:
            raise ValueError('Withdrawn page remains accessible: ' + path)
        return {'path': path, 'status': 'withdrawn'}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results.extend(pool.map(check_absent, routes))
    print(f'Confirmed {len(routes)} withdrawals and four public indexes', flush=True)
    teaching = json.loads((REPO / 'content/compass/reading/course-teaching-2026-11.json').read_text(encoding='utf-8'))
    downloads = [asset for asset in teaching['assets'] if asset['type'] in ('xlsx', 'pdf')]
    assert len(downloads) == 4
    landing = fetch('/tools/adult-social-care-options-appraisal/').decode('utf-8')
    for asset in downloads:
        if html.escape(asset['path'], quote=True) not in landing:
            raise ValueError('SCOA direct download missing: ' + asset['name'])
        data = fetch(asset['path'])
        if len(data) != asset['bytes'] or hashlib.sha256(data).hexdigest() != asset['sha256']:
            raise ValueError('SCOA download byte identity failed: ' + asset['name'])
        results.append({'path': asset['path'], 'sha256': asset['sha256'], 'bytes': len(data), 'status': 'pass'})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='https://www.publicservicetransformation.org')
    parser.add_argument('--site-dir', type=Path)
    parser.add_argument('--report', type=Path, default=Path('feedback-live-check.json'))
    parser.add_argument('--attempts', type=int, default=6)
    parser.add_argument('--delay', type=int, default=15)
    args = parser.parse_args()
    error = None
    for attempt in range(args.attempts):
        try:
            results = run(args.base, args.site_dir.resolve() if args.site_dir else None)
            args.report.write_text(json.dumps({'status': 'pass', 'scope': 'Published news, withdrawn news and practice routes, public indexes, full SCOA discovery and four byte-identical downloads', 'checks': results}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(f'Feedback acceptance passed: {len(results)} checks')
            return
        except Exception as exc:
            error = str(exc)
            print(f'Attempt {attempt + 1}: {error}', flush=True)
            if attempt + 1 < args.attempts:
                time.sleep(args.delay)
    args.report.write_text(json.dumps({'status': 'fail', 'error': error}, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(error)


if __name__ == '__main__':
    main()
