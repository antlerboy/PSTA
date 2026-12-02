#!/usr/bin/env python3
"""Read back the published learning pages without authentication or cookies.

Only failed resources are retried. The verifier issues GET requests; it never
follows page links, activates mailto links, submits forms, or runs page scripts.
"""
import argparse
import concurrent.futures
import hashlib
import importlib.util
import ipaddress
import json
import re
import ssl
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

_spec = importlib.util.spec_from_file_location(
    'learning_html_validator', Path(__file__).with_name('validate_learning_pages.py'))
_validator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_validator)
Document = _validator.Document
normalise = _validator.normalise
INTERNAL_REVIEW_COPY = _validator.INTERNAL_REVIEW_COPY
find_internal_review_copy = _validator.find_internal_review_copy

CANONICAL = 'https://www.publicservicetransformation.org'
PUBLIC_HOSTS = {'www.publicservicetransformation.org', 'publicservicetransformation.org'}
DEFAULT_ENQUIRY_EMAIL = 'david.mason@publicservicetransformation.org'
ENQUIRY_CONTACTS = {
    DEFAULT_ENQUIRY_EMAIL: 'David Mason',
    'sarah.johnston@publicservicetransformation.org': 'Sarah Johnston',
}
PREFIX = '/learning-and-capability/'
HUB = PREFIX + 'explore/'
TIMEOUT = 20
CONCURRENCY = 6
MAX_BYTES = 8 * 1024 * 1024
PUBLIC_FIELDS = ('category', 'question', 'audience', 'problem', 'artefact',
                 'application', 'format', 'time', 'prerequisites', 'proof')


class LinkDocument(Document):
    """Retain link text so a free primary action is checked as one actual link."""
    def __init__(self, text):
        self.anchor_labels = []
        self._anchor_capture = None
        super().__init__(text)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag.lower() == 'a':
            self._anchor_capture = {'attrs': dict(attrs), 'in_main': bool(self.main_depth), 'parts': []}

    def handle_data(self, data):
        super().handle_data(data)
        if self._anchor_capture is not None:
            self._anchor_capture['parts'].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == 'a' and self._anchor_capture is not None:
            capture = self._anchor_capture
            self.anchor_labels.append({'attrs': capture['attrs'], 'in_main': capture['in_main'],
                                       'text': normalise(''.join(capture['parts']))})
            self._anchor_capture = None
        super().handle_endtag(tag)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_records(location):
    if location.is_dir():
        files = sorted(location.glob('*.json'))
        records = [json.loads(p.read_text(encoding='utf-8-sig')) for p in files]
    else:
        records = _validator.load_records(location)
    if len(records) != 100 or any(not isinstance(p, dict) for p in records):
        raise ValueError('Exactly 100 page records are required.')
    for key in ('id', 'slug'):
        values = [p.get(key) for p in records]
        if any(not isinstance(value, str) or not value for value in values) or len(set(values)) != 100:
            raise ValueError(f'Exactly 100 distinct, non-empty {key} values are required.')
    slugs = {p['slug'] for p in records}
    for p in records:
        if p.get('status') != 'approved-for-publication':
            raise ValueError(f'{p["id"]}: record is not approved-for-publication.')
        email = p.get('enquiry_email', DEFAULT_ENQUIRY_EMAIL)
        if not isinstance(email, str) or email.lower() not in ENQUIRY_CONTACTS:
            raise ValueError(f'{p["id"]}: unknown enquiry contact; only the two approved contacts are allowed.')
        if 'enquiry_name' in p and p['enquiry_name'] != ENQUIRY_CONTACTS[email.lower()]:
            raise ValueError(f'{p["id"]}: enquiry name does not match the approved contact.')
        action = p.get('primary_action')
        if action is not None:
            if not isinstance(action, dict) or any(not isinstance(action.get(k), str) or not action[k].strip() for k in ('label', 'href')):
                raise ValueError(f'{p["id"]}: primary action needs a label and href.')
            target = urlsplit(action['href'])
            local = action['href'].startswith('/') and not action['href'].startswith('//')
            public = target.scheme == 'https' and target.hostname in PUBLIC_HOSTS
            if not (local or public) or target.username or target.password:
                raise ValueError(f'{p["id"]}: primary action must use a local or canonical public route.')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', p['slug']):
            raise ValueError(f'{p["id"]}: unsafe route slug.')
        if PREFIX + p['slug'] + '/' == HUB:
            raise ValueError(f'{p["id"]}: page slug conflicts with the learning hub.')
        for field in ('title', 'description') + PUBLIC_FIELDS:
            if not isinstance(p.get(field), str) or not p[field].strip():
                raise ValueError(f'{p["id"]}: missing public field {field}.')
        for field in ('outcomes', 'content', 'faqs', 'related_slugs'):
            if not isinstance(p.get(field), list) or len(p[field]) != 3:
                raise ValueError(f'{p["id"]}: {field} must contain three entries.')
        if not p.get('source_urls') or not all(isinstance(u, str) for u in p['source_urls']):
            raise ValueError(f'{p["id"]}: public source URLs are required.')
        if len(set(p['related_slugs'])) != 3 or any(s not in slugs for s in p['related_slugs']):
            raise ValueError(f'{p["id"]}: three distinct, existing related routes are required.')
    return records


def validate_base_url(value):
    parsed = urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Base URL must be an HTTP(S) origin without credentials.')
    if parsed.query or parsed.fragment or parsed.path not in ('', '/'):
        raise ValueError('Base URL must be a root origin without path, query, or fragment.')
    if parsed.scheme == 'http':
        try:
            local = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            local = parsed.hostname.lower() == 'localhost'
        if not local:
            raise ValueError('Plain HTTP is permitted only for a local loopback test server.')
    return value.rstrip('/')


def allowed_hosts(base_url):
    host = urlsplit(base_url).hostname
    return PUBLIC_HOSTS if host in PUBLIC_HOSTS else {host}


class SignedOutRedirects(HTTPRedirectHandler):
    max_redirections = 5
    max_repeats = 2

    def __init__(self, allowed_hosts, allow_local_http):
        self.allowed_hosts = allowed_hosts
        self.allow_local_http = allow_local_http
        self.chain = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urlsplit(newurl)
        if destination.hostname not in self.allowed_hosts or destination.username or destination.password:
            raise URLError('Redirect leaves the allowed public/test hosts.')
        if destination.scheme != 'https' and not (self.allow_local_http and destination.scheme == 'http'):
            raise URLError('Redirect would leave HTTPS.')
        self.chain.append({'status': code, 'url': newurl})
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            redirected.remove_header('Cookie')
            redirected.remove_header('Authorization')
        return redirected


def fetch(base_url, route):
    requested = base_url + route
    base = urlsplit(base_url)
    redirects = SignedOutRedirects(allowed_hosts(base_url), base.scheme == 'http')
    # A fresh opener has no cookie jar or authentication handlers. Set-Cookie
    # responses are not persisted between requests or attempts.
    opener = build_opener(redirects, HTTPSHandler(context=ssl.create_default_context()))
    request = Request(requested, method='GET', headers={
        'User-Agent': 'the-PSTA-publication-verifier/1.0',
        'Accept': 'text/html, application/xml, text/plain;q=0.9',
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache',
    })
    started = time.monotonic()
    evidence = {'requested_url': requested, 'checked_at_utc': utc_now(),
                'redirects': redirects.chain, 'status': None, 'final_url': None}
    try:
        try:
            response = opener.open(request, timeout=TIMEOUT)
        except HTTPError as error:
            response = error
        with response:
            evidence.update({'status': response.code, 'final_url': response.geturl(),
                             'x_robots_tag': response.headers.get_all('X-Robots-Tag', []),
                             'content_type': response.headers.get('Content-Type', ''),
                             'etag': response.headers.get('ETag')})
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError('Public response exceeded the 8 MiB limit.')
            evidence['sha256'] = hashlib.sha256(body).hexdigest()
            text = body.decode(response.headers.get_content_charset() or 'utf-8-sig')
        evidence['elapsed_seconds'] = round(time.monotonic() - started, 3)
        return evidence, text
    except Exception as error:
        evidence.update({'elapsed_seconds': round(time.monotonic() - started, 3),
                         'request_error': f'{type(error).__name__}: {error}'})
        return evidence, None


def verify_resource(base_url, resource, by_slug):
    route, kind, record = resource['route'], resource['kind'], resource.get('record')
    evidence, text = fetch(base_url, route)
    failures, passed_checks = [], []

    def require(name, condition, detail=None):
        if condition:
            passed_checks.append(name)
        else:
            failures.append({'check': name, 'detail': detail})

    require('HTTP 200', evidence['status'] == 200, evidence.get('request_error') or evidence['status'])
    final = urlsplit(evidence['final_url'] or '')
    hosts = allowed_hosts(base_url)
    require('Final route', final.path == route and final.hostname in hosts,
            {'expected_path': route, 'final_url': evidence['final_url']})
    require('Response readable', text is not None, evidence.get('request_error'))
    if text is None or evidence['status'] != 200:
        return {**evidence, 'route': route, 'kind': kind, 'passed': False,
                'passed_checks': passed_checks, 'failures': failures}

    if kind in ('page', 'hub', 'parent'):
        document = LinkDocument(text)
        canonical = CANONICAL + route
        require('Canonical URL', document.canonicals == [canonical], document.canonicals)
        robot_values = document.meta.get('robots', [])
        robot_tokens = {token for value in robot_values for token in re.split(r'[\s,]+', value.lower()) if token}
        bot_tokens = {token for key, items in document.meta.items() if key == 'robots' or 'bot' in key
                      for value in items for token in re.split(r'[\s,]+', value.lower()) if token}
        require('Index and follow', len(robot_values) == 1 and {'index', 'follow'} <= robot_tokens
                and not {'noindex', 'nofollow', 'none'} & bot_tokens, robot_values)
        header_blocks = [value for value in evidence.get('x_robots_tag', [])
                         if re.search(r'\b(?:noindex|nofollow|none)\b', value, re.I)]
        require('No blocking X-Robots-Tag', not header_blocks, header_blocks)
        main_hrefs = {target for tag, attr, target, in_main in document.links
                      if tag == 'a' and attr == 'href' and in_main}
        local_paths = {urlsplit(href).path for href in main_hrefs
                       if urlsplit(href).scheme in ('', 'http', 'https')
                       and (not urlsplit(href).netloc or urlsplit(href).hostname in hosts | PUBLIC_HOSTS)}
        all_link_paths = {urlsplit(href).path for tag, attr, href, _ in document.links
                          if tag == 'a' and attr == 'href'
                          and urlsplit(href).scheme in ('', 'http', 'https')
                          and (not urlsplit(href).netloc or urlsplit(href).hostname in hosts | PUBLIC_HOSTS)}
        if kind in ('page', 'hub'):
            internal_copy = find_internal_review_copy(document)
            require('No internal review copy', internal_copy is None,
                    internal_copy.group(0) if internal_copy else None)
        if kind == 'page':
            h1 = [value for tag, value in document.headings if tag == 'h1']
            require('H1 matches record', h1 == [normalise(record['title'])], h1)
            require('Description matches record', document.meta.get('description') == [record['description']],
                    document.meta.get('description'))
            values = [(field, record[field]) for field in PUBLIC_FIELDS]
            values += [('description', record['description'])]
            values += [(f'outcome {i + 1}', value) for i, value in enumerate(record['outcomes'])]
            values += [(f'exercise {i + 1} {key}', item.get(key, ''))
                       for i, item in enumerate(record['content']) for key in ('title', 'description')]
            values += [(f'FAQ {i + 1} {key}', item.get(key, ''))
                       for i, item in enumerate(record['faqs']) for key in ('q', 'a')]
            missing = [field for field, value in values if not value or normalise(value) not in document.main_text]
            require('Public record fields visible in HTML', not missing, missing)
            require('Three FAQs', document.details_in_main == 3 and len(document.summaries) == 3,
                    {'details': document.details_in_main, 'summaries': len(document.summaries)})
            missing_sources = sorted(set(record['source_urls']) - main_hrefs)
            require('Public source URLs linked', not missing_sources, missing_sources)
            related = {PREFIX + slug + '/' for slug in record['related_slugs']}
            require('Three related learning routes linked', related <= local_paths,
                    sorted(related - local_paths))
            bad_ctas = []
            enquiry_email = record.get('enquiry_email', DEFAULT_ENQUIRY_EMAIL).lower()
            for anchor in document.enquiries:
                href = urlsplit(anchor.get('href', ''))
                subject = ' '.join(parse_qs(href.query).get('subject', []))
                matches_id = re.search(r'(?<![A-Za-z0-9])' + re.escape(record['id']) + r'(?![A-Za-z0-9])', subject)
                if href.scheme.lower() != 'mailto' or unquote(href.path).lower() != enquiry_email or not matches_id or anchor.get('data-learning-id') != record['id']:
                    bad_ctas.append(anchor.get('href', ''))
            require('Attributed approved-contact enquiry without activation', bool(document.enquiries) and not bad_ctas,
                    bad_ctas if bad_ctas else 'No enquiry CTA' if not document.enquiries else None)
            action = record.get('primary_action')
            if action:
                matches = [a for a in document.anchor_labels if a['in_main']
                           and a['attrs'].get('href') == action['href']
                           and a['text'] == normalise(action['label'])
                           and 'learning-enquiry' not in a['attrs'].get('class', '').split()]
                require('Primary action link and label', bool(matches), action)
                evidence['primary_action_checked'] = action
            evidence.update({'record_id': record['id'], 'canonical': document.canonicals,
                             'h1': h1, 'faq_count': document.details_in_main,
                             'public_fields_checked': len(values), 'source_urls_checked': len(record['source_urls']),
                             'related_routes_checked': len(related), 'enquiry_ctas_checked': len(document.enquiries),
                             'enquiry_contact_checked': enquiry_email})
        elif kind == 'hub':
            expected = {PREFIX + slug + '/' for slug in by_slug}
            require('Hub links all 100 pages', expected <= all_link_paths, sorted(expected - all_link_paths))
            evidence['learning_routes_checked'] = len(expected)
        else:
            require('Native learning parent links hub', HUB in all_link_paths, HUB)
    elif kind == 'robots':
        require('Robots text', bool(re.search(r'(?im)^\s*User-agent\s*:', text)) and '<html' not in text.lower(),
                'Expected a robots.txt response, not an HTML fallback')
        require('No root Disallow', not re.search(r'(?im)^\s*Disallow:\s*/\s*(?:#.*)?$', text),
                'Disallow: / blocks the public site')
        rules = RobotFileParser()
        rules.parse(text.splitlines())
        expected = {PREFIX + slug + '/' for slug in by_slug} | {HUB, PREFIX}
        blocked = sorted(route for route in expected
                         if any(not rules.can_fetch(agent, CANONICAL + route) for agent in ('*', 'Googlebot')))
        require('Robots allows learning routes', not blocked, blocked)
        evidence['learning_routes_checked'] = len(expected)
    elif kind == 'sitemap':
        try:
            tree = ET.fromstring(text)
            locations = {e.text.strip() for e in tree.iter()
                         if e.tag.rsplit('}', 1)[-1] == 'loc' and e.text}
            expected = {CANONICAL + PREFIX + slug + '/' for slug in by_slug} | {CANONICAL + HUB}
            require('Sitemap includes all 101 canonical URLs', expected <= locations, sorted(expected - locations))
            evidence.update({'sitemap_locations': len(locations), 'learning_urls_checked': len(expected)})
        except ET.ParseError as error:
            require('Valid sitemap XML', False, str(error))
    return {**evidence, 'route': route, 'kind': kind, 'passed': not failures,
            'passed_checks': passed_checks, 'failures': failures}


def run(records, base_url, attempts, delay):
    by_slug = {p['slug']: p for p in records}
    resources = [{'route': PREFIX + p['slug'] + '/', 'kind': 'page', 'record': p} for p in records]
    resources += [{'route': HUB, 'kind': 'hub'}, {'route': PREFIX, 'kind': 'parent'},
                  {'route': '/robots.txt', 'kind': 'robots'}, {'route': '/sitemap.xml', 'kind': 'sitemap'}]
    pending = {item['route']: item for item in resources}
    report = {'passed': False, 'base_url': base_url, 'canonical_origin': CANONICAL,
              'started_at_utc': utc_now(), 'requested_pages': 100, 'resources_total': len(resources),
              'attempt_limit': attempts, 'retry_delay_seconds': delay, 'timeout_seconds': TIMEOUT,
              'maximum_concurrency': CONCURRENCY, 'signed_out': True, 'cookies_stored': False,
              'page_scripts_executed': False, 'mail_actions': 0,
              'attempts': [], 'resources': {},
              'limitations': ['Static HTML and response-header readback; separate browser tests cover interactions and layout.',
                              'Linked sources and mailto routes are inspected, not activated.']}
    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        for attempt in range(1, attempts + 1):
            batch = list(pending.values())
            entry = {'attempt': attempt, 'started_at_utc': utc_now(), 'resources_requested': len(batch),
                     'passed': [], 'failed': []}
            futures = {executor.submit(verify_resource, base_url, item, by_slug): item for item in batch}
            for future in concurrent.futures.as_completed(futures):
                resource = futures[future]
                try:
                    result = future.result()
                except Exception as error:
                    result = {'route': resource['route'], 'kind': resource['kind'], 'passed': False,
                              'checked_at_utc': utc_now(), 'passed_checks': [],
                              'failures': [{'check': 'Verifier execution', 'detail': f'{type(error).__name__}: {error}'}]}
                history = report['resources'].setdefault(resource['route'], {'history': []})
                history['history'].append({'attempt': attempt, **result})
                history['latest'] = result
                if result['passed']:
                    entry['passed'].append(resource['route'])
                    pending.pop(resource['route'], None)
                else:
                    entry['failed'].append({'route': resource['route'], 'checks': result['failures']})
            entry['finished_at_utc'] = utc_now()
            report['attempts'].append(entry)
            if not pending:
                break
            if attempt < attempts:
                time.sleep(delay)
    report.update({'passed': not pending, 'finished_at_utc': utc_now(),
                   'attempts_used': len(report['attempts']), 'resources_passed': len(resources) - len(pending),
                   'resources_failed': len(pending), 'failed_routes': sorted(pending)})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records', type=Path, required=True, help='Directory of 100 approved public page records, or a compiled JSON list.')
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--base-url', default=CANONICAL)
    parser.add_argument('--attempts', type=int, default=12)
    parser.add_argument('--delay', type=float, default=15)
    parser.add_argument('--print-report', action='store_true', help='Also print the complete public verification report, for CI logs.')
    args = parser.parse_args()
    try:
        if not 1 <= args.attempts <= 12 or not 0 <= args.delay <= 60:
            raise ValueError('Use 1–12 attempts and a delay between 0 and 60 seconds.')
        base_url = validate_base_url(args.base_url)
        records = read_records(args.records.resolve())
        report = run(records, base_url, args.attempts, args.delay)
    except Exception as error:
        report = {'passed': False, 'configuration_error': f'{type(error).__name__}: {error}',
                  'checked_at_utc': utc_now(), 'mail_actions': 0}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'pages': report.get('requested_pages', 0),
                      'resources_passed': report.get('resources_passed', 0),
                      'resources_failed': report.get('resources_failed', 0),
                      'attempts_used': report.get('attempts_used', 0), 'report': str(args.report),
                      **({'error': report['configuration_error']} if 'configuration_error' in report else {})}))
    if args.print_report:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
