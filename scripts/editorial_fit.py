"""Apply the PSTA editorial decisions before publication or distribution.

An editor weighs the evidence. The code requires a recorded decision and
prevents imports, backfills or retitling from reviving withdrawn sources.
"""
from functools import lru_cache
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

EDITORIAL = Path(__file__).resolve().parents[1] / 'editorial'


@lru_cache(None)
def read(name):
    return json.loads((EDITORIAL / name).read_text(encoding='utf-8'))


def normal(value):
    return ' '.join(unquote(unescape(value)).casefold().split())


def fingerprint(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def news_key(path, meta, body):
    return fingerprint(path.name, meta.get('title'), meta.get('primary_link', ''),
                       meta.get('summary'), body.strip())


def resource_key(item):
    return fingerprint(item['id'], item['url'])


@lru_cache(None)
def withdrawn():
    data = read('psta-withdrawals.json')
    links, titles, ids = set(), set(), set()
    for row in data['withdrawn_news'] + data['withdrawn_resources']:
        titles.add(normal(row['title']))
        if 'id' in row:
            ids.add(row['id'])
            links.add('/community/practice/resources/' + row['id'])
        if 'slug' in row:
            links.add('/news/' + row['slug'])
            titles.add(normal(row['source_title']))
        for url in [row['url'], *row.get('aliases', [])]:
            p = urlsplit(normal(url))
            links.add(p.hostname.removeprefix('www.') + p.path.rstrip('/'))
            if p.hostname == 'doi.org':
                links.add(p.path.lstrip('/'))
    return links, titles, ids


def check_source(title, *values, item_id=None):
    links, titles, ids = withdrawn()
    if item_id in ids or normal(title).rstrip(' .') in titles:
        raise ValueError('Withdrawn from the PSTA: ' + title)
    content = normal(' '.join(values))
    for key in links:
        if key in content and re.search(re.escape(key) + r'(?=$|[/\s?#)\]>"\',.])', content):
            raise ValueError('Withdrawn PSTA link: ' + key)


def check_reason(fields, label):
    decision, evidence = [normal(fields.get(k, '')) for k in ('service_decision', 'source_evidence')]
    for value in (decision, evidence):
        if (len(value.split()) < 5 or len(value) > 800 or
                re.match(r'^(?:tbd|todo|_no response_|n/a|unknown|none|placeholder)\b', value) or
                re.fullmatch(r'(?:this (?:paper |article |source )?is )?(?:useful|relevant|of interest) (?:for|to) .*', value)):
            raise ValueError(label + ': describe the service decision and specific source evidence. See docs/NEWS_AND_SOCIAL_PUBLISHING.md')
    if decision == evidence:
        raise ValueError(label + ': give separate evidence for the decision')


def check_news(path, meta, body):
    check_source(meta.get('title', ''), '/news/' + re.sub(r'^\d{4}-\d\d-\d\d-', '', path.stem),
                 meta.get('primary_link', ''), meta.get('social', ''), meta.get('summary', ''), body)
    if news_key(path, meta, body) not in read('psta-baseline.json')['news']:
        check_reason(meta, path.name)


def check_practice(records, questions):
    baseline = set(read('psta-baseline.json')['resources'])
    reviews = read('practice-reviews.json')
    for row in records:
        check_source(row['title'], row['url'], item_id=row['id'])
        for rel in row['relationships']:
            check_source(rel.get('title', ''), rel['target'], rel['evidence'])
        if resource_key(row) not in baseline:
            decision = reviews.get(row['id'], {})
            if decision.get('url') != row['url']:
                raise ValueError('Record service relevance in editorial/practice-reviews.json for ' + row['id'])
            check_reason(decision, row['id'])
    for q in questions:
        for citation in q['sources']:
            check_source(citation['title'], citation['url'])
