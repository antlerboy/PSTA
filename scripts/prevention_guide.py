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
PREFIX = '2026-12-18 The Public Service Transformation Academy prevention and early intervention '
SUFFIX = ' v0.04 BT'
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
        '<header class="practice-intro"><p class="practice-kicker">The Public Service Transformation Academy · Updated 18 December 2026</p>'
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
        ('circles-of-customer-need','Why couldn’t someone take up an offer?','Revisit the Chorley housing case and try the Circles of Customer Need worksheet.'),
        ('total-place','What could a Total Place Prevention Budget change?','Try a 45-minute exercise about a job offer, a home care visit, and who could pay to make both possible.'),
        ('preventative-del','What does PDEL mean for us?','Check the Treasury commitment, local discretion, and what changes for residents.'),
        ('first-month','We need to choose where to start','Compare pressures and find an earlier decision someone can change.'),
        ('financial-case','We need to make the case for investment','Distinguish a benefit to residents, capacity released, and money available to spend.'),
        ('follow-a-request','People keep coming back for help','Trace one request across desks, services, and households.'),
        ('reach-and-displacement','We need to know who benefited','Check access, outcomes, and work carried by residents, carers, and community organisations.')]:
        entry+='<article><h3>'+link(ROOT+slug+'/',label)+'</h3><p>'+escape(detail)+'</p></article>'
    entry+='</div></section>'
    downloads='<section id="downloads"><h2>Take it into a meeting</h2><p>The complete guide has a linked contents page and sources for each chapter. The separate field workbook has seven editable sheets, including a Circles of Customer Need exercise. Use it to record a choice, the evidence behind it, who will act, and when the decision comes back for review.</p><div class="practice-actions">'+' '.join(download_links)+'</div></section>'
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
    total_place = """<article class="practice-resource">
<h1>What could a Total Place Prevention Budget change?</h1>
<p>A 45-minute exercise for people who provide, commission, fund, or use local services. Try it at your next partnership meeting. You’ll need one person to keep the time and one to record what you decide.</p>
<p>On page 195 of <a href="https://www.gov.uk/government/publications/hope-for-britain">Hope for Britain</a>, the government commits to pooling some national money for prevention in England at the next Spending Review. Councils will convene local public services to manage it, working with their strategic authority. Which decision would you want that to change?</p>
<h2>Choose an example</h2>
<p>Use this fictional one, or agree an anonymised example with the people concerned. For a live decision, invite the people affected to shape the question, agree how to pay them for their time, and find out how they want to hear what happens. If someone is absent, write down what you need to ask them. Leave their answers blank.</p>
<p>Imagine you start work on Monday at nine. You need help getting up and must leave at 8.15. The care provider can guarantee a visit between nine and eleven. Your sister can help on Monday. She’s due at work herself on Tuesday.</p>
<h2>First five minutes – agree the decision</h2>
<p>By Friday lunchtime, who can guarantee the help you need to get to work, for as long as you need it? What would count as an acceptable arrangement for you? Who could put things right if the first visit were late?</p>
<h2>Minutes 5–15 – reconstruct what happened</h2>
<p>Give the person using support, the worker arranging the round, the employment adviser, and the commissioner a line each on a sheet of paper. Add anyone else who has to do something. Against each name write what they know, what they can change, and what their records would show on Monday. Now add Tuesday.</p>
<p>Find the last point at which the people involved could have made a different decision. Was the barrier a contract term, a shortage of paid time, a local convention, or something else? Who can check?</p>
<h2>Minutes 15–25 – cost two alternatives</h2>
<p>First see whether staff can rearrange the round with the agreement of everyone affected. Check who might have to wait, and how travel time is paid. Then price extra capacity. Assume ten paid hours a week including travel at an illustrative £30 per hour. That’s £300 a week, or £1,800 for six weeks. Who covers week seven?</p>
<p>Record separately what a public body would pay, what would change for the person starting work, and what it would cost the sister to go on helping. If you claim a saving, name the bill that will fall and when. A vacancy filled and an hour of staff time released are both worth recording.</p>
<h2>Minutes 25–35 – change one rule</h2>
<p>Try the decision with your current arrangements. Now imagine the partners can draw on a common budget, with every other condition unchanged. Who can still say no? Ask that person what responsibility they would retain and what assurance they would need to delegate the decision.</p>
<p>If both rounds end the same way, identify the next thing to test. It may be a roster, the supply of care workers, a contract, or the terms of a national programme. If you think it’s a national requirement, find the wording before you ask anyone to change it.</p>
<h2>Last ten minutes – leave a record someone can use</h2>
<p>Complete the following together. Record any disagreement in the words of the person who disagrees.</p>
<ul>
<li>We need a decision on … by … . The person most affected will judge it by … .</li>
<li>We can already … . The person with authority to agree the next step is … .</li>
<li>The additional cost is … over … . It falls to … . The next person who might lose out is … .</li>
<li>If the arrangement fails, … will put it right by … . The person affected can challenge the decision by … .</li>
<li>On … we’ll check what happened with … . We’ll continue, change, or stop the arrangement if … .</li>
<li>Before the next case, … needs to change … . We’ll know that has happened when … .</li>
</ul>
<p>For example, a partnership might ask the provider to check capacity today and the council’s contract manager to confirm by Friday whether the earlier visit can be agreed. The first check with the person is on Monday. At six weeks, find out whether the arrangement held, whether anyone else waited longer, and whether staff can make the same decision again.</p>
<h2>Use it in your own place</h2>
<p>Try <a href="/prevention/circles-of-customer-need/">Circles of Customer Need</a> with two people offered the same visit. What does each want to be able to do? If a relative changes shifts to make the visit work, cost the option where they can’t. Ask who could change the contract if the same obstacle recurs.</p>
<p>Use the <a href="/prevention/#downloads">free practice guide and editable field workbook</a> or read <a href="/prevention/financial-case/">how to assess the financial case</a>. For a decision involving several budgets, <a href="https://redquadrant.com/total-place/">RedQuadrant and the Public Service Transformation Academy offer two working sessions, costed options, and a six-week review</a>.</p>
</article>"""
    guide_page(ROOT+'total-place/', 'What could a Total Place Prevention Budget change?', crumbs+total_place, 'A 45-minute exercise to test how different funding and decision-making powers could affect a local service, the people who use it, and others who rely on it.')
    # These pages sit outside the knowledge-base subtree and have their own canonical route.
    sitemap=root/'sitemap.xml'
    xml=sitemap.read_text()
    import re
    domain='https://www.publicservicetransformation.org'
    xml=re.sub(r'<url>\s*<loc>'+re.escape(domain+ROOT)+r'.*?</url>', '', xml, flags=re.S)
    urls=[ROOT,ROOT+'sources/',ROOT+'total-place/']+[route(r) for r in rows]
    sitemap.write_text(xml.replace('</urlset>',''.join('<url><loc>'+domain+u+'</loc></url>' for u in urls)+'</urlset>'))
