"""Read-only, signed-out verification for the existing Linux Pages workflow."""
import argparse, hashlib, importlib.util, json, os, signal, sys, time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
ORIGIN = 'https://www.publicservicetransformation.org'
BASE = '/community/practice/'
HOSTS = {'www.publicservicetransformation.org', 'publicservicetransformation.org'}
EXAMPLES = ('equality-assessment-tomorrow', 'provider-gone-bust', 'affordable-genuine-codesign', 'systems-homecare-patch-drift', 'systems-peer-support-when-practice-is-lonely', 'commissioning-health-social-care-regime')
ASSETS = ('library.js', 'library.css', 'questions.js', 'question-match.mjs', 'discussion-adapter.js')
LIMIT, TOTAL, SECONDS = 8 * 1024 * 1024, 64 * 1024 * 1024, 180
def digest(body): return hashlib.sha256(body).hexdigest()
def packed(value): return json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')
def normal(value): return ' '.join(value.split())
class Failure(Exception):
    def __init__(self, reason, stop=False): super().__init__(reason); self.stop = stop
def require(ok, reason):
    if not ok: raise Failure(reason)
def expected(root):
    spec = importlib.util.spec_from_file_location('practice_live_schema', root / 'scripts/practice_schema.py')
    schema = importlib.util.module_from_spec(spec); spec.loader.exec_module(schema)
    source = root / 'content/practice'
    resources = schema.load(source / 'resources.json')
    questions = schema.validate_questions(json.loads((source / 'questions.json').read_text(encoding='utf-8-sig')), resources)
    collections = schema.validate_collections(json.loads((source / 'collections.json').read_text(encoding='utf-8-sig')), resources)
    return {'resources': resources, 'questions': questions, 'collections': collections, 'assets': {name: (source / name).read_bytes() for name in ASSETS}}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None
OPENER = build_opener(ProxyHandler({}), NoRedirect())
def network_get(url, timeout):
    try: response = OPENER.open(Request(url, headers={'User-Agent': 'PSTA-public-live-verifier/1.0', 'Accept-Encoding': 'identity'}), timeout=timeout)
    except HTTPError as error: response = error
    with response:
        status, headers = response.code, {k.lower(): v for k, v in response.headers.items()}
        if status != 200 or headers.get('retry-after'): return status, headers, b''
        if headers.get('content-encoding', 'identity').lower() != 'identity': raise Failure('Unexpected content encoding', True)
        if int(headers.get('content-length', '0')) > LIMIT: raise Failure('Response byte limit', True)
        chunks, size = [], 0
        while True:
            chunk = response.read(min(65536, LIMIT + 1 - size))
            if not chunk: break
            chunks.append(chunk); size += len(chunk)
            if size > LIMIT: raise Failure('Response byte limit', True)
        return status, headers, b''.join(chunks)

class Client:
    def __init__(self, request, clock): self.request, self.clock, self.end, self.calls, self.bytes, self.route = request, clock, clock() + SECONDS, 0, 0, ''
    def left(self):
        if self.clock() >= self.end: raise Failure('Overall time limit', True)
        return self.end - self.clock()
    def get(self, route):
        self.route = route; require(route.startswith('/') and '..' not in route.split('/'), 'Unsafe route')
        current = ORIGIN + route
        for redirect in range(5):
            u = urlsplit(current)
            try: unsafe = u.scheme != 'https' or u.hostname not in HOSTS or u.username or u.password or u.port not in (None, 443) or u.path != route or u.query or u.fragment
            except ValueError: unsafe = True
            if unsafe: raise Failure('Unsafe or different-path redirect', True)
            if self.calls >= 600: raise Failure('Request limit', True)
            self.calls += 1
            status, headers, body = self.request(current, min(8, self.left()))
            headers = {k.lower(): v for k, v in headers.items()}
            if headers.get('retry-after') or status in (401, 403, 405, 407, 410, 429): raise Failure('Access refused or retry instructed: HTTP ' + str(status), True)
            if status in (301, 302, 303, 307, 308):
                if not headers.get('location'): raise Failure('Redirect without location', True)
                current = urljoin(current, headers['location']); continue
            require(status == 200, 'HTTP ' + str(status))
            self.bytes += len(body)
            if len(body) > LIMIT or self.bytes > TOTAL: raise Failure('Byte limit', True)
            self.left(); return body
        raise Failure('Redirect limit', True)

class Page(HTMLParser):
    def __init__(self, body):
        super().__init__(convert_charrefs=True); self.divs = []; self.cards = Counter(); self.group_links = {}; self.links = []; self.canonical = []; self.text = []; self.headings = []; self.main = self.ignore = self.heading = False; self.feed(body.decode('utf-8'))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'main': self.main = True
        if tag in ('script', 'style'): self.ignore = True
        if tag == 'div': self.divs.append(a.get('id'))
        if tag == 'link' and 'canonical' in a.get('rel', '').split(): self.canonical.append(a.get('href'))
        if self.main and tag == 'h1': self.heading = True; self.headings.append('')
        if self.main and tag == 'a': self.links.append(a.get('href', ''))
        for group in ('practice-results', 'question-results'):
            if self.main and group in self.divs:
                if tag == 'article' and 'practice-card' in a.get('class', '').split(): self.cards[group] += 1
                if tag == 'a': self.group_links.setdefault(group, []).append(a.get('href', ''))
    def handle_endtag(self, tag):
        if tag == 'div' and self.divs: self.divs.pop()
        if tag == 'main': self.main = False
        if tag in ('script', 'style'): self.ignore = False
        if tag == 'h1': self.heading = False
        if self.main: self.text.append(' ')
    def handle_data(self, data):
        if self.main and not self.ignore: self.text.append(data)
        if self.heading and not self.ignore: self.headings[-1] += data

def inspect(data, client):
    observed = {}
    for name in ('resources', 'questions'):
        body = client.get('/assets/practice-library/' + name + '.json'); rows = json.loads(body)
        require(isinstance(rows, list) and len(rows) == len(data[name]), name + ' count')
        require(digest(body) == digest(packed(data[name])), name + ' raw JSON hash')
        observed[name] = {'count': len(rows), 'sha256': digest(body)}
    def page(route, title):
        p = Page(client.get(route)); require(p.canonical == [ORIGIN + route], 'Canonical: ' + route)
        require([normal(x) for x in p.headings] == [normal(title)], 'Heading: ' + route); return p
    for route, title, group, name in ((BASE, 'Public service practice', 'practice-results', 'resources'), (BASE + 'questions/', 'What do I do now?', 'question-results', 'questions')):
        p = page(route, title); paths = [BASE + name + '/' + r['id'] + '/' for r in data[name]]
        require(p.cards[group] == len(paths) and sorted(p.group_links.get(group, [])) == sorted(paths), name + ' rendered cards/links')
    by_id = {q['id']: q for q in data['questions']}
    for identity in EXAMPLES:
        require(identity in by_id, 'Required example missing'); q = by_id[identity]; p = page(BASE + 'questions/' + identity + '/', q['question'])
        require(all(normal(x) in normal(''.join(p.text)) for x in q['answer']), 'Example body: ' + identity)
        require({s['url'] for s in q['sources']} == {h for h in p.links if h.startswith('https://')}, 'Example citations: ' + identity)
    for c in data['collections']: page(BASE + 'collections/' + c['id'] + '/', c['title'])
    for name, body in data['assets'].items(): require(bool(body) and digest(client.get('/assets/practice-library/' + name)) == digest(body), 'Asset hash: ' + name)
    return {'datasets': observed, 'examples': len(EXAMPLES), 'collections': len(data['collections']), 'assets': len(data['assets'])}

def verify(data, request=network_get, attempts=12, delay=15, sleep=time.sleep, clock=time.monotonic):
    if not 1 <= attempts <= 12 or not 0 <= delay <= 15: raise ValueError('Retry bounds')
    client, report = Client(request, clock), {'passed': False, 'mode': 'signed-out public GET', 'expectedCommit': os.environ.get('GITHUB_SHA'), 'attempts': []}
    for attempt in range(1, attempts + 1):
        try: report['verified'] = inspect(data, client); report['passed'] = True; break
        except Failure as error:
            report['attempts'].append({'number': attempt, 'route': client.route, 'reason': str(error)})
            if error.stop: break
        except Exception as error: report['attempts'].append({'number': attempt, 'route': client.route, 'reason': 'Unverified: ' + type(error).__name__})
        if attempt == attempts: break
        if client.end - client.clock() <= delay: break
        sleep(delay)
    report.update(requests=client.calls, bytes=client.bytes); return report

def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--report', default='practice-live-check.json'); parser.add_argument('--attempts', type=int, default=12); parser.add_argument('--delay', type=float, default=15); args = parser.parse_args()
    report = {'passed': False}
    try:
        if not hasattr(signal, 'setitimer'): raise Failure('Hard wall-clock timer unavailable; use the Linux workflow runner', True)
        signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(Failure('Overall time limit', True))); signal.setitimer(signal.ITIMER_REAL, SECONDS)
        report = verify(expected(Path(__file__).resolve().parents[1]), attempts=args.attempts, delay=args.delay)
    except Exception as error: report['reason'] = str(error) if isinstance(error, Failure) else 'Unverified: ' + type(error).__name__
    finally:
        if hasattr(signal, 'setitimer'): signal.setitimer(signal.ITIMER_REAL, 0)
    try: Path(args.report).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    except OSError: report = {'passed': False, 'reason': 'Report write failed'}
    print(json.dumps(report)); return 0 if report.get('passed') else 1
if __name__ == '__main__': sys.exit(main())
