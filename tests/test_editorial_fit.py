"""Destination decisions must survive the next rebuild, import and webhook."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from editorial_fit import check_news, check_practice, check_source, read
from build_news import load_items, parse_front_matter
from practice_schema import load
import news_from_issue
import send_news_webhook


class AdmissionTests(unittest.TestCase):
    review = dict(service_decision='Housing officers deciding what weekly repayment to agree',
                  source_evidence='The worked example traces displacement of current rent')

    def test_news_requires_a_decision_and_separate_evidence(self):
        path = Path('2017-01-01-backdated-item.md')
        for bad in ({}, dict(service_decision='Of interest to commissioners'),
                    dict(self.review, source_evidence=self.review['service_decision']),
                    dict(self.review, source_evidence='This is relevant to public service leaders')):
            with self.assertRaises(ValueError):
                check_news(path, bad, 'What does this mean for commissioners?')
        check_news(path, self.review, 'A worked example.')

    def test_retitle_and_aliases(self):
        for url in ['https://dx.doi.org/10.1108/k-02-2026-0394?utm_source=feed',
                    'https://doi.org/10.1108%2FK-02-2026-0394#article',
                    '/news/who-defines-the-system-a-paper-on-reflexive-systems-practice/',
                    *read('psta-withdrawals.json')['withdrawn_news'][0]['aliases']]:
            with self.assertRaises(ValueError):
                check_news(Path('new-name.md'), self.review, 'Read [this paper](' + url + ')')
        for row in read('psta-withdrawals.json')['withdrawn_resources']:
            with self.assertRaises(ValueError):
                check_source('Renamed', row['url'].rstrip('/') + '?utm_medium=email')
            with self.assertRaises(ValueError):
                check_source(row['title'], 'https://example.org/another-copy')

    def test_catalogue_and_links(self):
        records = load(ROOT / 'content/practice/resources.json')
        check_practice(records, json.loads((ROOT / 'content/practice/questions.json').read_text()))
        new = dict(records[0], url='https://example.org/new')
        with self.assertRaises(ValueError):
            check_practice([new], [])
        with self.assertRaises(ValueError):
            check_practice([], [{'sources':[{'title':'Another name', 'url':read('psta-withdrawals.json')['withdrawn_resources'][0]['url']}]}])

    def test_queue_and_archive(self):
        for item in load_items(ROOT / 'content/news'):
            check_source(item.title, item.url, item.body)
        for row in json.loads((ROOT / 'editorial/social-queue.json').read_text()):
            check_source(row['title'], row['url'], row['post'])
        with (ROOT / 'editorial/newsletter-queue.csv').open() as handle:
            for row in csv.DictReader(handle):
                check_source(row['title'], row['url'])

    def test_issue_before_write_and_webhook_before_delivery(self):
        import os
        with tempfile.TemporaryDirectory() as temp:
            wd = Path.cwd()
            try:
                os.chdir(temp)
                event = Path('event.json')
                story = '### Public title\nRepayments\n### Summary\nHousing\n### Full story\nCheck the repayment with the tenant.'
                event.write_text(json.dumps({'issue': {'body': story}}))
                with patch.object(sys, 'argv', ['news_from_issue.py', str(event)]):
                    with self.assertRaises(ValueError):
                        news_from_issue.main()
                    self.assertFalse(Path('content/news').exists())
                    story += '\n### Service decision\n' + self.review['service_decision']
                    story += '\n### Source evidence\n' + self.review['source_evidence']
                    event.write_text(json.dumps({'issue': {'body': story}}))
                    write = Path.write_text
                    with patch.object(Path, 'write_text', autospec=True,
                                      side_effect=lambda p, data, **kw: None if p.is_absolute() else write(p, data, **kw)):
                        news_from_issue.main()
                p, = Path('content/news').glob('*.md')
                meta, body = parse_front_matter(p)
                check_news(p, meta, body)
                self.assertNotIn(self.review['service_decision'], body)
                p.write_text(p.read_text() + '\nhttps://doi.org/10.1108/K-02-2026-0394')
                with patch.object(send_news_webhook, 'changed_news_files', return_value=[p]), patch.object(send_news_webhook, 'urlopen') as send:
                    with self.assertRaises(ValueError):
                        send_news_webhook.main()
                    send.assert_not_called()
            finally:
                os.chdir(wd)
