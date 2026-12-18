#!/usr/bin/env python3
"""Add the public practice library inside the existing Pages build."""
import html
import json
import os
from pathlib import Path
from editorial_fit import check_practice
import re
import shutil
import sys
from urllib.parse import quote
from practice_schema import load, safe_url, source_key, validate_collections, validate_questions, text

BASE = '/community/practice/'
CANONICAL = 'https://www.publicservicetransformation.org'
REPO = Path(__file__).resolve().parents[1]
CONTENT = REPO / 'content/practice'
e = html.escape

def resource_link(r):
    return BASE + 'resources/' + r['id'] + '/'

def render(root, include_prevention=False):
    records = load(CONTENT / 'resources.json')
    collections = validate_collections(json.loads((CONTENT / 'collections.json').read_text(encoding='utf-8-sig')), records)
    by_id = {r['id']: r for r in records}
    by_url = {source_key(r['url']): r for r in records}
    question_path = CONTENT / 'questions.json'
    questions = validate_questions(json.loads(question_path.read_text(encoding='utf-8-sig')), records) if question_path.exists() else []
    check_practice(records, questions)
    by_question = {q['id']:q for q in questions}
    collection_question_path=CONTENT/'collection-questions.json'
    collection_questions=json.loads(collection_question_path.read_text(encoding='utf-8')) if collection_question_path.exists() else {}
    for collection_id, links in collection_questions.items():
        if collection_id not in {c['id'] for c in collections} or not isinstance(links,list):raise ValueError('Unknown collection question group')
        for link in links:
            if set(link)!={'id','reason'} or link['id'] not in by_question:raise ValueError('Unknown or private collection question fields')
            text(link['reason'],'collection question reason')
    template = (root / 'community/index.html').read_text(encoding='utf-8')
    template = template.replace('href="/community/" aria-current="page">Community', 'href="/community/">Community', 1)
    if not re.search(r'<main\b[^>]*>.*?</main>', template, re.S):
        raise ValueError('Existing community template is missing')
    # Own only this generated subtree. Remove withdrawn pages before rebuilding.
    subtree = root / BASE.strip('/')
    if subtree.exists():
        if subtree.is_symlink() or subtree.resolve().parent != (root / 'community').resolve():
            raise ValueError('Unsafe generated subtree')
        shutil.rmtree(subtree)
    assets = root / 'assets/practice-library'
    if assets.exists():
        if assets.is_symlink() or assets.resolve().parent != (root / 'assets').resolve():
            raise ValueError('Unsafe generated asset directory')
        shutil.rmtree(assets)
    assets.mkdir(parents=True, exist_ok=True)
    for filename in ('library.js', 'library.css', 'discussion-adapter.js'):
        shutil.copyfile(CONTENT / filename, assets / filename)
    (assets / 'resources.json').write_text(json.dumps(records, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    if questions:
        shutil.copyfile(CONTENT / 'questions.js', assets / 'questions.js')
        shutil.copyfile(CONTENT / 'question-match.mjs', assets / 'question-match.mjs')
        (assets / 'questions.json').write_text(json.dumps(questions, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    def page(route, title, body, script=False, description='Public resources, questions, and reading routes for public service practice.'):
        canonical = CANONICAL + route
        current = 'page' if route == BASE else 'location'
        out = template.replace(f'href="{BASE}">Knowledge base', f'href="{BASE}" aria-current="{current}">Knowledge base', 1)
        out = re.sub(r'<title>.*?</title>', '<title>' + e(title) + ' | the PSTA</title>', out, count=1, flags=re.S)
        out = re.sub(r'<link\b[^>]*rel=[\'"]canonical[\'"][^>]*>', '', out)
        out = re.sub(r'<meta\b[^>]*(?:property=[\'"]og:(?:url|title|description)[\'"]|name=[\'"]description[\'"])[^>]*>', '', out)
        out = re.sub(r'<script type="application/ld\+json">.*?</script>', '', out, flags=re.S)
        head = '<link rel="canonical" href="' + canonical + '"><meta name="description" content="' + e(description[:240],quote=True) + '"><link rel="stylesheet" href="/assets/practice-library/library.css">'
        if os.environ.get('PRACTICE_STAGING') == '1':
            head += '<meta name="robots" content="noindex,nofollow">'
        out = out.replace('</head>', head + '</head>', 1)
        crumb = '<nav class="practice-crumb" aria-label="Breadcrumb"><a href="/community/">Community</a> / <a href="' + BASE + '">Public service practice</a></nav>'
        out = re.sub(r'(<main\b[^>]*>).*?(</main>)', lambda m: m[1] + '<div class="practice-shell">' + crumb + body + '</div>' + m[2], out, count=1, flags=re.S)
        if script:
            filename = 'questions.js' if script == 'questions' else 'library.js?v=audience'
            out = out.replace('</body>', '<script type="module" src="/assets/practice-library/' + filename + '"></script></body>')
        target = root / route.strip('/') / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(out, encoding='utf-8')
    intro = '''<header class="practice-intro"><p class="practice-kicker">The Public Service Transformation Academy</p><h1>Public service practice</h1><p>Bring a decision, a difficulty, or a question about the work. Find public tools and reading, examine the conditions they depend on, and compare different accounts of what is happening.</p><div class="practice-actions"><a href="#catalogue">Find a resource</a><a href="#collections">Follow a reading route</a><a href="/community/case-clinics/">Discuss a live case</a></div></header>'''
    routes = '<section id="collections"><h2>Start with your situation</h2><div class="practice-collections">' + ''.join('<article><h3><a href="' + BASE + 'collections/' + e(c['id']) + '/">' + e(c['title']) + '</a></h3><p>' + e(c['question']) + '</p></article>' for c in collections) + '</div></section>'
    def filter_select(field, label, plural):
        values = {v for row in records for v in (row[field] if isinstance(row[field], list) else [row[field]])}
        if field == 'audience':
            # Historic records use both title case and lower case for the same role.
            choices = {}
            for value in sorted(values):
                name = value.strip()
                choices.setdefault(name.lower(), name[0].upper() + name[1:])
        else:
            choices = {v: v for v in values}
        options = [f'<option value="">All {plural}</option>']
        for value, name in sorted(choices.items()):
            options.append(f'<option value="{e(value)}">{e(name)}</option>')
        return f'<label>{label}<select name="{field}" aria-label="{label}">' + ''.join(options) + '</select></label>'

    selects = ''.join(filter_select(*field) for field in (
        ('topics', 'Topic', 'topics'),
        ('audience', 'Audience', 'audiences'),
        ('type', 'Resource type', 'resource types'),
        ('questions', 'Practical question', 'questions'),
        ('author', 'Author or contributor', 'authors and contributors'),
    ))
    filters = '<section id="catalogue"><h2>Find useful material</h2><form id="practice-filters" role="search"><div class="practice-filter-grid"><label>Search resources<input name="q" type="search" placeholder="Try power, demand, or commissioning" autocomplete="off"></label>' + selects + '<label>Order<select name="sort"><option value="relevance">Relevance</option><option value="recent">Recently added</option><option value="title">Title</option></select></label></div><div class="practice-actions"><button type="submit">Search</button><button type="reset">Reset filters</button><button type="button" id="saved-only" aria-pressed="false">Show saved</button></div></form><p id="practice-status" role="status" aria-live="polite">' + str(len(records)) + ' public resources. Filters and saved lists need JavaScript; every resource remains readable below.</p><div id="practice-results">' + ''.join(card(r) for r in records) + '</div></section>'
    saved = '''<section aria-labelledby="reading-heading"><h2 id="reading-heading">Your reading set</h2><p>Save a few links in this browser, then download or share the set. Clearing your browser data removes saved choices. Keep a downloaded copy if you want them elsewhere.</p><div class="practice-actions"><button id="export-reading" type="button">Download links</button><button id="share-reading" type="button">Copy set link</button><button id="clear-reading" type="button">Clear saved set</button></div><p id="reading-status" role="status"></p></section>'''
    recent = '<section><h2>Recently added to the catalogue</h2><p>Catalogue addition dates describe this edition, not when a source was written.</p><ul>' + ''.join('<li><a href="' + resource_link(r) + '">' + e(r['title']) + '</a> – added ' + e(r['added']) + '</li>' for r in sorted(records, key=lambda r: (r['added'], r['id']), reverse=True)[:6]) + '</ul></section>'
    qentry = '<section><h2>Practical answers</h2><p><a href="' + BASE + 'questions/">Find a practical answer</a>: time-pressed decisions, provider continuity, co-design, money, power, and the work that keeps coming back.</p></section>' if questions else ''
    guide_entry = '<section><h2><a href="/prevention/">Prevention and early intervention</a></h2><p>Choose an earlier intervention, test the financial case, or find evidence for a decision in your place. Includes a complete guide and editable workbook.</p></section>' if 'prevention-local-public-services' in by_id else ''
    page(BASE, 'Public service practice', intro + guide_entry + qentry + routes + filters + saved + recent + contribution(), True)
    for r in records:
        related = [x for x in records if x['id'] != r['id'] and set(x['topics']) & set(r['topics'])][:4]
        links = ''
        for rel in r['relationships']:
            target = by_url.get(source_key(rel['target']))
            label = rel.get('title') or (target['title'] if target else rel['target'])
            destination = resource_link(target) if target else rel['target']
            links += '<li>' + e(rel['kind'].capitalize()) + ': <a href="' + e(destination, quote=True) + '">' + e(label) + '</a> (<a href="' + e(rel['evidence'], quote=True) + '">relationship evidence</a>)</li>'
        for other in records:
            for rel in other['relationships']:
                if other['id'] != r['id'] and source_key(rel['target']) == source_key(r['url']):
                    links += '<li>Linked from <a href="' + resource_link(other) + '">' + e(other['title']) + '</a>, with the relationship ‘' + e(rel['kind']) + '’ (<a href="' + e(rel['evidence'], quote=True) + '">evidence</a>).</li>'
        body = '<article class="practice-resource"><p class="practice-kicker">' + e(r['type']) + '</p><h1>' + e(r['title']) + '</h1><p class="practice-lead">' + e(r['summary']) + '</p><p><a class="practice-source" href="' + e(r['url'], quote=True) + '">Read the original source</a></p><dl><dt>Author or credited contributor</dt><dd>' + e(', '.join(r['author'])) + '</dd><dt>Publisher or source organisation</dt><dd>' + e(r['organisation']) + '</dd><dt>Source publication or version</dt><dd>' + e(r['published'] or 'Not established from the inspected page') + '</dd><dt>Added to catalogue</dt><dd>' + e(r['added']) + '</dd><dt>Public link checked</dt><dd>' + e(r['verified']) + '</dd><dt>Access and reuse</dt><dd>' + e(r['access']) + ' The catalogue links to the source; reuse permissions remain with its owner.</dd></dl><h2>Use it when</h2><p>' + e(r['use']) + '</p><h2>Conditions and limits</h2><p>' + e(r['limits']) + '</p><h2>Questions it can help you explore</h2><ul>' + ''.join('<li><a href="' + BASE + '?questions=' + __import__('urllib.parse', fromlist=['quote']).quote(q) + '">' + e(q) + '</a></li>' for q in r['questions']) + '</ul><h2>Explore further</h2><p>' + ' · '.join('<a href="' + BASE + '?topics=' + __import__('urllib.parse', fromlist=['quote']).quote(t) + '">' + e(t) + '</a>' for t in r['topics']) + '</p>'
        if links:
            body += '<h2>Connections established by sources</h2><ul>' + links + '</ul>'
        audience_links = ', '.join(
            f'<a href="{BASE}?audience={quote(a.strip().lower(), safe="")}#catalogue">{e(a)}</a>' for a in r['audience']
        )
        body += '<h2>People and setting</h2><p>Credited authors or contributors: ' + ', '.join('<a href="' + BASE + '?author=' + quote(a) + '">' + e(a) + '</a>' for a in r['author']) + '.</p><p>Intended readers: ' + audience_links + '. Setting: ' + e(', '.join(r['setting'])) + '.</p>'
        body += '<h2>Read alongside</h2><p>These items share a practical subject. This grouping doesn’t claim a common lineage or agreement.</p><ul>' + ''.join('<li><a href="' + resource_link(x) + '">' + e(x['title']) + '</a></li>' for x in related) + '</ul><p><a href="' + BASE + 'contribute/?resource=' + r['id'] + '">Suggest a correction or share public experience of using this resource</a></p></article>'
        page(resource_link(r), r['title'], body, description=r['summary'])
    for c in collections:
        if any(i not in by_id for i in c['resources']):
            raise ValueError('Collection refers to a missing resource')
        body = '<article><h1>' + e(c['title']) + '</h1><p class="practice-lead">' + e(c['question']) + '</p>' + ''.join('<p>' + e(p) + '</p>' for p in c['argument']) + '<h2>A route through the material</h2><ol class="practice-sequence">' + ''.join('<li><h3><a href="' + resource_link(by_id[i]) + '">' + e(by_id[i]['title']) + '</a></h3><p>' + e(reason) + '</p></li>' for i, reason in zip(c['resources'], c['reasons'])) + '</ol><h2>Try this in the work</h2><p>' + e(c['next']) + '</p><p><a href="/community/case-clinics/">Bring differing accounts to a facilitated case clinic</a></p></article>'
        if collection_questions.get(c['id']):
            body=body.replace('</article>','<h2>Related practical answers</h2><ul>' + ''.join('<li><a href="' + BASE + 'questions/' + link['id'] + '/">' + e(by_question[link['id']]['question']) + '</a><p>' + e(link['reason']) + '</p></li>' for link in collection_questions[c['id']]) + '</ul></article>')
        page(BASE + 'collections/' + c['id'] + '/', c['title'], body, description=c['question'])
    page(BASE + 'contribute/', 'Contribute to public service practice', '<h1>Contribute to public service practice</h1>' + contribution(True))
    if questions:
        qcards = ''.join('<article class="practice-card"><h2><a href="' + BASE + 'questions/' + q['id'] + '/">' + e(q['question']) + '</a></h2><p>' + e(q['answer'][0]) + '</p><p class="practice-meta">' + e(q['jurisdiction']) + '</p></article>' for q in questions)
        topics = sorted({t for q in questions for t in q['topics']})
        qform = '<form id="question-filters" role="search"><div class="practice-filter-grid"><label>What is happening?<input name="q" type="search" placeholder="Try provider, equality, or co-design"></label><label>Topic<select name="topic" aria-label="Topic"><option value="">All topics</option>' + ''.join('<option>' + e(t) + '</option>' for t in topics) + '</select></label></div><div class="practice-actions"><button type="submit">Find answers</button><button type="reset">Reset</button></div></form><p id="question-status" role="status">' + str(len(questions)) + ' practical answers. All are readable below without JavaScript.</p>'
        page(BASE + 'questions/', 'Practical questions', '<h1>What do I do now?</h1><p class="practice-lead">Specific problems from commissioning, transformation, and systems change. Each answer starts with a move you can make, identifies the work and authority it needs, and points to public sources.</p><p>Check the jurisdiction and source date. A practical answer doesn’t transfer a statutory duty, decision right, or professional responsibility to the library.</p>' + qform + '<div id="question-results">' + qcards + '</div>', 'questions')
        by_question = {q['id']: q for q in questions}
        for q in questions:
            sources = '<ol>' + ''.join('<li><a href="' + e(s['url'], quote=True) + '">' + e(s['title']) + '</a> – checked ' + e(s['checked']) + ('<p class="practice-meta">' + e(s['verification']) + '</p>' if s.get('verification') else '') + '</li>' for s in q['sources']) + '</ol>'
            catalogue = [by_url[source_key(s['url'])] for s in q['sources'] if source_key(s['url']) in by_url]
            neighbours = q['related'] or [other['id'] for other in questions if other['id'] != q['id'] and set(other['topics']) & set(q['topics'])][:3]
            body = '<article class="practice-resource"><p><a href="' + BASE + 'questions/">All practical questions</a></p><h1>' + e(q['question']) + '</h1><p class="practice-meta">' + e(q['jurisdiction']) + ' · editorial source review ' + e(q['reviewed']) + '</p>' + ''.join('<p>' + e(p) + '</p>' for p in q['answer']) + '<h2>Sources and help</h2>' + sources
            if catalogue:
                body += '<h2>Read with context and limits</h2><ul>' + ''.join('<li><a href="' + resource_link(r) + '">' + e(r['title']) + '</a></li>' for r in catalogue) + '</ul>'
            body += '<h2>Related situations</h2><ul>' + ''.join('<li><a href="' + BASE + 'questions/' + i + '/">' + e(by_question[i]['question']) + '</a></li>' for i in neighbours) + '</ul>' + practical_help(q['id']) + '<p><a href="' + BASE + 'contribute/">Correct this answer or suggest public practice evidence</a></p></article>'
            page(BASE + 'questions/' + q['id'] + '/', q['title'], body, description=q['answer'][0])
    page(BASE + 'coverage/', 'About this edition', '<h1>About this edition</h1><p>This is an initial catalogue of ' + str(len(records)) + ' inspected public resources, with ' + str(len(collections)) + ' reading routes. It isn’t the full historic archive.</p>' + (CONTENT / 'coverage-public.html').read_text(encoding='utf-8'))
    # Add a discoverable route without replacing the existing community content.
    community = root / 'community/index.html'
    existing = community.read_text(encoding='utf-8')
    marker = '<section class="section practice-entry"><h2>Public service practice</h2><p><a href="' + BASE + '">Find public tools, reading, and practical questions</a>, then bring your experience to a case clinic or suggest a contribution.</p></section>'
    if 'class="section practice-entry"' not in existing:
        community.write_text(existing.replace('</main>', marker + '</main>', 1), encoding='utf-8')
    sitemap = root / 'sitemap.xml'
    if sitemap.exists():
        xml = sitemap.read_text(encoding='utf-8')
        xml = re.sub(r'<url>\s*<loc>' + re.escape(CANONICAL + BASE) + r'.*?</url>', '', xml, flags=re.S)
        existing_urls = set(re.findall(r'<loc>(.*?)</loc>', xml))
        new_urls = [CANONICAL + '/' + p.parent.relative_to(root).as_posix() + '/' for p in (root / BASE.strip('/')).rglob('index.html')]
        xml = xml.replace('</urlset>', ''.join('<url><loc>' + u + '</loc></url>' for u in sorted(new_urls) if u not in existing_urls) + '</urlset>')
        sitemap.write_text(xml, encoding='utf-8')
    if include_prevention:
        from prevention_guide import render as render_prevention
        render_prevention(root, page, records)
    print('Practice library: ' + str(len(records)) + ' resources; ' + str(len(collections)) + ' collections')

def card(r):
    return '<article class="practice-card"><p class="practice-kicker">' + e(r['type']) + '</p><h3><a href="' + resource_link(r) + '">' + e(r['title']) + '</a></h3><p>' + e(r['summary']) + '</p><p class="practice-meta">' + e(r['organisation']) + '</p></article>'

def practical_help(question_id):
    # Selected follow-on support, after the answer and sources. Urgent care,
    # legal, and safety questions retain their operational escalation routes.
    clinics = {
        'commissioning-assessment-disagreement', 'systems-different-service-purposes',
        'systems-challenge-the-boundary', 'systems-shared-decision-no-authority',
        'unowned-partnership-decision', 'commissioning-partnership-no-decisions',
        'systems-peer-support-when-practice-is-lonely', 'codesign-decision-rights',
        'systems-co-design-after-decisions',
    }
    team_learning = {
        'systems-leadership-training-system-change',
        'consultant-method-without-capability', 'systems-commissioning-an-inquiry',
    }
    prevention = {
        'asked-for-guaranteed-prevention-saving': 'financial-case',
        'commissioning-prevention-six-month-savings': 'worked-housing-example',
        'commissioning-cross-budget-benefits': 'joint-funding',
        'business-case-savings-moved': 'reach-and-displacement',
    }
    if question_id in prevention:
        return '<aside class="practice-contribute"><h2>Test the prevention case</h2><p><a href="/prevention/' + prevention[question_id] + '/">Use the corresponding prevention practice note</a> and the <a href="/prevention/#downloads">editable field workbook</a> with the people who hold the budgets.</p></aside>'
    if question_id in clinics:
        return '<aside class="practice-contribute" aria-labelledby="practice-help-heading"><h2 id="practice-help-heading">Work on this with colleagues</h2><p><a href="/community/case-clinics/">Read the case-clinic format and request process</a>. A case-holder brings a question they can act on, and colleagues examine the evidence and differing accounts. The page also has host and participant guides for your group.</p><p>A facilitated session needs an agreed scope, date, format, and fee. Its request route prepares an email for you to review and send. Leave identifying case details out of the enquiry.</p></aside>'
    if question_id in team_learning:
        return '<aside class="practice-contribute" aria-labelledby="practice-help-heading"><h2 id="practice-help-heading">A programme around your team’s work</h2><p>If you’re considering a team programme around a real service change, <a href="/learning-and-capability/">read about the twelve-week team learning programme</a>. Eight to twelve people work on one change, with time to test ideas and a sponsor who can secure access and decisions.</p><p>Use the page’s contact route to discuss fit, scope, time, and fees. This is a programme enquiry; availability and arrangements need agreeing with the PSTA.</p></aside>'
    return ''

def contribution(full=False):
    body = '<section class="practice-contribute"><h2>Contribute or ask for peer help</h2><p>Suggest a public resource, correct an attribution, report a broken link, or describe experience of using an approach. <a href="/contribute/">Use the PSTA’s existing contribution route</a>. Proposals go to the editorial team for review; nothing is published automatically.</p><p><a href="/community/case-clinics/">Case clinics</a> offer a facilitated conversation about a live difficulty. Practitioner groups are in development; this library doesn’t have a discussion forum.</p>'
    if full:
        body += '<h2>What to include</h2><p>Give the public URL, title, credited author, the question it addresses, and what a practitioner can do with it. For a correction, identify the resource and the evidence for the change. Say if you’re connected to the author, organisation, or commercial offer.</p><h2>Permissions and personal information</h2><p>Send public links first. Don’t include learner details, assessment answers, identifying client information, or confidential cases. Establish consent and reuse permissions before proposing text, images, or recordings. Public access doesn’t grant permission to reproduce a work.</p><h2>Disagreement and moderation</h2><p>Challenge claims with sources and describe the conditions in which an approach helped or failed. Address the work without attacking a person. The PSTA decides whether to publish, edit, update, or remove a contribution under its existing contribution rules. A correction request isn’t a guarantee of publication.</p><h2>Accessibility, safeguarding, and removal</h2><p>Tell the team about an inaccessible format, missing attribution, harmful disclosure, or permission dispute. Use the contact on the existing contribution page. Don’t send sensitive evidence through an open discussion. These are editorial proposals for the library, subject to the PSTA’s approval; no new safeguarding service is offered.</p><p><a href="/contribute/">Read the current rules and contact the team</a>. This opens an existing page; it doesn’t submit a message.</p>'
    return body + '<p><a href="' + BASE + 'coverage/">Source coverage and the limits of this edition</a></p></section>'

if __name__ == '__main__':
    render(Path(sys.argv[1]), include_prevention=True)
