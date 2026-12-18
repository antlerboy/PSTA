"""Build the PSTA field workbook and a tagged, bookmarked PDF edition of the web guide.

python pack.py --workbook --out downloads
python pack.py --guide guide.json --out downloads
The guide input is a JSON list of {title, opening, paragraphs, sources: [{title,url,note}]}.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Mm, Pt, RGBColor

PUBLISHER = 'The Public Service Transformation Academy'
FIELDNAME = f'2026-12-18 {PUBLISHER} prevention and early intervention field workbook v0.04 BT.docx'
GUIDENAME = f'2026-12-18 {PUBLISHER} prevention and early intervention practice guide v0.04 BT.pdf'
INK = '10111A'
BLUE = '0D19A4'
MUTED = '494D5B'
WASH = 'F3F6FF'
DATE = '18 December 2026'


def tag(element, **attributes):
    node = OxmlElement('w:' + element)
    for key, value in attributes.items():
        node.set(qn('w:' + key), str(value))
    return node


def style_font(style, size, colour, bold=False):
    style.font.name = 'Open Sans'
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor.from_string(colour)
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn('w:rFonts'))
    for name in ('asciiTheme', 'hAnsiTheme', 'cstheme', 'eastAsiaTheme'):
        fonts.attrib.pop(qn('w:' + name), None)
    rpr.append(tag('lang', val='en-GB'))


def make_doc(title, short):
    doc = Document()
    core = doc.core_properties
    core.title = title
    core.subject = 'Prevention and early intervention in local public services'
    core.author = PUBLISHER
    core.keywords = 'local government, prevention, early intervention, place-based public services'
    core.comments = ''
    core.language = 'en-GB'
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin, sec.bottom_margin = Mm(21), Mm(20)
    sec.left_margin, sec.right_margin = Mm(22), Mm(22)
    sec.header_distance, sec.footer_distance = Mm(10), Mm(9)
    styles = doc.styles
    base = styles['Normal']
    style_font(base, 11.5, INK)
    base.paragraph_format.space_after = Pt(6)
    base.paragraph_format.line_spacing = 1.15
    for name, size, colour, pre, post in [
        ('Title', 30, INK, 0, 11), ('Heading 1', 23, INK, 12, 8),
        ('Heading 2', 16, BLUE, 10, 5), ('Heading 3', 13, INK, 9, 4)
    ]:
        st = styles[name]
        style_font(st, size, colour, True)
        st.paragraph_format.line_spacing = 1.12
        st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(pre), Pt(post)
        for border in st.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
    for name, size, colour, bold, after in [
        ('Detail line', 9, MUTED, False, 4),
        ('Workbook lead', 13, INK, False, 10),
        ('Table label', 10.5, INK, True, 2),
        ('Entry text', 10.5, MUTED, False, 2),
        ('Reading entry', 10, MUTED, False, 5),
        ('Guide contents', 11, BLUE, False, 3)
    ]:
        st = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        st.base_style = base
        style_font(st, size, colour, bold)
        st.paragraph_format.space_before = Pt(0)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.line_spacing = 1.12
    header = sec.header.paragraphs[0]
    header.style = 'Detail line'
    run = header.add_run(PUBLISHER)
    run.bold = True
    footer = sec.footer.paragraphs[0]
    footer.style = 'Detail line'
    footer.paragraph_format.tab_stops.add_tab_stop(Mm(166), WD_TAB_ALIGNMENT.RIGHT)
    footer.add_run(short + '     ' + DATE + '\t')
    footer._p.append(tag('fldSimple', instr=' PAGE '))
    return doc


def heading_page(doc, text):
    p = doc.add_heading(text, level=1)
    p.paragraph_format.page_break_before = True
    p.paragraph_format.space_before = Pt(0)
    return p


def shade(cell, fill):
    cell._tc.get_or_add_tcPr().append(tag('shd', fill=fill, val='clear'))


def entry_table(doc, title, fields, sheet_id):
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblpr = table._tbl.tblPr
    tblpr.append(tag('tblCaption', val=title))
    tblpr.append(tag('tblDescription', val='Prompts in the first column. Enter a working answer in the second column.'))
    borders = tag('tblBorders')
    for side in ('top','left','bottom','right','insideH','insideV'):
        borders.append(tag(side, val='single', sz=4, color='BBC3D7'))
    tblpr.append(borders)
    marg = tag('tblCellMar')
    for side, twips in [('top',80),('bottom',90),('left',100),('right',100)]:
        marg.append(tag(side,w=twips,type='dxa'))
    tblpr.append(marg)
    widths = [Mm(71), Mm(95)]
    for col,w in zip(table.columns, widths):
        col.width = w
    for i, name in enumerate(['Prompt','Your working answer']):
        cell = table.rows[0].cells[i]
        cell.width = widths[i]
        shade(cell,'182568')
        p = cell.paragraphs[0]
        p.style = 'Table label'
        r = p.add_run(name)
        r.font.color.rgb = RGBColor.from_string('FFFFFF')
    table.rows[0]._tr.get_or_add_trPr().append(tag('tblHeader',val='true'))
    for n, (label, guidance, hint) in enumerate(fields,1):
        row = table.add_row()
        row._tr.get_or_add_trPr().append(tag('cantSplit'))
        row.height = Mm(15)
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        left, right = row.cells
        for i,c in enumerate(row.cells):
            c.width = widths[i]
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
        shade(left, WASH)
        p = left.paragraphs[0]
        p.style = 'Table label'
        p.add_run(label)
        p2 = left.add_paragraph(guidance,'Entry text')
        p2.runs[0].font.color.rgb = RGBColor.from_string(INK)
        pr = right.paragraphs[0]
        pr.style = 'Entry text'
        sdt = tag('sdt')
        spec = tag('sdtPr')
        spec.append(tag('alias', val=title + ' – ' + label))
        spec.append(tag('tag',val=f'worksheet-{sheet_id}-{n}'))
        spec.append(tag('id',val=sheet_id*100+n))
        spec.append(tag('text',multiLine=1))
        sdt.append(spec)
        payload = tag('sdtContent')
        run = tag('r')
        text_node = tag('t')
        text_node.text = hint
        run.append(text_node)
        payload.append(run)
        sdt.append(payload)
        pr._p.append(sdt)
    return table


SHEETS = [
{
'title':'Choose what to prevent',
'lead':'Name one harm in a resident’s life, the group who might experience it, and a decision that could change what happens.',
'example':'A local partnership is concerned about young people leaving school with agreed support that never starts. It proposes to look at everyone due to leave during one term who has asked for support. The first decision concerns what happens before school ends when an agreed arrangement is still missing.',
'fields':[
('Harm and time','Describe what would happen, to whom, and by when.','In the person’s words, as far as possible…'),
('Group and denominator','Who qualifies for the enquiry, including people who never get through the front door?','Group, period, number eligible, and how to find missing people…'),
('Other explanations','What might look like prevention in a service return?','A changed threshold, late recording, family doing the work, or…'),
('Available decision','Whose agreement, budget, or working practice could change?','Decision, named role, mandate, and next decision date…'),
('Alternative use of effort','What other problem merits this staff time or money?','Alternative, reason for first choice, and what would change it…')
],
'closing':'Before selecting a cohort, check whether people who move, disengage, or use another provider will disappear from your figures.'
},
{
'title':'Trace an opportunity to act',
'lead':'Follow one sequence in ordinary language. Compare a breakdown with a case where the arrangement held.',
'example':'Two young people have agreed plans. In one example, the provider confirms a start and a named worker checks transport with the family. In the other, the plan is signed, nobody confirms the journey, and a parent gives up paid shifts. A completed plan looks identical in the service count.',
'fields':[
('First concern','When did the issue first matter to the person? Who, if anyone, heard about it?','Relative date, person’s account, and whose perspective is missing…'),
('Decision and handover','What was requested or promised? Who could act, and who believed someone else had acted?','Date, decision, responsible role, and evidence it happened…'),
('Life between contacts','Record work, waiting, out-of-pocket expense, or risk people carried.','What changed at home, at work, or for another service…'),
('Earlier feasible action','What could somebody realistically have done at that moment?','Action, authority, capacity, and what might still have gone wrong…'),
('Contrasting case','What differed where similar needs were met?','Difference observed, alternative explanation, and next check…')
],
'closing':'Check your account with the person where they wish to take part. An unanswered call establishes an attempt to contact someone. It cannot establish why contact failed.'
},
{
'title':'Test the evidence claim',
'lead':'State what you think will change, compare it with what would probably happen anyway, and decide what evidence would alter your view.',
'example':'Suppose more support starts on time after a team adds a pre-leaving check. That year a new provider also opens and demand is lower. Compare with similar transitions against the same calendar and ask what changed for people eligible for the check who never received it.',
'fields':[
('Proposed change','Describe the sequence from an action to a change in someone’s life.','If [action], then [change], because…'),
('Useful outside evidence','Identify the intervention, population, jurisdiction, comparator, outcome, and period.','Source, year, type of evidence, and limits on transfer…'),
('Local comparison','What would otherwise happen? How alike are the groups or periods?','Comparator, baseline, differences, and other changes underway…'),
('Outcome and balance','Pair the outcome with a check on access, adverse effects, or burdens.','Measure, denominator, who can be missed, and how to hear from them…'),
('Disconfirming evidence','What pattern would make you stop, adapt, or reject your explanation?','Finding, who will check it, and when…')
],
'closing':'A rise in requests can mean that people finally trust the offer. Check this against outcomes and accounts from people who tried to use it.'
},
{
'title':'Follow the money and the work',
'lead':'Who pays, who benefits, and when could a budget change?',
'example':'A ten-week test costs £1,200. Cancelling 15 extra shifts at £80 each covers the cost. Cancelling eight leaves £560 to find. Record time freed on a fixed rota separately.',
'fields':[
('Cost of intervention','Include setup, staff time, partner costs, and residents’ time.','Amount, period, resource, payer, and assumptions…'),
('Marginal change','Which payment or use of time changes when one more event is prevented?','Units × changeable cost per unit, capacity threshold, and exceptions…'),
('Distribution','If one partner invests and another benefits, who will carry the gap?','Organisation or household, timing, and proposed agreement…'),
('Cash and capacity','Which invoice, shift, contract, or budget line would actually change?','Cash effect, capacity effect, decision owner, and timing…'),
('Uncertainty','Try a smaller effect or a delay. Check for double counting.','Break-even point, plausible range, and which assumption to check first…'),
('Debt recovery','What would each option collect after costs? Can the tenant pay this week’s rent?','Net receipts, fees for the household, rent paid, and any change to the temporary accommodation bill…')
],
'closing':'For a protected budget, show previous spending, reclassified sums, new money, and what changed for residents. Count only confirmed grants.'
},
{
'title':'Run a fair local test',
'lead':'Agree what staff can change, what participants can choose, and how you will notice an unwanted effect in time to act.',
'example':'Over the next leaving period, invite young people to choose how the team checks the arrangements they want. Give the worker carrying the last unresolved action a way to reach someone authorised to fix it. Ask what happened in the first fortnight after leaving, including when people change their mind.',
'fields':[
('Change and scale','Specify the action, start, duration, staff capacity, and route for urgent help.','What staff will do differently, who can act, and when…'),
('Resident control','How will people influence the offer, decline contact, or change their mind?','Choices, accessible routes, and what support people retain…'),
('Evidence and privacy','Use only the information needed. Agree the purpose, access, retention, and appropriate local review.','Information owner, agreed handling, and where case material stays…'),
('Unequal or harmful effects','Whose circumstances might make this worse? How will they be heard?','Groups, accessible feedback, early signal, and immediate response…'),
('Adapt or stop','Name a review date and a person with authority to respond before then.','Threshold or observation, responsible role, and action…')
],
'closing':'A trial can compare service arrangements while people continue to receive the help they need. Build provision for urgent and exceptional cases into the design.'
},
{
'title':'Record the executive decision',
'lead':'Put one decision on the agenda. Record what the evidence can support, who has authority, and the date it will come back.',
'example':'Illustrative recommendation: authorise one leaving period of supported checks, with a spending limit. Review starts agreed with young people, what remained unresolved, family workload, and staff time. Return to partners for a funding decision if an unresolved transport arrangement repeatedly exceeds the worker’s authority.',
'fields':[
('Decision before us','Choose whether to fund, test, adapt, stop, or investigate. Name the alternative.','Decision sought, alternative use of resources, and why now…'),
('Grounds and uncertainty','Which claims are observed, estimated, or still open?','Findings, confidence, competing account, and important unknown…'),
('Distribution and dissent','Whose preferred outcome is at risk? Have those affected seen this account?','Resident and staff accounts, differences, and response…'),
('Authority and commitment','Name responsible roles for money, delivery, exceptions, and learning.','Funding duration, delegated authority, resident influence, and owner…'),
('Return date','What must come back for a further decision?','Date, measures, evidence of harm, and decision-maker…')
],
'closing':'After the meeting, tell people who contributed what was decided, what will happen next, and who can revisit an unresolved point.'
}
]


SHEETS.insert(2, {
    'title':'Circles of Customer Need',
    'lead':'Compare two requests filed under the same heading. Ask each person what they wanted to make possible. Check any connection you think you see.',
    'example':'In Chorley, a resident welcomed new heating. A grant for larger works left her a shortfall, and she wanted to avoid moving out. Damp remained. Would a different way of doing the work have helped? We don’t know.',
    'fields':[
        ('Request and purpose','What did each person ask for? What did they want to keep or change?','A …   B …   What did we assume?'),
        ('Connections','What else mattered to them? Which links have they ruled out?','A …   B …   What remains uncertain?'),
        ('Purpose of the offer','What can the provider do? On what terms would that help here?','Offer …   condition …   missing option …'),
        ('Who carries the work?','What did people choose? What still needs attention?','Result …   unpaid work …   check back on …'),
        ('Change for the next person','What could the team, provider, or commissioner change if this recurs?','Decision …   owner …   date …   tell residents how …')
    ],
    'closing':'Did our last successful referral conceal a gap? Compare what happened with the original requests. See the guide for Jane Searles’s work with Chorley and the account by Searles and Bob Snowdon.'
})


def build_workbook(out_dir):
    doc=make_doc('Prevention and early intervention field workbook','Prevention field workbook')
    doc.add_paragraph('Prevention and early intervention', 'Title')
    doc.add_paragraph('Field workbook for local public services','Workbook lead')
    doc.add_paragraph('Use these sheets with a real decision about a group of residents. Bring someone who knows the work at first contact, someone who can change it, and someone able to explain what the money will buy. Agree with residents or their representatives how they want to contribute and how their time will be recognised.')
    doc.add_heading('Your enquiry',2)
    entry_table(doc,'Your enquiry',[
        ('Local question','What are you deciding, for whom?','Enter a short working title and decision…'),
        ('Participants','Who can speak about what happens? Who has authority to act?','Roles, organisations, and who else needs a say…'),
        ('Decision date','When must someone authorise the next step?','Meeting or deadline, sponsor, and review date…')
    ],1)
    doc.add_heading('Using the sheets',2)
    doc.add_paragraph('Work through the sheets in order, or go straight to the decision you face. Type in the answer column or print a page for discussion. Duplicate sheets for different options, groups, or partner organisations. In each answer, distinguish what someone observed from what you infer.')
    doc.add_paragraph('The school-leaving illustrations are fictional. The Chorley case is drawn from the LGA’s 2011 account. Add anonymised patterns and decisions to your shared working copy. Keep names, individual case histories, and sensitive records in the appropriate local system.')
    doc.add_paragraph('UK public-service practice. Responsibilities, entitlements, and funding arrangements vary by nation and locality. Identify the body with authority for the particular decision.','Detail line')
    for n,s in enumerate(SHEETS,2):
        heading_page(doc,s['title'])
        doc.add_paragraph(s['lead'],'Workbook lead')
        doc.add_heading('Worked illustration',2)
        doc.add_paragraph(s['example'])
        doc.add_heading('Apply it locally',2)
        entry_table(doc, s['title'], s['fields'], n)
        doc.add_heading('Check before moving on',2)
        doc.add_paragraph(s['closing'])
    target=out_dir/FIELDNAME
    doc.save(target)
    return target


def link(p, text, url=None, anchor=None):
    hyp=tag('hyperlink')
    if url:
        hyp.set(qn('r:id'),p.part.relate_to(url, RT.HYPERLINK, is_external=True))
    elif anchor:
        hyp.set(qn('w:anchor'), anchor)
    else:
        raise ValueError('A hyperlink needs a destination')
    r=tag('r')
    props=tag('rPr')
    props.append(tag('color',val=BLUE))
    props.append(tag('u',val='single'))
    r.append(props)
    t=tag('t')
    t.text=text
    r.append(t)
    hyp.append(r)
    p._p.append(hyp)


def bookmark(p, name, n):
    p._p.insert(1,tag('bookmarkStart',id=n,name=name))
    p._p.append(tag('bookmarkEnd',id=n))


def build_guide(data_path, out_dir):
    topics=json.loads(data_path.read_text())
    if not isinstance(topics,list) or not topics:
        raise ValueError('Expected a nonempty list of guide topics')
    for t in topics:
        if not isinstance(t['title'],str) or not t['title'].strip():
            raise ValueError('Missing title')
    doc=make_doc('Prevention and early intervention in local public services','Prevention practice guide')
    doc.add_paragraph('Prevention and early intervention in local public services','Title')
    doc.add_paragraph('A practice guide for councils and their partners','Workbook lead')
    doc.add_paragraph('Start with a decision you face. Which harm could be avoided, who could act early enough, and what would have to change for residents? Use the sections below to find evidence, local examples, and methods for testing an answer.')
    doc.add_paragraph('Read the evidence alongside its setting. Duties, powers, budget rules, and available services differ across England, Scotland, Wales, and Northern Ireland. Where a source concerns one nation, check its scope before applying it in another. Read worked illustrations as examples, and distinguish them from evaluated case studies.')
    doc.add_paragraph('Published by the Public Service Transformation Academy. '+DATE+'.','Detail line')
    doc.add_heading('Contents',1)
    for n,t in enumerate(topics,1):
        p=doc.add_paragraph(style='Guide contents')
        # A right-aligned live page reference also makes the printed contents usable.
        p.paragraph_format.tab_stops.add_tab_stop(Mm(164), WD_TAB_ALIGNMENT.RIGHT)
        link(p,t['title'],anchor=f'Topic{n}')
        p.add_run('\t')
        field=tag('fldSimple',instr=f' PAGEREF Topic{n} ')
        run=tag('r')
        field_text=tag('t')
        field_text.text='1'
        run.append(field_text)
        field.append(run)
        p._p.append(field)
    chapters = {topic['slug']: (i, topic['title']) for i, topic in enumerate(topics, 1) if 'slug' in topic}
    for n,t in enumerate(topics,1):
        h=doc.add_heading(t['title'],1)
        if n==1:
            h.paragraph_format.page_break_before=True
        bookmark(h,f'Topic{n}',n)
        if t.get('opening'):
            doc.add_paragraph(t['opening'],'Workbook lead')
        for paragraph in t.get('paragraphs',[]):
            for line in paragraph.split('\n'):
                if line.strip():
                    doc.add_paragraph(line.strip())
        for slug in t.get('related', []):
            number, title = chapters[slug]
            p = doc.add_paragraph(style='Reading entry')
            p.add_run('See also ')
            link(p, title, anchor=f'Topic{number}')
        if t.get('sources'):
            doc.add_heading('Sources and further reading',2)
        for src in t.get('sources',[]):
            url=src.get('url','')
            if url and urlparse(url).scheme not in ['https','http']:
                raise ValueError('Invalid source URL: '+url)
            p=doc.add_paragraph(style='Reading entry')
            if url:
                link(p, src['title'],url=url)
            else:
                p.add_run(src['title']).bold=True
            note=src.get('note','').strip()
            if note:
                p.add_run('  '+note)
    with tempfile.TemporaryDirectory(prefix='psta-guide-') as tmp:
        scratch=Path(tmp)
        intermediate=scratch/(Path(GUIDENAME).stem+'.docx')
        doc.save(intermediate)
        soffice=shutil.which('soffice')
        if not soffice:
            raise RuntimeError('LibreOffice soffice is required for tagged PDF output')
        options={k:{'type':'boolean','value':'true'} for k in ['UseTaggedPDF','ExportBookmarks','ExportBookmarksToPDFDestination']}
        args=[soffice,'--headless',f'-env:UserInstallation={(scratch/"profile").as_uri()}','--convert-to',
              'pdf:writer_pdf_Export:'+json.dumps(options,separators=(',',':')),
              '--outdir',str(out_dir),str(intermediate)]
        subprocess.run(args,check=True,capture_output=True,text=True)
    target=out_dir/GUIDENAME
    if not target.exists() or target.stat().st_size<1000:
        raise RuntimeError('Guide PDF export failed')
    return target


def build_pdel(data_path, out_dir):
    rows = {row['slug']: row for row in json.loads(data_path.read_text())}
    policy = rows['preventative-del']
    practice = rows['local-prevention-budget']
    doc = make_doc('Preventative DEL and local decision making', 'Preventative DEL')
    doc.add_paragraph('Preventative DEL and local decision making', 'Title')
    doc.add_paragraph('A briefing for councils, place partnerships, and community organisations', 'Workbook lead')
    doc.add_paragraph('Policy position at 4 December 2026. The implications and proposed tests below are the Academy’s analysis.', 'Detail line')
    doc.add_heading('What has the Treasury committed to?', 2)
    for para in [policy['opening'], *policy['paragraphs'][:2]]:
        doc.add_paragraph(para)
    doc.add_heading('Who controls the money?', 2)
    for para in policy['paragraphs'][2:3]:
        doc.add_paragraph(para)
    heading_page(doc, 'Which funding arrangement reaches the place?')
    for para in policy['paragraphs'][3:5]:
        doc.add_paragraph(para)
    doc.add_heading('What gets counted, and who decides?', 2)
    for para in policy['paragraphs'][5:]:
        doc.add_paragraph(para)
    heading_page(doc, 'Follow the work across public services and households')
    for para in [practice['opening'], *practice['paragraphs'][:2]]:
        doc.add_paragraph(para)
    doc.add_heading('Test the financial account against a life', 2)
    for para in practice['paragraphs'][2:3]:
        doc.add_paragraph(para)
    heading_page(doc, 'What to take to the next budget discussion')
    for para in practice['paragraphs'][3:]:
        doc.add_paragraph(para)
    doc.add_heading('Sources and status', 2)
    sources = {r['url']: r for row in [policy, practice] for r in row['sources']}
    for src in sources.values():
        para = doc.add_paragraph(style='Reading entry')
        link(para, src['title'], url=src['url'])
        para.add_run('  ' + src['note'])
    name = '2026-12-04 The Public Service Transformation Academy preventative DEL and local decision making v0.01 BT'
    with tempfile.TemporaryDirectory(prefix='psta-policy-') as tmp:
        scratch=Path(tmp)
        source=scratch/(name+'.docx')
        doc.save(source)
        subprocess.run([shutil.which('soffice') or 'soffice','--headless',f'-env:UserInstallation={(scratch/"profile").as_uri()}', '--convert-to', 'pdf:writer_pdf_Export:{"UseTaggedPDF":{"type":"boolean","value":"true"},"ExportBookmarks":{"type":"boolean","value":"true"}}', '--outdir', str(out_dir), str(source)], check=True, capture_output=True)
    return out_dir/(name+'.pdf')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--guide',type=Path)
    parser.add_argument('--workbook',action='store_true')
    parser.add_argument('--out',type=Path,default=Path(__file__).parent/'downloads')
    args=parser.parse_args()
    if not args.guide and not args.workbook:
        parser.error('Select --workbook, --guide JSON, or both')
    args.out.mkdir(parents=True,exist_ok=True)
    if args.workbook:
        print(build_workbook(args.out.resolve()))
    if args.guide:
        print(build_guide(args.guide,args.out.resolve()))
        print(build_pdel(args.guide,args.out.resolve()))
