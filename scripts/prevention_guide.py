"""Render the PSTA prevention guide using the practice library's page shell."""
from collections import defaultdict
from html import escape
import json
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = '/prevention/'
KNOWLEDGE = '/community/practice/'
SOURCE = Path(__file__).resolve().parents[1] / 'content' / 'prevention'
RQ = 'https://redquadrant.com/prevention/'
TITLE = 'Prevention and early intervention in local public services'
DOWNLOAD = '/assets/prevention/'
PREFIX = '2026-12-12 The Public Service Transformation Academy prevention and early intervention '
SUFFIX = ' v0.03 BT'
GROUP_INTRO = {
    'start': 'Choose a harm, an opportunity to act, and the partners with the power to change it.',
    'methods': 'Practical ways to study demand, share decisions, and learn where a service loses sight of a resident.',
    'decisions': 'For a team or a finance committee deciding whether a change is worth making and how to judge what happens.',
    'people': 'Earlier help across childhood, adulthood, and later life. Each chapter identifies an action, its evidence, and what to check locally.',
    'place': 'The conditions people live in, the services they use, and the powers a place can bring to bear.',
    'archive': 'What can still be learned from the PSTA’s former WordPress site, with routes back to the original evidence.',
    'commission': 'Define a manageable commission, understand the published experience behind it, and find support for a live decision.',
}
RELATED = {
    'start': ['follow-a-request','choosing-preventable-harm','joint-funding'],
    'methods': ['first-month','reach-and-displacement','commissioning-support'],
    'decisions': ['worked-housing-example','financial-case','resident-decisions'],
    'people': ['change-a-recurring-barrier','evidence-and-comparison','archive-asking-for-help'],
    'place': ['follow-a-request','reach-and-displacement','financial-case'],
    'archive': ['archive-research','evidence-and-comparison','first-month'],
    'commission': ['joint-funding','first-month','financial-case'],
}

def link(url, label):
    return '<a href="' + escape(url, quote=True) + '">' + escape(label) + '</a>'

def route(row):
    return ROOT + row['slug'] + '/'

def render(root, page, records):
    rows = json.loads((SOURCE / 'chapters.json').read_text())
    groups = defaultdict(list)
    by_slug = {r['slug']: r for r in rows}
    if len(by_slug) != len(rows):
        raise ValueError('Duplicate prevention chapter slug')
    record_by_url = {r['url']:r for r in records}
    def source_url(url):
        if 'wp-content/' in url:
            return KNOWLEDGE + 'resources/' + record_by_url[url]['id'] + '/'
        return url
    for r in rows:
        groups[(r['section'],r['group'])].append(r)
    def chapter_links(slugs):
        return '<ul>' + ''.join('<li>' + link(route(by_slug[s]),by_slug[s]['title']) + '</li>' for s in slugs if s in by_slug) + '</ul>'
    def guide_page(path,title,body,description):
        page(path,title,'<div class="prevention-guide">'+body+'</div>',description=description)
        file = root / path.strip('/') / 'index.html'
        html = file.read_text()
        html = html.replace('</head>', '<link rel="stylesheet" href="/assets/prevention/guide.css"></head>', 1)
        file.write_text(html)
    crumbs = '<p class="guide-back">' + link(ROOT,'Prevention and early intervention') + '</p>'
    groupnav = '<nav aria-label="Guide contents"><ul class="guide-toc">' + ''.join('<li>'+link('#'+section,name)+'</li>' for section,name in groups) + '</ul></nav>'
    download_links = []
    for label, filename in [('Download the complete practice guide (PDF)',PREFIX+'practice guide'+SUFFIX+'.pdf'),('Download the editable field workbook (Word)',PREFIX+'field workbook'+SUFFIX+'.docx'),('Download the PDEL briefing (PDF)','2026-12-04 The Public Service Transformation Academy preventative DEL and local decision making v0.01 BT.pdf')]:
        if not (root / DOWNLOAD.strip('/') / filename).is_file():
            raise FileNotFoundError(filename)
        download_links.append('<a href="'+DOWNLOAD+quote(filename)+'" download="'+escape(filename,quote=True)+'">'+escape(label)+'</a>')
    header = (
        '<header class="practice-intro"><p class="practice-kicker">The Public Service Transformation Academy · Updated 12 December 2026</p>'
        '<h1>' + TITLE + '</h1><p>Where could earlier action make a difference to people in your place? '
        'Find the evidence for a decision, a method to try with colleagues, and a way to tell whether it worked.</p>'
        '<p>We surveyed research reviews, evaluations, audit reports, government guidance, and accounts of local practice. '
        'We also followed references from the PSTA’s WordPress archive back to the original work. '
        'The ' + link(ROOT + 'sources/', 'annotated sources') + ' explain why each was useful and where its findings apply. '
        'For related material on commissioning, demand, and service design, explore the '
        + link(KNOWLEDGE, 'wider public service practice knowledge base') + '.</p></header>'
    )
    entry = '<section><h2>Start with the decision you face</h2><div class="guide-routes">'
    for slug,label,detail in [
        ('preventative-del','What does PDEL mean for us?','Check the Treasury commitment, local discretion, and what changes for residents.'),
        ('first-month','We need to choose where to start','Compare pressures and find an earlier decision someone can change.'),
        ('financial-case','We need to make the case for investment','Distinguish a benefit to residents, capacity released, and money available to spend.'),
        ('follow-a-request','People keep coming back for help','Trace one request across desks, services, and households.'),
        ('reach-and-displacement','We need to know who benefited','Check access, outcomes, and work carried by residents, carers, and community organisations.')]:
        entry+='<article><h3>'+link(ROOT+slug+'/',label)+'</h3><p>'+escape(detail)+'</p></article>'
    entry+='</div></section>'
    downloads='<section id="downloads"><h2>Take it into a meeting</h2><p>The complete guide has a linked contents page and sources for each chapter. The separate field workbook has six editable sheets and a worked example. Use it to record a choice, the evidence behind it, who will act, and when the decision comes back for review.</p><div class="practice-actions">'+' '.join(download_links)+'</div></section>'
    contents=''
    for (section,name),members in groups.items():
        contents+='<section id="'+section+'"><h2>'+escape(name)+'</h2><p>'+escape(GROUP_INTRO[section])+'</p><ul class="guide-chapters">'+''.join('<li>'+link(route(r),r['title'])+'</li>' for r in members)+'</ul></section>'
    notes='<section><h2>Sources, experience, and help</h2><p>'+link(ROOT+'sources/','Browse the annotated sources and research notes')+'. The guide brings together UK practice, with much of the service and statutory material drawn from England. Each chapter identifies the place and limits of the evidence it uses.</p><p>'+link(KNOWLEDGE,'Search the PSTA’s wider knowledge base')+' · '+link('/community/case-clinics/','Bring a question to a PSTA case clinic')+' · '+link(RQ,'Commission prevention support from RedQuadrant')+'</p><p>'+link('/contribute/','Suggest a public source or correction')+'. Include the chapter and the public evidence you would add.</p></section>'
    guide_page(ROOT,TITLE,header+entry+downloads+'<section><h2>Browse the guide</h2>'+groupnav+'</section>'+contents+notes,'A UK practitioner guide to prevention, early intervention, demand, and investment for councils, communities, and place partnerships.')
    index={}
    for row in rows:
        section=row['section']
        for src in row['sources']:
            if urlsplit(src['url']).scheme!='https':
                raise ValueError('Prevention sources must use HTTPS')
            key=src['url'].replace('://www.', '://').rstrip('/')
            index.setdefault(key,{'source':src,'rows':[]})['rows'].append(row)
        heading='<header><p class="practice-kicker">'+link(ROOT+'#'+section,row['group'])+'</p><h1>'+escape(row['title'])+'</h1><p class="practice-lead">'+escape(row['opening'])+'</p></header>'
        evidence='<section><h2>Sources and how to use them</h2><ul class="guide-sources">'+''.join('<li>'+link(source_url(s['url']),s['title'])+'<p>'+escape(s['note'])+'</p></li>' for s in row['sources'])+'</ul></section>'
        slugs=[s for s in dict.fromkeys(row.get('related', []) + (['preventative-del', 'local-prevention-budget'] if section == 'decisions' else []) + RELATED[section]) if s!=row['slug']]
        adjacent='<section><h2>Use this with</h2>'+chapter_links(slugs)+'<p>'+link(ROOT+'#downloads','Download the guide and editable workbook')+'</p></section>'
        body=crumbs+'<article class="practice-resource">'+heading+''.join('<p>'+escape(p)+'</p>' for p in row['paragraphs'])+evidence+adjacent+'</article>'
        guide_page(route(row),row['title'],body,row['opening'])
    source_list='<ol class="guide-sources">'
    for item in sorted(index.values(),key=lambda item:item['source']['title'].casefold()):
        s=item['source']
        source_list+='<li>'+link(source_url(s['url']),s['title'])+'<p>'+escape(s['note'])+'</p><p class="practice-meta">'+' · '.join(link(route(r),r['title']) for r in item['rows'])+'</p></li>'
    scope='<p>We began with the PSTA and RedQuadrant’s work on demand, commissioning, and place, and the PSTA’s preserved WordPress archive. We followed references to original publications and searched for evaluations, evidence reviews, audit reports, government guidance, and studies that tested competing explanations. Where several publications report the same programme, read them as accounts of the same work.</p><p>The selection is a practitioner evidence review. It includes trials and comparison studies, qualitative accounts, guidance, and proposals. Each source note says what the reader can use it for. Programme descriptions can establish what people attempted. Financial forecasts, changes in service use, and independently measured outcomes each answer different questions. The search was selective and carries no claim of systematic coverage or formal risk-of-bias grading.</p><p>RedQuadrant is the PSTA’s lead partner and provides paid support. Examples of its work identify the commissioning body and the origin of the account. The illustrative exercises use invented circumstances. The guide contains links to public source material, with rights retained by the original authors and publishers.</p>'
    guide_page(ROOT+'sources/','Sources and research notes',crumbs+'<article class="practice-resource"><h1>Sources and research notes</h1>'+scope+'<h2>Annotated sources</h2>'+source_list+'</ol></article>','Research method, source notes, and links to the original evidence used in the prevention practice guide.')
    # These pages sit outside the knowledge-base subtree and have their own canonical route.
    sitemap=root/'sitemap.xml'
    xml=sitemap.read_text()
    import re
    domain='https://www.publicservicetransformation.org'
    xml=re.sub(r'<url>\s*<loc>'+re.escape(domain+ROOT)+r'.*?</url>', '', xml, flags=re.S)
    urls=[ROOT,ROOT+'sources/']+[route(r) for r in rows]
    sitemap.write_text(xml.replace('</urlset>',''.join('<url><loc>'+domain+u+'</loc></url>' for u in urls)+'</urlset>'))
