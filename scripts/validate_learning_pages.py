#!/usr/bin/env python3
"""Independent acceptance checks for 100 learning routes in review/publication mode.

The parser checks rendered HTML rather than importing the builder. External URL
availability and human accessibility/privacy judgements remain separate checks.
"""
import argparse
import collections
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

HOST = 'https://www.publicservicetransformation.org'
PREFIX = '/learning-and-capability/'
HUB = PREFIX + 'explore/'
HOSTS = {'publicservicetransformation.org', 'www.publicservicetransformation.org'}
PUBLIC_EMAILS = {
    'david.mason@publicservicetransformation.org',
    'info@publicservicetransformation.org',
    'sarah.johnston@publicservicetransformation.org',
}
REQUIRED_SECTIONS = {
    'who this learning is for',
    'what participants would demonstrate',
    'learning design to discuss',
    'what you would take back to work',
    'delivery, time, and preparation',
    'basis for this learning',
    'questions before you enquire',
    'related learning',
    'discuss the fit',
}
INTERNAL_REVIEW_COPY = re.compile(
    r'\breview[\s-]+copy\b|\bstaged\s+for\s+review\b|'
    r'\breview[-\u2010-\u2015]+needed\b|'
    r'\b(?:publication|editorial)\s+review\s+needed\b|'
    r'\b(?:publication\s+)?status\s*:\s*review\s+needed\b|'
    r'\b[A-Za-z]\d{3}\s*[\u00b7:\u2010-\u2015-]\s*review\s+needed\b|'
    r'\bprogramme[\s\u2010-\u2015-]+owner\s+review\b|'
    r'\bnoindex\b|\ball\s+pages\s+remain\s+staged\b', re.I)
STANDALONE_REVIEW_STATUS = re.compile(
    r'(?:(?:[A-Za-z]\d{3})\s*[\u00b7:\u2010-\u2015-]\s*)?review\s+needed[.!]?', re.I)


def normalise(value):
    return ' '.join(str(value).split()).strip()


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.links = []
        self.meta = collections.defaultdict(list)
        self.canonicals = []
        self.headings = []
        self.summaries = []
        self.schemas = []
        self.title_parts = []
        self.main_parts = []
        self.body_parts = []
        self.body_depth = 0
        self.in_style = False
        self.main_count = 0
        self.main_ids = []
        self.main_depth = 0
        self.in_title = False
        self.in_script = False
        self.script_type = ''
        self.script_parts = []
        self.capture_tag = None
        self.capture_parts = []
        self.details_in_main = 0
        self.enquiries = []
        self.skip_links = []
        self.lang = ''
        self.feed(text)
        self.close()
        self.title = normalise(''.join(self.title_parts))
        self.main_text = normalise(' '.join(self.main_parts))
        self.body_text = normalise(' '.join(self.body_parts))
        self.review_blocks = ReviewStatusBlocks(text).blocks

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        tag = tag.lower()
        if a.get('id'):
            self.ids.append(a['id'])
        if tag == 'a' and a.get('name'):
            self.ids.append(a['name'])
        if tag == 'html':
            self.lang = a.get('lang', '')
        if tag == 'body':
            self.body_depth += 1
        if tag == 'style':
            self.in_style = True
        if tag == 'main':
            self.main_depth += 1
            self.main_count += 1
            self.main_ids.append(a.get('id', ''))
        if tag == 'title':
            self.in_title = True
        if tag == 'meta':
            key = a.get('name', a.get('property', '')).lower()
            if key:
                self.meta[key].append(a.get('content', ''))
        if tag == 'link' and 'canonical' in a.get('rel', '').lower().split():
            self.canonicals.append(a.get('href', ''))
        for attr in ('href', 'src', 'poster'):
            if a.get(attr):
                self.links.append((tag, attr, a[attr], bool(self.main_depth)))
        if a.get('srcset'):
            for part in a['srcset'].split(','):
                candidate = part.strip().split()
                if candidate:
                    self.links.append((tag, 'srcset', candidate[0], bool(self.main_depth)))
        if tag == 'a':
            classes = a.get('class', '').split()
            if any('skip' in c.lower() for c in classes):
                self.skip_links.append(a.get('href', ''))
            if 'learning-enquiry' in classes:
                self.enquiries.append(a)
        if tag == 'details' and self.main_depth:
            self.details_in_main += 1
        if self.main_depth and (tag in ('h1', 'h2', 'h3') or tag == 'summary'):
            self.capture_tag = tag
            self.capture_parts = []
        if tag == 'script':
            self.in_script = True
            self.script_type = a.get('type', '').lower()
            self.script_parts = []

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.capture_tag == tag:
            value = normalise(''.join(self.capture_parts))
            if tag == 'summary':
                self.summaries.append(value)
            else:
                self.headings.append((tag, value))
            self.capture_tag = None
            self.capture_parts = []
        if tag == 'title':
            self.in_title = False
        if tag == 'body':
            self.body_depth = max(0, self.body_depth - 1)
        if tag == 'style':
            self.in_style = False
        if tag == 'script':
            if self.script_type == 'application/ld+json':
                self.schemas.append(''.join(self.script_parts))
            self.in_script = False
            self.script_type = ''
            self.script_parts = []
        if tag == 'main':
            self.main_depth = max(0, self.main_depth - 1)

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if self.in_script:
            self.script_parts.append(data)
        elif self.main_depth:
            self.main_parts.append(data)
        if self.body_depth and not self.in_script and not self.in_style:
            self.body_parts.append(data)
        if self.capture_tag:
            self.capture_parts.append(data)


class ReviewStatusBlocks(HTMLParser):
    """Collect complete text blocks, retaining context across inline markup."""
    TAGS = {'p', 'li', 'dt', 'dd', 'td', 'th', 'caption', 'summary',
            'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'aside', 'div', 'section',
            'article', 'blockquote', 'label', 'legend', 'pre'}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.blocks, self.active = [], []
        self.ignored = 0
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.ignored += 1
        if not self.ignored and tag in self.TAGS:
            self.active.append((tag, []))

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.ignored = max(0, self.ignored - 1)
        if tag in self.TAGS:
            for index in range(len(self.active) - 1, -1, -1):
                if self.active[index][0] == tag:
                    self.blocks.append(normalise(' '.join(self.active[index][1])))
                    del self.active[index:]
                    break

    def handle_data(self, data):
        if not self.ignored:
            for tag, parts in self.active:
                parts.append(data)


def find_internal_review_copy(document):
    """Find editorial markers without banning a learning task's quality review."""
    match = INTERNAL_REVIEW_COPY.search(document.body_text or document.main_text)
    if match:
        return match
    # Inline emphasis must not detach 'review needed' from its full sentence.
    parts = document.review_blocks + [document.body_text or document.main_text]
    for part in parts:
        match = STANDALONE_REVIEW_STATUS.fullmatch(normalise(part))
        if match:
            return match
    return None


def load_records(filename):
    if filename.is_dir():
        return [json.loads(p.read_text(encoding='utf-8-sig')) for p in sorted(filename.glob('*.json'))]
    data = json.loads(filename.read_text(encoding='utf-8-sig'))
    if isinstance(data, dict):
        for key in ('pages', 'records', 'entries'):
            if isinstance(data.get(key), list):
                return data[key]
        raise ValueError('Records must be a list, or an object with pages/records/entries.')
    if not isinstance(data, list):
        raise ValueError('Records must be a JSON list.')
    return data


def schema_nodes(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from schema_nodes(item)
    elif isinstance(value, list):
        for item in value:
            yield from schema_nodes(item)


def check(site, records_path, publication=False):
    errors = []
    notices = []
    checks = collections.Counter()

    def fail(rule, page, detail):
        errors.append({'rule': rule, 'page': str(page), 'detail': str(detail)})

    def check_publication_metadata(document, rel):
        values = document.meta.get('robots', [])
        tokens = {t for value in values for t in re.split(r'[\s,]+', value.lower()) if t}
        bot_tokens = {t for key, items in document.meta.items()
                      if key == 'robots' or 'bot' in key
                      for value in items for t in re.split(r'[\s,]+', value.lower()) if t}
        if len(values) != 1 or not {'index', 'follow'} <= tokens or {'noindex', 'nofollow', 'none'} & bot_tokens:
            fail('publication-robots-meta', rel, values)
        match = find_internal_review_copy(document)
        if match:
            fail('publication-review-copy', rel, match.group(0))

    try:
        records = load_records(records_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        fail('records', records_path, exc)
        return {'errors': errors, 'notices': notices, 'counts': dict(checks)}
    if len(records) != 100:
        fail('page-count', records_path, f'Expected exactly 100 records, found {len(records)}')
    seen = {}
    for field in ('id', 'slug', 'title', 'description', 'question'):
        values = [normalise(p.get(field, '')).casefold() for p in records]
        if any(not v for v in values):
            fail('record-completeness', records_path, f'Blank {field}')
        duplicates = [v for v, n in collections.Counter(values).items() if n > 1]
        if duplicates:
            fail('unique-' + field, records_path, duplicates)
    docs = {}
    raw = {}
    for path in sorted(site.rglob('*.html')):
        rel = path.relative_to(site).as_posix()
        try:
            raw[rel] = path.read_text(encoding='utf-8-sig')
            docs[rel] = Document(raw[rel])
        except (OSError, UnicodeError) as exc:
            fail('html-readable', rel, exc)
    checks['assembled_html_pages'] = len(docs)
    learning_routes = set()
    main_hashes = []
    for p in records:
        slug = p.get('slug', '')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
            fail('safe-slug', p.get('id', '?'), slug)
            continue
        route = PREFIX + slug + '/'
        rel = route.strip('/') + '/index.html'
        learning_routes.add(route)
        d = docs.get(rel)
        if not d:
            fail('route-exists', rel, 'Missing or unreadable HTML asset')
            continue
        checks['learning_pages_checked'] += 1
        expected = HOST + route
        if d.canonicals != [expected]:
            fail('canonical', rel, {'expected': expected, 'actual': d.canonicals})
        if d.meta.get('description') != [p.get('description')]:
            fail('description', rel, 'Description must match the unique source record exactly once')
        if not d.title or normalise(p.get('title', '')) not in d.title:
            fail('title', rel, d.title)
        if publication:
            check_publication_metadata(d, rel)
        elif not any('noindex' in re.split(r'[\s,]+', v.lower()) for v in d.meta.get('robots', [])):
            fail('noindex', rel, d.meta.get('robots', []))
        if d.meta.get('og:url') != [expected]:
            fail('social-url', rel, d.meta.get('og:url', []))
        if d.meta.get('og:title') != [p.get('title')]:
            fail('social-title', rel, d.meta.get('og:title', []))
        for key in ('twitter:title', 'twitter:description', 'twitter:url'):
            if key in d.meta:
                target = p['title'] if key.endswith('title') else p['description'] if key.endswith('description') else expected
                if d.meta[key] != [target]:
                    fail('inherited-social-metadata', rel, {key: d.meta[key], 'expected': target})
        if d.main_count != 1:
            fail('main-landmark', rel, f'Expected one main, found {d.main_count}')
        if not d.lang.lower().startswith('en'):
            fail('language', rel, d.lang)
        h1s = [text for tag, text in d.headings if tag == 'h1']
        if h1s != [normalise(p['title'])]:
            fail('h1', rel, h1s)
        h2s = {text.casefold() for tag, text in d.headings if tag == 'h2'}
        missing = REQUIRED_SECTIONS - h2s
        if missing:
            fail('complete-sections', rel, sorted(missing))
        if d.details_in_main != 3 or len(d.summaries) != 3:
            fail('three-faqs', rel, f'details={d.details_in_main}; summaries={len(d.summaries)}')
        if len(p.get('faqs', [])) != 3:
            fail('record-faqs', rel, len(p.get('faqs', [])))
        for field in ('outcomes', 'content'):
            if len(p.get(field, [])) != 3:
                fail('record-sections', rel, f'{field} must contain three entries')
        required_texts = [p.get(k, '') for k in ('question', 'audience', 'problem', 'artefact', 'application', 'format', 'time', 'prerequisites', 'proof')]
        required_texts += p.get('outcomes', [])
        required_texts += [x.get(k, '') for x in p.get('content', []) for k in ('title', 'description')]
        required_texts += [x.get(k, '') for x in p.get('faqs', []) for k in ('q', 'a')]
        for content in required_texts:
            if not content or normalise(content) not in d.main_text:
                fail('rendered-record-content', rel, normalise(content)[:120] or 'Blank required field')
        if not publication and ('staged for review' not in d.main_text.lower() or 'not an open course booking' not in d.main_text.lower()):
            fail('visible-staging', rel, 'Review and buying-status disclosure missing')
        if len(d.main_text.split()) < 350:
            fail('substantive-content', rel, f'Only {len(d.main_text.split())} words in main')
        duplicate_ids = [x for x, n in collections.Counter(d.ids).items() if n > 1]
        if duplicate_ids:
            fail('unique-html-ids', rel, duplicate_ids)
        if not d.skip_links:
            fail('skip-link', rel, 'No visible skip-link anchor identified by class')
        for href in d.skip_links:
            if not href.startswith('#') or unquote(href[1:]) not in d.main_ids:
                fail('skip-link-target', rel, {'href': href, 'main_ids': d.main_ids})
        if len(d.enquiries) < 1:
            fail('enquiry-cta', rel, 'No attributed enquiry CTA')
        for a in d.enquiries:
            href = a.get('href', '')
            contact=p.get('enquiry_email','david.mason@publicservicetransformation.org')
            if contact not in {'david.mason@publicservicetransformation.org','sarah.johnston@publicservicetransformation.org'} or not href.lower().startswith('mailto:'+contact+'?'):
                fail('verified-enquiry-route', rel, href)
            if p['id'] not in unquote(href) or a.get('data-learning-id') != p['id']:
                fail('enquiry-attribution', rel, href)
        for tag, attr, target, in_main in d.links:
            if in_main and 'teachable' in target.lower():
                fail('teachable-new-link', rel, target)
            if target.lower().startswith(('javascript:', 'vbscript:')):
                fail('unsafe-link', rel, target)
        source_urls = p.get('source_urls', [])
        primary=p.get('primary_action')
        if primary and not any(tag=='a' and target==primary.get('href') and in_main for tag,attr,target,in_main in d.links):
            fail('primary-learning-action',rel,primary)
        if publication and not source_urls:
            fail('source-url-record', rel, 'Public source URLs are required')
        main_hrefs = {target for tag, attr, target, in_main in d.links if tag == 'a' and attr == 'href' and in_main}
        for source_url in source_urls:
            if source_url not in main_hrefs:
                fail('source-href', rel, source_url)
        if len(d.schemas) != 1:
            fail('webpage-schema-count', rel, len(d.schemas))
        for schema_text in d.schemas:
            try:
                schema = json.loads(schema_text)
            except json.JSONDecodeError as exc:
                fail('schema-json', rel, exc)
                continue
            if not isinstance(schema, dict) or schema.get('@type') != 'WebPage' or schema.get('url') != expected:
                fail('webpage-schema', rel, 'Expected visible-fact WebPage at canonical URL')
            elif schema.get('name') != p['title'] or schema.get('description') != p['description']:
                fail('schema-visible-facts', rel, 'Name or description differs from visible record')
            for node in schema_nodes(schema):
                types = node.get('@type', [])
                types = [types] if isinstance(types, str) else types
                if any(str(t).lower() in {'offer', 'aggregateoffer', 'aggregaterating'} for t in types) or any(k in node for k in ('offers', 'aggregateRating')):
                    fail('unsupported-offer-schema', rel, node)
        # Exact public contact allowlist: no assumption that an entire domain is public.
        for address in set(re.findall(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', raw[rel])):
            address = address.rstrip('.')
            if address.lower() not in PUBLIC_EMAILS:
                fail('private-email-screen', rel, address)
        private_patterns = [r'(?i)[A-Z]:[\\/](?:Users|Dropbox)[\\/]', r'(?i)OneDrive\s*-\s*RedQuadrant', r'(?i)(?:date of birth|learner email|learner id|student id)\s*:', r'\bgh[pousr]_[A-Za-z0-9]{30,}\b', r'\bsk-[A-Za-z0-9_-]{24,}\b']
        for pattern in private_patterns:
            if re.search(pattern, raw[rel]):
                fail('private-data-screen', rel, pattern)
        main_hashes.append(hashlib.sha256(d.main_text.encode('utf-8')).hexdigest())
    if len(main_hashes) != len(set(main_hashes)):
        fail('unique-rendered-content', 'learning pages', 'Duplicate complete main text')
    excluded = {'learning-and-capability/index.html', HUB.strip('/') + '/index.html'}
    actual_routes = {'/' + rel[:-10] for rel in docs if rel.startswith(PREFIX.strip('/') + '/') and rel.endswith('/index.html') and rel not in excluded}
    # rel[:-10] retains the route's trailing slash (len('index.html') == 10).
    if actual_routes != learning_routes:
        fail('exact-100-assets', PREFIX, {'missing': sorted(learning_routes - actual_routes), 'unexpected': sorted(actual_routes - learning_routes)})
    checks['unique_learning_routes'] = len(learning_routes)
    checks['learning_assets_found'] = len(actual_routes)
    hub_rel = HUB.strip('/') + '/index.html'
    hub = docs.get(hub_rel)
    if hub is None:
        fail('integrated-hub', HUB, 'Hub HTML missing')
    else:
        hub_routes = {urlsplit(x[2]).path for x in hub.links if x[0] == 'a'}
        if not learning_routes.issubset(hub_routes):
            fail('hub-all-pages', HUB, sorted(learning_routes - hub_routes))
        if publication:
            check_publication_metadata(hub, hub_rel)
            if hub.canonicals != [HOST + HUB]:
                fail('hub-publication-canonical', HUB, hub.canonicals)
        elif hub.canonicals != [HOST + HUB] or not any('noindex' in v.lower() for v in hub.meta.get('robots', [])):
            fail('hub-staging-metadata', HUB, 'Hub canonical or noindex missing')
    parent = docs.get('learning-and-capability/index.html')
    if parent is None or HUB not in [urlsplit(x[2]).path for x in parent.links if x[0] == 'a']:
        fail('parent-hub-link', PREFIX, 'Native parent does not link to the learning hub')

    # Resolve all local href/src references in the assembled site, including
    # same-host absolute URLs. A query never changes the target asset path.
    for rel, d in docs.items():
        for tag, attr, url, in_main in d.links:
            split = urlsplit(url)
            if split.scheme in ('mailto', 'tel', 'data', 'javascript', 'vbscript', 'blob'):
                continue
            if split.netloc and split.hostname not in HOSTS:
                checks['external_references_not_fetched'] += 1
                continue
            if split.scheme and split.scheme not in ('http', 'https'):
                continue
            if not split.path:
                candidate = site / rel
            elif split.path.startswith('/'):
                candidate = site / unquote(split.path).lstrip('/')
            else:
                candidate = (site / rel).parent / unquote(split.path)
            try:
                candidate = candidate.resolve()
                candidate.relative_to(site)
            except ValueError:
                fail('local-link-boundary', rel, url)
                continue
            if candidate.is_dir():
                candidate /= 'index.html'
            elif not candidate.exists() and not candidate.suffix:
                candidate /= 'index.html'
            if not candidate.is_file():
                fail('local-link-target', rel, f'{attr}={url}')
                continue
            checks['local_references_checked'] += 1
            fragment = unquote(split.fragment)
            if fragment and candidate.suffix.lower() == '.html':
                # Text fragments are browser directives, not element identifiers.
                fragment = fragment.split(':~:text=', 1)[0]
                if fragment:
                    target_rel = candidate.relative_to(site).as_posix()
                    target = docs.get(target_rel)
                    if target and fragment not in target.ids and fragment.lower() != 'top':
                        fail('local-fragment', rel, f'{url} has no #{fragment} in {target_rel}')
                    checks['local_fragments_checked'] += 1
    sitemap_files = sorted(site.rglob('*sitemap*.xml'))
    sitemap_locations = set()
    if not sitemap_files:
        fail('sitemap-present', site, 'No sitemap XML found')
    for sitemap in sitemap_files:
        try:
            tree = ET.fromstring(sitemap.read_text(encoding='utf-8-sig'))
            for element in tree.iter():
                if element.tag.rsplit('}', 1)[-1] == 'loc' and element.text:
                    location = element.text.strip()
                    sitemap_locations.add(location)
                    path = urlsplit(location).path
                    if not publication and (path in learning_routes or path == HUB):
                        fail('sitemap-excludes-review', sitemap.relative_to(site), element.text)
                    if publication and (path in learning_routes or path == HUB) and location != HOST + path:
                        fail('publication-sitemap-canonical', sitemap.relative_to(site), location)
                    checks['sitemap_locations_checked'] += 1
        except (OSError, ET.ParseError) as exc:
            fail('sitemap-readable', sitemap, exc)
    if publication:
        for route in sorted(learning_routes | {HUB}):
            if HOST + route not in sitemap_locations:
                fail('publication-sitemap-route', route, 'Canonical URL absent from sitemap')
    robots = site / 'robots.txt'
    if publication:
        if not robots.is_file():
            fail('publication-robots-file', 'robots.txt', 'Public robots.txt missing')
        else:
            robots_text = robots.read_text(encoding='utf-8-sig')
            if re.search(r'(?im)^\s*Disallow:\s*/\s*(?:#.*)?$', robots_text):
                fail('publication-robots-file', 'robots.txt', 'Public robots.txt must not Disallow: /')
            robot_rules = RobotFileParser()
            robot_rules.parse(robots_text.splitlines())
            for route in sorted(learning_routes | {HUB}):
                if any(not robot_rules.can_fetch(agent, HOST + route) for agent in ('*', 'Googlebot')):
                    fail('publication-robots-route', route, 'Learning route blocked by robots.txt')
    elif not robots.is_file() or not re.search(r'(?im)^\s*Disallow:\s*/\s*$', robots.read_text(encoding='utf-8-sig')):
        fail('preview-robots', 'robots.txt', 'Expected Disallow: / for this isolated preview')
    notices.extend([
        'External references are enumerated but not fetched by this offline validator.',
        'Automated privacy screening checks unexpected email addresses, private paths, and common secret patterns; it cannot prove that no confidential material is present.',
        'Unique text and intent strings do not establish semantic distinctness; programme and buyer review remains required.',
        'Keyboard, responsive layout, screen-reader behaviour, and actual enquiry delivery require separate browser or human checks.',
        'robots.txt and noindex are indexing controls, not authentication or permission controls.',
    ])
    return {'errors': errors, 'notices': notices, 'counts': dict(checks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--publication', action='store_true', help='Require public indexing, sitemap inclusion, and no internal review copy for the 100 learning pages and hub.')
    args = parser.parse_args()
    site = args.site.resolve()
    result = check(site, args.records.resolve(), publication=args.publication)
    result.update({'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'site': str(site), 'records': str(args.records.resolve()), 'mode': 'publication' if args.publication else 'review', 'passed': not result['errors']})
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'errors': len(result['errors']), 'counts': result['counts'], 'report': str(args.report)}))
    raise SystemExit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
