"""Publication-specific acceptance tests using synthetic, complete site assets."""
import importlib.util
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from html import escape
from pathlib import Path

REPOROOT = Path(__file__).resolve().parents[1]
MODULE = REPOROOT / 'scripts/validate_learning_pages.py'
spec = importlib.util.spec_from_file_location('publication_validator', MODULE)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class PublicationValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='publication-validator-', dir=Path(__file__).parent)
        cls.base = Path(cls.temporary.name)
        cls.site = cls.base / 'site'
        cls.site.mkdir()
        records, links, locations = [], [], []
        for n in range(1, 101):
            title, slug = f'Synthetic application {n}', f'synthetic-application-{n:03}'
            record = {key: f'{key} for application {n}' for key in ('question', 'audience', 'problem', 'artefact', 'application', 'format', 'time', 'prerequisites', 'proof')}
            record.update({'id': f'T{n:03}', 'slug': slug, 'title': title, 'description': f'Unique synthetic description {n}', 'outcomes': [f'Outcome {n}.{i}' for i in range(3)], 'content': [{'title': f'Exercise {n}.{i}', 'description': f'Practice {n}.{i}'} for i in range(3)], 'faqs': [{'q': f'Question {n}.{i}?', 'a': f'Answer {n}.{i}'} for i in range(3)], 'source_urls': ['https://example.org/public-programme']})
            records.append(record)
            route = v.PREFIX + slug + '/'
            canonical = v.HOST + route
            locations.append(canonical)
            links.append(f'<a href="{route}">{title}</a>')
            fields = ' '.join(record[key] for key in ('question', 'audience', 'problem', 'artefact', 'application', 'format', 'time', 'prerequisites', 'proof'))
            fields += ' ' + ' '.join(record['outcomes'])
            fields += ' ' + ' '.join(c[key] for c in record['content'] for key in ('title', 'description'))
            fields += ' ' + ' '.join(['Synthetic practice and evidence'] * 100)
            headings = ''.join(f'<section><h2>{escape(h.title())}</h2></section>' for h in sorted(v.REQUIRED_SECTIONS))
            faqs = ''.join(f'<details><summary>{f["q"]}</summary><p>{f["a"]}</p></details>' for f in record['faqs'])
            schema = {'@type': 'WebPage', 'name': title, 'description': record['description'], 'url': canonical}
            text = f'''<!doctype html><html lang="en-GB"><head><title>{title} | the PSTA</title><meta name="description" content="{record['description']}"><meta name="robots" content="index, follow"><meta property="og:title" content="{title}"><meta property="og:url" content="{canonical}"><link rel="canonical" href="{canonical}"><script type="application/ld+json">{json.dumps(schema)}</script></head><body><a class="skip-link" href="#main-content">Skip</a><main id="main-content"><h1>{title}</h1><p>{fields}</p><p>The exercises are a proposed learning design. Scope and timing are agreed before booking.</p>{headings}{faqs}<a href="https://example.org/public-programme">Public programme source</a><a class="learning-enquiry" data-learning-id="{record['id']}" href="mailto:david.mason@publicservicetransformation.org?subject={record['id']}">Enquire</a></main></body></html>'''
            target = cls.site / route.strip('/') / 'index.html'
            target.parent.mkdir(parents=True)
            target.write_text(text, encoding='utf-8')
        cls.hub = cls.site / v.HUB.strip('/') / 'index.html'
        cls.hub.parent.mkdir(parents=True)
        cls.hub.write_text(f'<html lang="en-GB"><head><link rel="canonical" href="{v.HOST + v.HUB}"><meta name="robots" content="index, follow"></head><body><main><h1>Explore learning</h1>{"".join(links)}</main></body></html>', encoding='utf-8')
        parent = cls.site / 'learning-and-capability/index.html'
        parent.write_text(f'<html><a href="{v.HUB}">Explore learning</a></html>', encoding='utf-8')
        # A legitimate existing noindex page must not be forced indexable by the
        # new learning publication mode or included in its sitemap requirements.
        legacy = cls.site / 'legacy-noindex/index.html'
        legacy.parent.mkdir()
        legacy.write_text('<html><head><meta name="robots" content="noindex, follow"></head><body>Existing native page</body></html>', encoding='utf-8')
        cls.robots = cls.site / 'robots.txt'
        cls.robots.write_text('User-agent: *\nAllow: /\n', encoding='utf-8')
        cls.sitemap = cls.site / 'sitemap.xml'
        cls.sitemap.write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{url}</loc></url>' for url in locations + [v.HOST + v.HUB]) + '</urlset>', encoding='utf-8')
        cls.records = cls.base / 'records.json'
        cls.records.write_text(json.dumps(records), encoding='utf-8')
        cls.page = cls.site / 'learning-and-capability/synthetic-application-001/index.html'

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @contextmanager
    def changed(self, path, transform):
        before = path.read_text(encoding='utf-8')
        path.write_text(transform(before), encoding='utf-8')
        try:
            yield
        finally:
            path.write_text(before, encoding='utf-8')

    def rules(self, publication=True):
        return {e['rule'] for e in v.check(self.site.resolve(), self.records, publication=publication)['errors']}

    def test_publication_accepts_complete_site_and_existing_native_noindex(self):
        result = v.check(self.site.resolve(), self.records, publication=True)
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['counts']['learning_pages_checked'], 100)

    def test_publication_rejects_noindex_on_page_or_hub(self):
        for target in (self.page, self.hub):
            with self.subTest(target=target.name), self.changed(target, lambda text: text.replace('index, follow', 'noindex, follow')):
                self.assertIn('publication-robots-meta', self.rules())

    def test_publication_rejects_missing_new_sitemap_route(self):
        url = v.HOST + '/learning-and-capability/synthetic-application-001/'
        with self.changed(self.sitemap, lambda text: text.replace(f'<url><loc>{url}</loc></url>', '')):
            self.assertIn('publication-sitemap-route', self.rules())

    def test_publication_rejects_noncanonical_sitemap_host(self):
        with self.changed(self.sitemap, lambda text: text.replace(v.HOST, 'https://publicservicetransformation.org', 1)):
            self.assertIn('publication-sitemap-canonical', self.rules())

    def test_publication_rejects_review_banner_on_page_or_hub(self):
        for target in (self.page, self.hub):
            with self.subTest(target=target.name), self.changed(target, lambda text: text.replace('</main>', '<aside><strong>Review</strong> copy – programme-owner review</aside></main>')):
                self.assertIn('publication-review-copy', self.rules())

    def test_quality_review_requirement_is_not_an_editorial_status(self):
        outcome = 'Identify the materials, permissions, continuing support, and quality review needed before internal use.'
        with self.changed(self.page, lambda text: text.replace('</main>', f'<p>{outcome}</p></main>')):
            self.assertEqual(v.check(self.site.resolve(), self.records, publication=True)['errors'], [])
        legitimate = ('<p>Arrange the peer <strong>review</strong> needed for an internal teaching task.</p>',
                      '<p>Identify the quality <strong>review needed</strong> before internal use.</p>',
                      '<h2>Quality <span>review needed</span> before internal use</h2>')
        for fragment in legitimate:
            with self.subTest(fragment=fragment):
                self.assertIsNone(v.find_internal_review_copy(v.Document('<html><body>' + fragment + '</body></html>')))
        editorial = ('<aside>Review needed</aside>',
                     '<small>L082 · Review needed</small>',
                     '<h2><strong>Review</strong> needed</h2>',
                     '<p>Status: review needed</p>',
                     '<p>Editorial review needed before release</p>',
                     '<p>review-needed</p>')
        for fragment in editorial:
            with self.subTest(fragment=fragment):
                document = v.Document('<html><body>' + fragment + '</body></html>')
                self.assertIsNotNone(v.find_internal_review_copy(document))

    def test_publication_rejects_robots_blocking_new_route_prefix(self):
        with self.changed(self.robots, lambda text: 'User-agent: *\nDisallow: /learning-and-capability/\n'):
            self.assertIn('publication-robots-route', self.rules())

    def test_publication_keeps_source_link_privacy_and_fragment_checks(self):
        with self.changed(self.page, lambda text: text.replace('href="https://example.org/public-programme"', 'href="#missing"').replace('</main>', '<p>synthetic-person@example.invalid</p></main>')):
            self.assertTrue({'source-href', 'local-fragment', 'private-email-screen'} <= self.rules())

    def test_review_mode_still_rejects_public_indexing_and_sitemap(self):
        rules = self.rules(publication=False)
        self.assertTrue({'noindex', 'visible-staging', 'sitemap-excludes-review', 'preview-robots'} <= rules)

    def test_public_native_assembly_converts_to_review_without_changing_native(self):
        with tempfile.TemporaryDirectory(prefix='publication-to-review-', dir=self.base) as temporary:
            base = Path(temporary)
            repo, native, review = base / 'repo', base / 'native', base / 'review'
            (repo / 'scripts').mkdir(parents=True)
            for script in ('build_learning_preview.py', 'build_learning_pages.py', 'validate_learning_pages.py'):
                shutil.copyfile(REPOROOT / 'scripts' / script, repo / 'scripts' / script)
            shutil.copytree(self.site, native)
            records = json.loads(self.records.read_text(encoding='utf-8'))
            source = repo / 'content/learning-pages'
            source.mkdir(parents=True)
            catalogue = []
            for index, record in enumerate(records):
                record.update({'category': 'Synthetic learning', 'review_reason': 'Synthetic review fixture',
                               'status': 'approved-for-publication',
                               'related_slugs': [records[(index + offset) % 100]['slug'] for offset in (1, 2, 3)]})
                record['problem'] += ' ' + ' '.join(['Synthetic evidence and learning context.'] * 20)
                record['application'] += ' ' + ' '.join(['Synthetic workplace practice and reflection.'] * 20)
                (source / (record['id'] + '.json')).write_text(json.dumps(record), encoding='utf-8')
                route = v.PREFIX + record['slug'] + '/'
                target = native / route.strip('/') / 'index.html'
                catalogue.append({'id': record['id'], 'route': route, 'canonical': v.HOST + route,
                                  'content_sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
            data = native / 'assets/data'
            data.mkdir(parents=True)
            (data / 'learning-pages.json').write_text(json.dumps({'pages': catalogue}), encoding='utf-8')
            parent = native / 'learning-and-capability/index.html'
            parent.write_text(f'''<!doctype html><html lang="en-GB"><head><title>Team learning</title><meta name="robots" content="index, follow"><meta name="description" content="Team learning"><link rel="canonical" href="{v.HOST + v.PREFIX}"></head><body><a class="skip-link" href="#main-content">Skip</a><main id="main-content"><h1>Team learning</h1><!-- PSTA_LEARNING_HUB --><section><a href="{v.HUB}">Public hub callout</a></section><!-- /PSTA_LEARNING_HUB --></main></body></html>''', encoding='utf-8')
            for route in ('', 'community/case-clinics', 'community/bring-a-case'):
                target = native / route / 'index.html'
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text('<html><body><main><h1>Synthetic native page</h1></main></body></html>', encoding='utf-8')
            sitemap = native / 'sitemap.xml'
            sitemap.write_text(sitemap.read_text(encoding='utf-8').replace('</urlset>', f'<url><loc>{v.HOST}/</loc></url></urlset>'), encoding='utf-8')
            before = {p.relative_to(native): p.read_bytes() for p in native.rglob('*') if p.is_file()}
            result = subprocess.run([sys.executable, str(repo / 'scripts/build_learning_preview.py'),
                                     '--native', str(native), '--output', str(review), '--include-review'],
                                    capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((review / 'review-evidence/static-results.json').read_text(encoding='utf-8'))
            self.assertEqual(report['errors'], [])
            self.assertEqual(report['counts']['learning_pages_checked'], 100)
            self.assertNotIn('Public hub callout', (review / 'learning-and-capability/index.html').read_text(encoding='utf-8'))
            self.assertIn(v.HOST + '/', (review / 'sitemap.xml').read_text(encoding='utf-8'))
            for page in (review / 'learning-and-capability').glob('*/index.html'):
                self.assertIn('noindex, follow', page.read_text(encoding='utf-8'))
            self.assertEqual({p.relative_to(native): p.read_bytes() for p in native.rglob('*') if p.is_file()}, before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
