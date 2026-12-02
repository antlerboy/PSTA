#!/usr/bin/env python3
"""Bounded public-page inspection cache, outside the public repo/build.

Input is an explicit JSON list of HTTPS URLs. It never approves a record.
No scripts execute. No authenticated portals, attachments, or arbitrary follows.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import time
from email.utils import parsedate_to_datetime
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit, urljoin
from practice_schema import safe_url

ALLOW = {'publicservicetransformation.org', 'redquadrant.com', 'antlerboy.com', 'transduction.systems', 'stream.syscoi.com', 'syscoi.com', 'community.radhr.org'}
manifest = Path(__file__).resolve().parents[1] / 'content/practice/source-hosts.json'
if manifest.exists():
    declared = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(declared, list) or any(not isinstance(h, str) or safe_url('https://' + h + '/') != 'https://' + h + '/' for h in declared):
        raise ValueError('Invalid explicit source-host manifest')
    ALLOW.update(declared)
MAX_BYTES = 2_000_000
AGENT = 'PSTA-public-resource-check/0.1'
class Extract(HTMLParser):
    def __init__(self):
        super().__init__(); self.skip = 0; self.parts = []; self.links = []
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'): self.skip += 1
        if tag == 'a':
            self.links.extend(v for k, v in attrs if k == 'href' and v)
    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.skip: self.skip -= 1
    def handle_data(self, value):
        if not self.skip and value.strip(): self.parts.append(value.strip())
class GuardedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked(newurl)
        # A moved source returns for review. No destination is fetched before
        # its own explicit allowlist/robots/rate check in a subsequent batch.
        return None
def checked(url):
    canonical = safe_url(url)
    p = urlsplit(canonical)
    if p.hostname not in ALLOW or any(v in p.path.lower().split('/') for v in ('login', 'account', 'admin', 'wp-admin', 'courses', 'lesson', 'lessons', 'workspace')):
        raise ValueError('Source outside explicit public-page allowlist')
    return canonical
def run(urls, destination, maximum=180, refresh=False):
    repo = Path(__file__).resolve().parents[1]
    destination = destination.resolve()
    if destination == repo or repo in destination.parents:
        raise ValueError('Inspection evidence must stay outside the public source repository')
    destination.mkdir(parents=True, exist_ok=True)
    checkpoint = destination / 'checkpoint.json'
    state = json.loads(checkpoint.read_text(encoding='utf-8')) if checkpoint.exists() else {}
    if any(r.get('notBefore', 0) > time.time() for r in state.values()):
        return state
    opener = urllib.request.build_opener(GuardedRedirect())
    robots = {}; last_request = 0
    for url in dict.fromkeys(checked(u) for u in urls[:maximum]):
        if url in state and not refresh: continue
        origin = 'https://' + urlsplit(url).hostname
        try:
            if origin not in robots:
                parser = urllib.robotparser.RobotFileParser()
                try:
                    response = opener.open(urllib.request.Request(origin + '/robots.txt', headers={'User-Agent':AGENT}), timeout=25)
                    parser.parse(response.read(100_000).decode('utf-8', 'replace').splitlines())
                    robots[origin] = parser
                except urllib.error.HTTPError as ex:
                    if ex.code == 404: robots[origin] = None
                    else: raise
            if robots[origin] and not robots[origin].can_fetch(AGENT, url):
                state[url] = {'status':'robots-disallowed'}; continue
            delay = max(1.0, (robots[origin].crawl_delay(AGENT) or 0) if robots[origin] else 0)
            time.sleep(max(0, delay - (time.monotonic() - last_request)))
            response = opener.open(urllib.request.Request(url, headers={'User-Agent':AGENT}), timeout=25)
            last_request = time.monotonic(); checked(response.url)
            if 'text/html' not in response.headers.get('content-type', ''):
                state[url] = {'status':'non-html-review-required'}; continue
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES: raise ValueError('Page exceeds byte limit')
            digest = hashlib.sha256(data).hexdigest()
            old = state.get(url, {})
            extractor = Extract(); extractor.feed(data.decode('utf-8', 'replace'))
            # Inspection text remains private review evidence, never a public input.
            (destination / (hashlib.sha256(url.encode()).hexdigest() + '.json')).write_text(json.dumps({'url':url, 'text':'\n'.join(extractor.parts), 'links':list(dict.fromkeys(urljoin(response.url, l) for l in extractor.links if l.startswith(('https:', '/'))))}, ensure_ascii=False, indent=2), encoding='utf-8')
            state[url] = {'status':'fetched-needs-editorial-review', 'sha256':digest, 'changed':bool(old.get('sha256') and old['sha256'] != digest), 'finalUrl':response.url}
        except urllib.error.HTTPError as ex:
            state[url] = {'status':'http-' + str(ex.code), 'retryAfter':ex.headers.get('Retry-After')}
            if ex.headers.get('Location'): state[url]['movedTo'] = ex.headers['Location']
            if ex.code in (429, 503):
                retry = ex.headers.get('Retry-After', '')
                try: delay = max(1, int(retry))
                except ValueError:
                    try: delay = max(1, parsedate_to_datetime(retry).timestamp() - time.time())
                    except Exception: delay = 60
                state[url]['notBefore'] = time.time() + delay
                checkpoint.write_text(json.dumps(state, indent=2, sort_keys=True), encoding='utf-8'); break
        except Exception as ex:
            state[url] = {'status':'unresolved', 'reason':type(ex).__name__}
        finally:
            checkpoint.write_text(json.dumps(state, indent=2, sort_keys=True), encoding='utf-8')
    return state
if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('sources'); p.add_argument('private_destination'); p.add_argument('--max', type=int, default=180); p.add_argument('--refresh', action='store_true'); a = p.parse_args()
    if not 1 <= a.max <= 300: p.error('max must be 1–300')
    run(json.loads(Path(a.sources).read_text(encoding='utf-8-sig')), Path(a.private_destination), a.max, a.refresh)
