#!/usr/bin/env python3
"""Publish the owner's approved learning enquiry pages in the native site."""
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
import build_learning_pages as renderer

APPROVED_ON='2026-12-02'
REPO=Path(__file__).resolve().parents[1]

def public_main(page,by_slug):
    text=renderer.main_html(page,by_slug)
    text,count=re.subn(r'<aside class="learning-review"[\s\S]*?</aside>\n?','',text,count=1)
    if count!=1:
        raise ValueError('Expected one review notice in the source renderer')
    old='Public programme information checked on 1 December 2026. It supports the subject and delivery route; the particular exercises and workplace outputs above need programme-owner review. Faculty and availability are agreed for the commissioned programme.'
    new='These exercises and workplace outputs are a possible learning design. Agree the scope, materials, faculty, delivery, and fee with the PSTA before booking.'
    if text.count(old)!=1:
        raise ValueError('Expected programme design note in the source renderer')
    return text.replace(old,new)

def public_shell(shell,title,description,canonical,body,page_id):
    text=renderer.page_shell(shell,title,description,canonical,body,page_id)
    return text.replace('content="noindex, follow"','content="index, follow"').replace('/assets/css/learning-review.css','/assets/css/learning-pages.css')

def main():
    site=Path(sys.argv[1] if len(sys.argv)>1 else 'deploy').resolve()
    paths=sorted((REPO/'content/learning-pages').glob('*.json'))
    pages=[json.loads(p.read_text(encoding='utf-8')) for p in paths]
    assert len(pages)==100 and len({p['id'] for p in pages})==100 and len({p['slug'] for p in pages})==100
    assert all(p.get('status')=='approved-for-publication' and p.get('publication_approved_on')==APPROVED_ON for p in pages)
    by_slug={p['slug']:p for p in pages}
    for p in pages:
        assert re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*',p['slug'])
        assert len(p['related_slugs'])==3 and all(s in by_slug for s in p['related_slugs'])
    destinations=[site/renderer.route(p).strip('/')/'index.html' for p in pages]+[site/renderer.HUB.strip('/')/'index.html']
    if any(p.exists() for p in destinations):
        raise SystemExit('Learning routes already exist. Use a fresh native assembly; no existing page was overwritten.')
    parent=site/'learning-and-capability/index.html'
    shell=parent.read_text(encoding='utf-8')
    assert '<main' in shell and '</main>' in shell
    robots_before=(site/'robots.txt').read_bytes()
    old_noindex={p.relative_to(site).as_posix():p.read_bytes() for p in site.rglob('*.html') if re.search(r'<meta[^>]*content="[^"]*noindex',p.read_text(encoding='utf-8'),re.I)}
    public_manifest=[]
    for p in pages:
        target=site/renderer.route(p).strip('/')/'index.html'
        target.parent.mkdir(parents=True,exist_ok=True)
        markup=public_shell(shell,p['title'],p['description'],renderer.HOST+renderer.route(p),public_main(p,by_slug),p['id'])
        target.write_text(markup,encoding='utf-8')
        public_manifest.append({'id':p['id'],'title':p['title'],'question':p['question'],'category':p['category'],'route':renderer.route(p),'canonical':renderer.HOST+renderer.route(p),'status':'approved-for-publication','approved_on':APPROVED_ON,'source_urls':p['source_urls'],'content_sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
    categories=sorted({p['category'] for p in pages})
    body='<main id="main-content" class="learning-page" tabindex="-1"><nav aria-label="Breadcrumb"><a href="/">Home</a> / <a href="'+renderer.PREFIX+'">Learning and capability</a></nav><h1>Explore learning with the PSTA</h1><p>Find learning for a question you need to answer at work. Each page connects a learning need with existing or bespoke programmes, practical exercises, and an output you can apply.</p><p>Discuss the design, delivery, and availability with the PSTA before booking. These learning applications are not separately scheduled courses.</p><nav aria-label="Learning topics"><ul>'+''.join('<li><a href="#topic-'+str(i)+'">'+renderer.esc(c)+'</a></li>' for i,c in enumerate(categories))+'</ul></nav>'
    for i,category in enumerate(categories):
        body+='<section id="topic-'+str(i)+'"><h2>'+renderer.esc(category)+'</h2><ul class="learning-index">'+''.join('<li><a href="'+renderer.route(p)+'">'+renderer.esc(p['title'])+'</a><p>'+renderer.esc(p['question'])+'</p></li>' for p in pages if p['category']==category)+'</ul></section>'
    body+='</main>'
    hub=site/renderer.HUB.strip('/')/'index.html'
    hub.parent.mkdir(parents=True,exist_ok=True)
    hub.write_text(public_shell(shell,'Explore learning with the PSTA','Find a learning application for your public-service challenge, with concrete practice, workplace outputs, and an enquiry route for a sponsor-agreed programme.',renderer.HOST+renderer.HUB,body,'learning-hub'),encoding='utf-8')
    parent.write_text(shell.replace('</main>','<!-- PSTA_LEARNING_HUB --><section class="section"><h2>Find learning for your work</h2><p>Explore specific learning questions, practical applications, and routes to discuss programme delivery.</p><p><a class="button" href="'+renderer.HUB+'">Explore learning with the PSTA</a></p></section><!-- /PSTA_LEARNING_HUB --></main>'),encoding='utf-8')
    renderer.write_assets(site,'learning-pages.css')
    sitemap=site/'sitemap.xml'
    ns='http://www.sitemaps.org/schemas/sitemap/0.9'
    ET.register_namespace('',ns)
    tree=ET.parse(sitemap)
    existing={node.text for node in tree.findall('{'+ns+'}url/{'+ns+'}loc')}
    for route in [renderer.route(p) for p in pages]+[renderer.HUB]:
        canonical=renderer.HOST+route
        if canonical not in existing:
            node=ET.SubElement(tree.getroot(),'{'+ns+'}url')
            ET.SubElement(node,'{'+ns+'}loc').text=canonical
            ET.SubElement(node,'{'+ns+'}lastmod').text=APPROVED_ON
    tree.write(sitemap,encoding='utf-8',xml_declaration=True)
    manifest=site/'assets/data/learning-pages.json'
    manifest.parent.mkdir(parents=True,exist_ok=True)
    manifest.write_text(json.dumps({'approved_on':APPROVED_ON,'pages':public_manifest},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert (site/'robots.txt').read_bytes()==robots_before
    assert all((site/rel).read_bytes()==data for rel,data in old_noindex.items()),'Existing non-indexable content changed'
    print(json.dumps({'learning_pages':100,'hub':renderer.HUB,'indexable_new_routes':101,'existing_noindex_pages_preserved':len(old_noindex),'status':'publication-build'}))

if __name__=='__main__':
    main()
