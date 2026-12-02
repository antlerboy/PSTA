"""Deterministic public-site fixtures; no test makes a network call."""
import importlib.util, json, unittest
from html import escape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

spec = importlib.util.spec_from_file_location('live', Path(__file__).resolve().parents[1] / 'scripts/verify_practice_live.py')
live = importlib.util.module_from_spec(spec); spec.loader.exec_module(live)

def html(route, title, body):
    return ('<html><head><link rel="canonical" href="' + live.ORIGIN + route + '"></head><body><main><h1>' + title + '</h1>' + body + '</main></body></html>').encode()

class Fixtures(unittest.TestCase):
    def setUp(self):
        self.block = patch.object(live.OPENER, 'open', side_effect=AssertionError('Real networking forbidden in fixtures')); self.block.start(); self.addCleanup(self.block.stop)
        self.data = {'resources': [{'id': 'one'}, {'id': 'two'}], 'questions': [{'id': i, 'question': 'Question ' + i, 'answer': ['A careful response for ' + i + '.'], 'sources': [{'url': 'https://example.org/' + i}]} for i in live.EXAMPLES], 'collections': [{'id': 'c' + str(i), 'title': 'Collection ' + str(i)} for i in range(8)], 'assets': {name: ('asset ' + name).encode() for name in live.ASSETS}}
        self.bodies = {'/assets/practice-library/' + name + '.json': live.packed(self.data[name]) for name in ('resources', 'questions')}
        for name, title, group, route in [('resources', 'Public service practice', 'practice-results', live.BASE), ('questions', 'What do I do now?', 'question-results', live.BASE + 'questions/')]:
            cards = ''.join('<article class="practice-card"><a href="' + live.BASE + name + '/' + r['id'] + '/">Read</a></article>' for r in self.data[name])
            self.bodies[route] = html(route, title, '<div id="' + group + '">' + cards + '</div>')
        for q in self.data['questions']:
            route = live.BASE + 'questions/' + q['id'] + '/'
            self.bodies[route] = html(route, q['question'], ''.join('<p>' + escape(p) + '</p>' for p in q['answer']) + ''.join('<a href="' + escape(s['url'], quote=True) + '">Source</a>' for s in q['sources']))
        for c in self.data['collections']:
            route = live.BASE + 'collections/' + c['id'] + '/'; self.bodies[route] = html(route, c['title'], '<p>Route</p>')
        self.bodies.update({'/assets/practice-library/' + n: b for n, b in self.data['assets'].items()}); self.calls = []
    def request(self, url, timeout):
        self.calls.append(url); return 200, {}, self.bodies[urlsplit(url).path]
    def verify(self, **kwargs): return live.verify(self.data, kwargs.pop('request', self.request), attempts=kwargs.pop('attempts', 1), delay=0, **kwargs)
    def failed(self, fragment, **kwargs):
        result = self.verify(**kwargs); self.assertFalse(result['passed']); self.assertIn(fragment, result['attempts'][-1]['reason']); return result
    def test_complete_future_sized_edition(self):
        result = self.verify(); self.assertTrue(result['passed']); self.assertEqual(result['verified']['datasets']['resources']['count'], 2); self.assertEqual(result['verified']['datasets']['questions']['count'], 6)
        self.assertEqual(len(self.calls), 23); self.assertTrue(all(urlsplit(u).hostname in live.HOSTS for u in self.calls))
    def test_wrong_raw_hash_even_when_json_is_equivalent(self):
        self.bodies['/assets/practice-library/resources.json'] += b' '; self.failed('raw JSON hash')
    def test_wrong_record_count(self):
        self.bodies['/assets/practice-library/resources.json'] = b'[]'; self.failed('resources count')
    def test_wrong_canonical(self):
        self.bodies[live.BASE] = self.bodies[live.BASE].replace(live.ORIGIN.encode(), b'https://wrong.example'); self.failed('Canonical')
    def test_missing_index_card_or_link(self):
        route = live.BASE + 'questions/'; self.bodies[route] = self.bodies[route].replace(b'class="practice-card"', b'class="other"', 1); self.failed('rendered cards/links')
    def test_wrong_example_body_and_citation(self):
        q = self.data['questions'][0]; route = live.BASE + 'questions/' + q['id'] + '/'; original = self.bodies[route]
        self.bodies[route] = original.replace(q['answer'][0].encode(), b'Absent'); self.failed('Example body')
        self.bodies[route] = original.replace(q['sources'][0]['url'].encode(), b'https://wrong.example/'); self.failed('Example citations')
    def test_missing_or_wrong_asset(self):
        self.bodies['/assets/practice-library/library.css'] = b'<html>Not CSS</html>'; self.failed('Asset hash')
    def test_access_refusal_stops_without_retry(self):
        self.failed('Access refused', request=lambda u, t: (403, {}, b''), attempts=12)
        result = self.verify(request=lambda u, t: (403, {}, b''), attempts=12); self.assertEqual(result['requests'], 1)
    def test_retry_after_stops_without_bypass_or_sleep(self):
        result = self.failed('retry instructed', request=lambda u, t: (503, {'Retry-After': '3600'}, b''), attempts=12, sleep=lambda _: self.fail('Must not sleep/retry')); self.assertEqual(result['requests'], 1)
    def test_network_error_is_unverified_not_success(self):
        def broken(url, timeout): raise OSError('Sensitive local message is not reported')
        result = self.failed('Unverified: OSError', request=broken, attempts=2); self.assertEqual(len(result['attempts']), 2); self.assertNotIn('Sensitive', json.dumps(result))
    def test_only_inherited_same_path_https_redirect_is_allowed(self):
        def inherited(url, timeout):
            if urlsplit(url).hostname.startswith('www.'): return 301, {'Location': url.replace('www.', '', 1)}, b''
            return self.request(url, timeout)
        self.assertTrue(self.verify(request=inherited)['passed'])
        for location in ('http://publicservicetransformation.org/', 'https://other.example/', live.ORIGIN + '/login/', live.ORIGIN + '/assets/practice-library/resources.json?token=x'):
            result = self.failed('Unsafe', request=lambda u, t: (302, {'location': location}, b''), attempts=12); self.assertEqual(result['requests'], 1)
    def test_byte_and_total_time_budgets_fail_honestly(self):
        with patch.object(live, 'LIMIT', 16): self.failed('Byte limit', request=lambda u, t: (200, {}, b'x' * 17), attempts=12)
        now = [0]
        def late(url, timeout): now[0] = 181; return 404, {}, b''
        self.assertFalse(self.verify(request=late, attempts=12, clock=lambda: now[0])['passed'])

if __name__ == '__main__': unittest.main()
