#!/usr/bin/env python3
"""Stage commission 04's learning pages inside the existing, fully assembled site.

Never invoked by the publishing workflow. --include-review is deliberately required.
The input records and generated pages contain public-source copy only.
"""
import argparse
import csv
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import quote, urlsplit

HOST = 'https://www.publicservicetransformation.org'
PREFIX = '/learning-and-capability/'
HUB = PREFIX + 'explore/'
TODAY = '2026-12-01'
SOURCE_LABELS = {
    '/learning-and-capability/':'The twelve-week team programme',
    '/programmes/commissioning-ten-step-introduction/':'Commissioning: a ten-step introduction',
    '/programmes/national-commissioning-academy/':'The National Commissioning Academy',
    '/programmes/commissioning-simulation/':'Commissioning simulation',
    '/programmes/commissioning-and-innovation/':'Commissioning and innovation',
    '/programmes/contract-management-development/':'Contract management development',
    '/programmes/leading-transformation/':'Leading Transformation',
    '/systems-leadership-academy/':'The Systems Leadership Academy',
    '/transformation-academies/':'Transformation academies',
    '/programmes/place-based-academies/':'Place-based academies',
    '/lgr-academy/':'The LGR Academy',
    '/devolution-academy/':'The Devolution Academy',
    '/tools/commissioning-compass/':'The Commissioning Compass',
    '/tools/commissioning-compass/workspace/':'Use the Commissioning Compass',
    '/tools/compass-v2-beta/':'Compass v2 beta',
    '/tools/smart-compass/':'smartCompass',
    '/tools/smart-compass/workspace/':'Use smartCompass',
}

def esc(value):
    return html.escape(str(value), quote=True)

def route(page):
    return PREFIX + page['slug'] + '/'

def render_list(items):
    return '<ul>' + ''.join('<li>' + esc(x) + '</li>' for x in items) + '</ul>'

def paragraph(value):
    return '<p>' + esc(value) + '</p>'

def section(title, body):
    return '<section><h2>' + esc(title) + '</h2>' + body + '</section>'

def main_html(p, by_slug):
    contact=p.get('enquiry_email','david.mason@publicservicetransformation.org')
    assert contact in {'david.mason@publicservicetransformation.org','sarah.johnston@publicservicetransformation.org'}
    name=p.get('enquiry_name','David Mason')
    prompts='Learning reference: '+p['id']+'\nLearning question: '+p['question']+'\n\nThe practical change or decision:\n\nWhat participants need to learn:\n\nA live work example we could use:\n\nParticipants and sponsor:\n\nTiming and access requirements:\n'
    enquiry = 'mailto:'+contact+'?subject=' + quote('Learning enquiry ' + p['id'] + ': ' + p['title'])+'&body='+quote(prompts,safe='')
    primary=p.get('primary_action')
    if primary:
        assert primary['href']=='/tools/commissioning-compass/workspace/'
        primary_html='<p><a class="button learning-tool" href="'+esc(primary['href'])+'">'+esc(primary['label'])+'</a></p>'
    else:
        primary_html='<p><a class="button learning-enquiry" data-learning-id="' + esc(p['id']) + '" href="' + esc(enquiry) + '">Discuss this learning with the PSTA</a></p>'
    blocks = ['<main id="main-content" class="learning-page" tabindex="-1">',
        '<nav aria-label="Breadcrumb"><a href="/">Home</a> / <a href="' + PREFIX + '">Learning and capability</a> / <a href="' + HUB + '">Explore learning</a></nav>',
        '<aside class="learning-review" aria-label="Review status"><strong>Review copy – proposed learning application.</strong> This page is staged for review. The scope and exercises below are a design to discuss, subject to agreement with the PSTA. It is not an open course booking.</aside>',
        '<p class="eyebrow">' + esc(p['category']) + '</p><h1>' + esc(p['title']) + '</h1>',
        '<p class="learning-question">' + esc(p['question']) + '</p>',
        paragraph(p['description']),
        primary_html,
        section('Who this learning is for', paragraph(p['audience']) + paragraph(p['problem'])),
        section('What participants would demonstrate', render_list(p['outcomes'])),
        section('Learning design to discuss', ''.join('<h3>' + esc(x['title']) + '</h3>' + paragraph(x['description']) for x in p['content'])),
        section('What you would take back to work', paragraph(p['artefact']) + paragraph(p['application'])),
        section('Delivery, time, and preparation', '<dl><dt>Route</dt><dd>' + esc(p['format']) + '</dd><dt>Time</dt><dd>' + esc(p['time']) + '</dd><dt>Preparation</dt><dd>' + esc(p['prerequisites']) + '</dd></dl>' + paragraph('For a commissioned team programme, the sponsor and the PSTA agree the live challenge, participants, learning design, delivery, fee, and timetable in writing. Open cohort programmes have their own application arrangements; an enquiry does not reserve a place. No qualification or accreditation is promised by this page.')),
        section('Basis for this learning', paragraph(p['proof']) + '<ul>' + ''.join('<li><a href="' + esc(u) + '">' + esc(SOURCE_LABELS.get(urlsplit(u).path,u)) + '</a></li>' for u in p['source_urls']) + '</ul>' + paragraph('Public programme information checked on 1 December 2026. It supports the subject and delivery route; the particular exercises and workplace outputs above need programme-owner review. Faculty and availability are agreed for the commissioned programme.')),
        section('Questions before you enquire', ''.join('<details><summary>' + esc(x['q']) + '</summary>' + paragraph(x['a']) + '</details>' for x in p['faqs'])),
        section('Related learning', '<ul>' + ''.join('<li><a href="' + route(by_slug[s]) + '">' + esc(by_slug[s]['title']) + '</a></li>' for s in p['related_slugs']) + '</ul>'),
        section('Work through a live case', paragraph('For a facilitated conversation around one case with colleagues, explore the PSTA case clinic format. Agree the scope, facilitator, dates, and fee before booking.') + '<p><a href="/community/case-clinics/">See the case clinic format</a> · <a href="/community/bring-a-case/">Prepare a clinic request</a></p>'),
        section('Discuss the fit', paragraph('Tell '+name+' what you are trying to change, who needs to learn, the decision they need to make, and the time available. Ask for the appropriate programme or a written bespoke proposal. Include reference ' + p['id'] + ' so the enquiry can be attributed to this learning application.') + '<p><a class="button learning-enquiry" data-learning-id="' + esc(p['id']) + '" href="' + esc(enquiry) + '">Enquire about ' + esc(p['title'].lower()) + '</a></p>'),
        '</main>']
    return '\n'.join(blocks)

def page_shell(shell, title, description, canonical, main, page_id):
    text = re.sub(r'<main\b[\s\S]*?</main>', lambda _: main, shell, count=1, flags=re.I)
    text = re.sub(r'<title>[\s\S]*?</title>', lambda _: '<title>' + esc(title + ' | the PSTA') + '</title>', text, count=1, flags=re.I)
    # Replace metadata and structured data inherited from the source offer.
    text = re.sub(r'<meta\b[^>]*(?:name=[\"\x27](?:description|robots|twitter:[^\"\x27]+)[\"\x27]|property=[\"\x27](?:og|twitter):[^\"\x27]+[\"\x27])[^>]*>', '', text, flags=re.I)
    text = re.sub(r'<link\b[^>]*rel=[\"\x27]canonical[\"\x27][^>]*>', '', text, flags=re.I)
    text = re.sub(r'<script\b[^>]*type=[\"\x27]application/ld\+json[\"\x27][^>]*>[\s\S]*?</script>', '', text, flags=re.I)
    schema = {'@context':'https://schema.org', '@type':'WebPage', 'name':title, 'description':description, 'url':canonical, 'inLanguage':'en-GB', 'isPartOf':{'@type':'WebSite', 'name':'the Public Service Transformation Academy', 'url':HOST + '/'}}
    metadata = '<meta name="description" content="' + esc(description) + '"><meta name="robots" content="noindex, follow"><link rel="canonical" href="' + esc(canonical) + '"><meta property="og:title" content="' + esc(title) + '"><meta property="og:description" content="' + esc(description) + '"><meta property="og:url" content="' + esc(canonical) + '"><script type="application/ld+json">' + json.dumps(schema, ensure_ascii=False).replace('<', '\\u003c') + '</script><link rel="stylesheet" href="/assets/css/learning-review.css">'
    text = text.replace('</head>', metadata + '</head>')
    text = text.replace('</body>', '<script src="/assets/js/learning-enquiries.js" defer data-learning-id="' + esc(page_id) + '"></script></body>')
    # Keep the template's skip link target correct even when its previous id differs.
    def fix_skip(match):
        anchor = match.group(0)
        return re.sub(r'href=[\"\x27]#[^\"\x27]*[\"\x27]', 'href="#main-content"', anchor) if re.search(r'class=[\"\x27][^\"\x27]*skip', anchor) else anchor
    text = re.sub(r'<a\b[^>]*>', fix_skip, text)
    return text.replace('<span>National Commissioning Academy', '<span>The National Commissioning Academy')

def write_assets(site, css_name='learning-review.css'):
    css = site / 'assets/css' / css_name
    css.parent.mkdir(parents=True, exist_ok=True)
    css.write_text('''.learning-page{max-width:74rem;margin:auto;padding:clamp(1rem,4vw,3rem)}.learning-page h1,.learning-page h2,.learning-page h3{max-width:none;overflow-wrap:break-word}.learning-page p,.learning-page li,.learning-page dd{max-width:72ch}.learning-page section{margin:2.5rem 0}.learning-page .learning-review{background:#fff3d5;color:#322400;border-left:.3rem solid #845900;padding:1rem;margin:1.5rem 0}.learning-page a{overflow-wrap:anywhere}.learning-page a:focus-visible,.learning-page summary:focus-visible{outline:3px solid #005e80;outline-offset:4px}.learning-page details{padding:.8rem 0;border-bottom:1px solid #999}.learning-page summary{cursor:pointer;font-weight:600}.learning-page dt{font-weight:700;margin-top:1rem}.learning-page dd{margin-left:0}.learning-index{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr));gap:1.25rem}.learning-index li{border:1px solid #c5c5c5;padding:1rem}.learning-question{font-size:1.25rem;font-weight:600}.learning-page img{max-width:100%}@media(max-width:38rem){.learning-page{padding:1rem}.learning-page h1{font-size:2rem}.learning-page nav{overflow-wrap:anywhere}}''', encoding='utf-8')
    js = site / 'assets/js/learning-enquiries.js'
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text("""'use strict';
// Local events only: no network request, personal data, cookies, or new tracker.
// A click is an enquiry intent, never a sent email or a qualified order.
document.querySelectorAll('.learning-enquiry').forEach(function (link) {
  link.addEventListener('click', function () {
    window.dispatchEvent(new CustomEvent('psta-learning-enquiry-intent', {
      detail: { learningId: link.dataset.learningId, route: location.pathname }
    }));
  });
});
""", encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--include-review', action='store_true')
    args = parser.parse_args()
    if not args.include_review:
        raise SystemExit('Review pages require explicit --include-review; publication is not enabled.')
    pages = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(args.records.glob('*.json'))] if args.records.is_dir() else json.loads(args.records.read_text(encoding='utf-8'))
    if len(pages) != 100 or len({p['slug'] for p in pages}) != 100:
        raise SystemExit('Exactly 100 unique page records are required.')
    by_slug = {p['slug']:p for p in pages}
    for p in pages:
        required = ['id','slug','title','description','category','question','audience','problem','outcomes','content','artefact','application','format','time','prerequisites','proof','source_urls','faqs','related_slugs','review_reason']
        if any(not p.get(k) for k in required):
            raise SystemExit('Incomplete record: ' + str(p.get('id')))
        if any(s not in by_slug for s in p['related_slugs']):
            raise SystemExit('Unknown related learning: ' + p['id'])
        if not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', p['slug']):
            raise SystemExit('Unsafe route: ' + p['id'])
    collisions = [str(args.site / route(p).strip('/') / 'index.html') for p in pages if (args.site / route(p).strip('/') / 'index.html').exists()]
    if collisions:
        raise SystemExit('Use a fresh native assembly; existing routes will not be overwritten: ' + ', '.join(collisions[:3]))
    source = args.site / 'learning-and-capability/index.html'
    shell = source.read_text(encoding='utf-8')
    if not re.search('<main\\b', shell, re.I):
        raise SystemExit('The assembled native learning page must contain main.')
    args.evidence.mkdir(parents=True, exist_ok=True)
    manifest = []
    for p in pages:
        target = args.site / route(p).strip('/') / 'index.html'
        if target.exists():
            raise SystemExit('Refusing to overwrite an existing route: ' + str(target))
        target.parent.mkdir(parents=True, exist_ok=True)
        text = page_shell(shell, p['title'], p['description'], HOST + route(p), main_html(p, by_slug), p['id'])
        target.write_text(text, encoding='utf-8')
        manifest.append({'id':p['id'], 'title':p['title'], 'intent':p['question'], 'audience':p['audience'], 'category':p['category'], 'canonical':HOST + route(p), 'preview_route':route(p), 'status':'review-needed', 'indexable':False, 'review_reason':p['review_reason'], 'sources':p['source_urls'], 'evidence_checked_on':TODAY, 'sha256':hashlib.sha256(text.encode()).hexdigest(), 'consulting_boundary':'Participant learning and workplace practice; no consulting implementation sold.', 'search_evidence':'Public programme vocabulary and buyer questions; no private search-query or volume data verified.'})
    categories = sorted({p['category'] for p in pages})
    body = '<main id="main-content" class="learning-page" tabindex="-1"><nav aria-label="Breadcrumb"><a href="' + PREFIX + '">Learning and capability</a></nav><h1>Explore learning with the PSTA</h1><p>100 proposed learning applications for programme-owner review. These are enquiry pages within established learning routes. No new course dates, prices, or enrolment are promised.</p><p>All pages remain staged and noindex.</p><nav aria-label="Learning topics"><ul>' + ''.join('<li><a href="#topic-' + str(i) + '">' + esc(cat) + '</a></li>' for i, cat in enumerate(categories)) + '</ul></nav>'
    for i, category in enumerate(categories):
        body += '<section id="topic-' + str(i) + '"><h2>' + esc(category) + '</h2><ul class="learning-index">' + ''.join('<li><a href="' + route(p) + '">' + esc(p['title']) + '</a><p>' + esc(p['question']) + '</p><small>' + esc(p['id']) + ' · Review needed</small></li>' for p in pages if p['category'] == category) + '</ul></section>'
    body += '</main>'
    hubfile = args.site / HUB.strip('/') / 'index.html'
    hubfile.parent.mkdir(parents=True, exist_ok=True)
    hubfile.write_text(page_shell(shell, 'Explore learning with the PSTA', 'Find a learning application for your public-service challenge, with concrete practice, workplace outputs, and an enquiry route for a sponsor-agreed programme.', HOST + HUB, body, 'learning-hub'), encoding='utf-8')
    # Link the review hub from the native parent only in this isolated preview.
    source.write_text(shell.replace('</main>', '<section class="learning-review"><h2>Review the learning applications</h2><p><a href="' + HUB + '">Explore the 100 staged learning pages</a></p></section></main>'), encoding='utf-8')
    write_assets(args.site)
    # Preview protection applies to every HTML page, without altering production source.
    for preview_html in args.site.rglob('*.html'):
        preview_text = preview_html.read_text(encoding='utf-8')
        preview_text = re.sub(r'<meta\b[^>]*name=[\"\x27]robots[\"\x27][^>]*>', '', preview_text, flags=re.I)
        preview_html.write_text(preview_text.replace('</head>', '<meta name="robots" content="noindex, follow"></head>'), encoding='utf-8')
    (args.site / 'robots.txt').write_text('User-agent: *\nDisallow: /\n', encoding='utf-8')
    # Existing approved sitemap remains untouched; review routes never enter it.
    (args.evidence / 'intent-evidence-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (args.evidence / 'page-review-register.csv').open('w', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=['id','title','preview_route','status','review_reason'])
        writer.writeheader()
        writer.writerows({k:m[k] for k in writer.fieldnames} for m in manifest)
    print(json.dumps({'pages':len(pages), 'hub':HUB, 'status':'staged-only', 'manifest':str(args.evidence / 'intent-evidence-manifest.json')}))

if __name__ == '__main__':
    main()
