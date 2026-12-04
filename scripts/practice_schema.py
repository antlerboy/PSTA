"""Fail-closed public catalogue contract. No discovery or rights ledger fields."""
import datetime
import ipaddress
import json
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

FIELDS = {'id', 'title', 'url', 'author', 'organisation', 'published', 'type', 'summary', 'use', 'limits', 'topics', 'questions', 'audience', 'setting', 'verified', 'added', 'access', 'publicationState', 'relationships'}
TYPES = {'tool', 'assessment', 'argument', 'research', 'case', 'reflection', 'policy', 'commercial offer', 'reading guide', 'legislation', 'guidance', 'teaching material', 'talk description', 'professional standard', 'community route', 'report overview'}
RELATIONS = {'developed from', 'adapts', 'challenges', 'complements', 'offers an alternative to', 'used in', 'requires', 'helps answer', 'summarises', 'has chapter', 'indexes'}

def safe_url(value):
    if not isinstance(value, str) or any(c in value for c in '\r\n\\<>"'):
        raise ValueError('Unsafe URL')
    p = urlsplit(value)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Only public HTTPS source URLs are allowed')
    if p.hostname == 'localhost' or p.hostname.endswith(('.local', '.internal')) or '.' not in p.hostname:
        raise ValueError('Local destination')
    if p.hostname.lower().removeprefix('www.') == 'whatworks-csc.org.uk':
        raise ValueError('Retired source host now returns unrelated content; requires a verified new publisher counterpart')
    try:
        ipaddress.ip_address(p.hostname)
    except ValueError:
        pass
    else:
        raise ValueError('IP destinations are not public catalogue sources')
    if any(k.lower() in {'token', 'key', 'auth', 'password', 'signature', 'sig'} for k, _ in parse_qsl(p.query)):
        raise ValueError('Credential parameter')
    query = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith('utm_') and k.lower() not in {'fbclid', 'gclid'}]
    host = p.hostname.lower().removeprefix('www.')
    return urlunsplit(('https', host, p.path or '/', urlencode(query), p.fragment))

def text(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 2400:
        raise ValueError('Missing or excessive text: ' + field)
    if re.search(r'(?i)(?:[a-z]:[\\/]|file://|/users/|/home/|\\\\|<script|javascript:)', value):
        raise ValueError('Private path or executable text: ' + field)

def source_key(value):
    p = urlsplit(safe_url(value))
    host = p.hostname
    route = re.sub(r'/index\.html?$', '/', p.path, flags=re.I).rstrip('/') or '/'
    if host in ('doi.org', 'dx.doi.org'):
        host = 'doi.org'; route = route.lower()
    return urlunsplit(('https', host, route, p.query, ''))

def validate(records):
    if not isinstance(records, list) or not records:
        raise ValueError('A non-empty catalogue is required')
    ids, urls = set(), set()
    for r in records:
        if not isinstance(r, dict) or set(r) != FIELDS:
            raise ValueError('Public record has missing or unknown fields')
        if r['publicationState'] != 'approved-public-link':
            raise ValueError('Uncleared publication state')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', r['id']):
            raise ValueError('Unsafe identifier')
        if r['id'] in ids:
            raise ValueError('Duplicate identifier')
        ids.add(r['id'])
        url = source_key(r['url'])
        if url in urls:
            raise ValueError('Duplicate canonical URL: ' + url)
        urls.add(url)
        if r['type'] not in TYPES:
            raise ValueError('Unknown resource type')
        for key in ('title', 'organisation', 'summary', 'use', 'limits', 'access'):
            text(r[key], key)
        for key in ('author', 'topics', 'questions', 'audience', 'setting'):
            if not isinstance(r[key], list) or not r[key]:
                raise ValueError('Missing list: ' + key)
            for item in r[key]:
                text(item, key)
        for key in ('verified', 'added'):
            datetime.date.fromisoformat(r[key])
        if r['published'] is not None:
            text(r['published'], 'published')
        if not isinstance(r['relationships'], list):
            raise ValueError('Invalid relationships')
        for rel in r['relationships']:
            if set(rel) not in ({'kind', 'target', 'evidence'}, {'kind', 'target', 'evidence', 'title'}) or rel['kind'] not in RELATIONS:
                raise ValueError('Unknown relationship')
            safe_url(rel['target'])
            safe_url(rel['evidence'])
            if 'title' in rel: text(rel['title'], 'relationship title')
    return records

def load(path):
    records = json.loads(path.read_text(encoding='utf-8-sig'))
    if path.name == 'resources.json':
        for supplement in sorted(path.parent.glob('resources-*.json')):
            records.extend(json.loads(supplement.read_text(encoding='utf-8-sig')))
    return validate(records)

def validate_collections(values, records):
    ids = {r['id'] for r in records}
    seen = set()
    required = {'id', 'title', 'question', 'argument', 'resources', 'reasons', 'next'}
    for c in values:
        if not isinstance(c, dict) or set(c) != required or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', c['id']) or c['id'] in seen:
            raise ValueError('Invalid collection schema or identifier')
        seen.add(c['id'])
        for key in ('title', 'question', 'next'): text(c[key], key)
        for key in ('argument', 'reasons'):
            if not isinstance(c[key], list) or not c[key]: raise ValueError('Missing collection text')
            for value in c[key]: text(value, key)
        if not isinstance(c['resources'], list) or len(c['resources']) != len(c['reasons']) or any(i not in ids for i in c['resources']):
            raise ValueError('Invalid collection sequence')
    return values

def validate_questions(values, records):
    required = {'id', 'title', 'question', 'answer', 'topics', 'audience', 'jurisdiction', 'sources', 'related', 'status', 'reviewed'}
    seen = set()
    for q in values:
        if not isinstance(q, dict) or set(q) != required or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', q['id']) or q['id'] in seen:
            raise ValueError('Invalid question schema or identifier')
        seen.add(q['id'])
        if q['status'] != 'reviewed-public': raise ValueError('Unreviewed question')
        for key in ('title', 'question', 'jurisdiction'): text(q[key], key)
        for key in ('answer', 'topics', 'audience'):
            if not isinstance(q[key], list) or not q[key]: raise ValueError('Missing question text')
            for value in q[key]: text(value, key)
        if not q['sources']: raise ValueError('Answer needs inspected public sources')
        for source in q['sources']:
            if set(source) not in ({'url', 'title', 'checked'}, {'url', 'title', 'checked', 'verification'}): raise ValueError('Unknown citation field')
            safe_url(source['url']); text(source['title'], 'source title'); datetime.date.fromisoformat(source['checked'])
            if 'verification' in source: text(source['verification'], 'source verification')
        if not isinstance(q['related'], list): raise ValueError('Invalid related question list')
        datetime.date.fromisoformat(q['reviewed'])
    if any(i not in seen for q in values for i in q['related']): raise ValueError('Unknown related question')
    return values
