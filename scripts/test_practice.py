import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from practice_schema import load, validate, safe_url, source_key, validate_collections, validate_questions
from apply_practice_library import render
import import_practice
from practice_audit import cleared_external_legacy_links

REPO = Path(__file__).resolve().parents[1]

class PublicBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = load(REPO / 'content/practice/resources.json')
    def test_all_records_are_explicitly_cleared(self):
        self.assertGreaterEqual(len(self.records), 100)
        for state in ('draft', 'private', 'pending', None):
            r = copy.deepcopy(self.records[:1]); r[0]['publicationState'] = state
            with self.assertRaises(ValueError): validate(r)
    def test_unknown_and_private_fields_rejected(self):
        for key in ('privatePath', 'rightsEvidence', 'permission', 'learner', 'answers', 'token', 'discoveryRoute'):
            r = copy.deepcopy(self.records[:1]); r[0][key] = 'synthetic-private-value'
            with self.assertRaises(ValueError): validate(r)
    def test_private_paths_rejected_in_public_fields(self):
        for key in ('title', 'summary', 'use', 'limits'):
            r = copy.deepcopy(self.records[:1]); r[0][key] = 'Source C:/Users/synthetic/private.txt'
            with self.assertRaises(ValueError): validate(r)
    def test_unsafe_urls_rejected(self):
        for url in ('javascript:alert(1)', 'file:///tmp/x', 'http://example.org/', 'https://user:pass@example.org/', 'https://127.0.0.1/', 'https://localhost/', 'https://example.org/?token=secret', 'https://example.org/\nheader', 'https://example.org:444/', 'https://whatworks-csc.org.uk/old-evaluation/'):
            with self.subTest(url=url), self.assertRaises(ValueError): safe_url(url)
    def test_external_originals_are_not_embedded_legacy_assets(self):
        url='https://example.org/wp-content/report.pdf'; allowed={source_key(url)}
        self.assertTrue(cleared_external_legacy_links([],[(url,'','')],allowed))
        self.assertFalse(cleared_external_legacy_links([url],[],allowed))
        self.assertFalse(cleared_external_legacy_links([],[(url,'','')],set()))
        self.assertFalse(cleared_external_legacy_links([],[('/wp-content/report.pdf','','')],allowed))
    def test_duplicate_sources_and_ids_rejected(self):
        with self.assertRaises(ValueError): validate([self.records[0], self.records[0]])
    def test_tracking_variants_unify_without_losing_editions(self):
        self.assertEqual(safe_url('https://www.example.org/book?edition=2&utm_source=test'), 'https://example.org/book?edition=2')
        self.assertEqual(source_key('https://www.example.org/guide/index.html#page=2'),source_key('https://example.org/guide/'))
        self.assertEqual(source_key('https://dx.doi.org/10.1000/ABC'),source_key('https://doi.org/10.1000/abc'))
        self.assertNotEqual(source_key('https://example.org/book?edition=2'),source_key('https://example.org/book?edition=3'))
    def test_ingestion_refuses_private_portals_and_arbitrary_destinations(self):
        for url in ('https://publicservicetransformation.org/login/', 'https://unapproved.example.org/', 'https://publicservicetransformation.org/lessons/test/'):
            with self.assertRaises(ValueError): import_practice.checked(url)
        with self.assertRaises(ValueError): import_practice.run([], REPO / 'deploy')
    def test_import_checkpoint_skips_unchanged_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp); value = {'https://antlerboy.com/toolshed/': {'status':'fetched-needs-editorial-review','sha256':'synthetic'}}
            (d / 'checkpoint.json').write_text(json.dumps(value), encoding='utf-8')
            before = (d / 'checkpoint.json').read_bytes()
            self.assertEqual(import_practice.run(list(value), d), value)
            self.assertEqual((d / 'checkpoint.json').read_bytes(), before)
    def test_collection_paths_private_fields_and_text_rejected(self):
        original = json.loads((REPO / 'content/practice/collections.json').read_text(encoding='utf-8'))[:1]
        for key, value in [('id','../resources/overwrite'), ('privatePath','synthetic'), ('next','C:/Users/synthetic/private.txt')]:
            rows = copy.deepcopy(original); rows[0][key] = value
            with self.assertRaises(ValueError): validate_collections(rows, self.records)
    def test_questions_are_reviewed_and_citations_safe(self):
        rows = json.loads((REPO / 'content/practice/questions.json').read_text(encoding='utf-8'))
        self.assertEqual(len(rows), 100)
        validate_questions(rows, self.records)
        for mutate in (lambda q:q.update(status='draft'), lambda q:q.update(privatePath='synthetic'), lambda q:q['sources'][0].update(url='file:///private')):
            bad = copy.deepcopy(rows); mutate(bad[0])
            with self.assertRaises(ValueError): validate_questions(bad, self.records)
        bad=copy.deepcopy(rows);bad[0]['sources'][0]['privateEvidence']='synthetic'
        with self.assertRaises(ValueError):validate_questions(bad,self.records)
    def test_retry_cooldown_prevents_resumed_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); state={'https://antlerboy.com/toolshed/':{'status':'http-429','notBefore':10**12}}
            (d/'checkpoint.json').write_text(json.dumps(state), encoding='utf-8')
            self.assertEqual(import_practice.run(list(state),d,refresh=True),state)
    def test_withdrawn_pages_and_old_assets_are_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); root=d/'preview'; source=d/'source'; source.mkdir(); (root/'community').mkdir(parents=True)
            (root/'assets/practice').mkdir(parents=True)
            (root/'assets/practice/clinic.txt').write_text('Existing clinic download',encoding='utf-8')
            (root/'community/index.html').write_text('<html><head><title>Existing</title></head><body><main><h1>Community</h1></main></body></html>',encoding='utf-8')
            (root/'sitemap.xml').write_text('<urlset></urlset>',encoding='utf-8')
            records=copy.deepcopy(self.records[:2]); records[0]['title']='<img src=x onerror=synthetic>'
            collection={'id':'test-route','title':'Test route','question':'A practical question','argument':['An original editorial argument.'],'resources':[records[0]['id']],'reasons':['Read this first.'],'next':'Try a bounded enquiry.'}
            for name in ('library.js','library.css','discussion-adapter.js','coverage-public.html'):
                (source/name).write_bytes((REPO/'content/practice'/name).read_bytes())
            (source/'collections.json').write_text(json.dumps([collection]),encoding='utf-8')
            (source/'resources.json').write_text(json.dumps(records),encoding='utf-8')
            with patch('apply_practice_library.CONTENT',source):
                render(root)
                page=root/('community/practice/resources/'+records[0]['id']+'/index.html')
                self.assertIn('&lt;img',page.read_text(encoding='utf-8'))
                old=root/('community/practice/resources/'+records[1]['id']+'/index.html');self.assertTrue(old.exists())
                (root/'assets/practice-library/old-evidence.json').write_text('synthetic-private-sentinel',encoding='utf-8')
                (source/'resources.json').write_text(json.dumps(records[:1]),encoding='utf-8')
                render(root)
                self.assertFalse(old.exists());self.assertFalse((root/'assets/practice-library/old-evidence.json').exists())
                self.assertEqual((root/'assets/practice/clinic.txt').read_text(encoding='utf-8'),'Existing clinic download')
                self.assertNotIn('/resources/'+records[1]['id']+'/',(root/'sitemap.xml').read_text())
    def test_build_is_deterministic_and_preserves_existing_community(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root / 'community').mkdir()
            original = '<html><head><title>Existing</title></head><body><header>Brand</header><main><h1>Community</h1><a href="/community/case-clinics/">Existing clinic</a></main><footer>Existing footer</footer></body></html>'
            (root / 'community/index.html').write_text(original, encoding='utf-8')
            render(root)
            def hashes(): return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
            first = hashes(); render(root); self.assertEqual(first, hashes())
            community = (root / 'community/index.html').read_text(encoding='utf-8')
            self.assertIn('Existing clinic', community); self.assertIn('Existing footer', community)
            public = '\n'.join(p.read_text(encoding='utf-8') for p in root.rglob('*') if p.is_file())
            self.assertNotIn('synthetic-private-value', public)
            self.assertNotIn('rightsEvidence', public)
            for r in self.records: self.assertTrue((root / ('community/practice/resources/' + r['id'] + '/index.html')).exists())

if __name__ == '__main__': unittest.main()
