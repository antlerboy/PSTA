#!/usr/bin/env python3
"""Build the staged learning edition atomically; never change production deploy/."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

def remove_published_learning_from_review_copy(stage, source_ids):
    """Remove verified generated routes only from the temporary review copy."""
    catalogue=stage/'assets/data/learning-pages.json'
    if not catalogue.is_file():
        return
    published=json.loads(catalogue.read_text(encoding='utf-8'))['pages']
    assert len(published)==100 and {p['id'] for p in published}==source_ids
    targets=[]
    canonical_urls=set()
    origins=set()
    for page in published:
        target=(stage/page['route'].strip('/')/'index.html').resolve()
        assert target.is_relative_to(stage) and hashlib.sha256(target.read_bytes()).hexdigest()==page['content_sha256']
        canonical=urlsplit(page['canonical'])
        assert canonical.path==page['route'] and not canonical.query and not canonical.fragment
        canonical_urls.add(page['canonical'])
        origins.add((canonical.scheme,canonical.netloc))
        targets.append(target)
    assert len(origins)==1
    scheme,host=next(iter(origins))
    canonical_urls.add(scheme+'://'+host+'/learning-and-capability/explore/')
    hub=(stage/'learning-and-capability/explore/index.html').resolve()
    assert hub.is_relative_to(stage) and hub.is_file()
    for target in targets+[hub]:
        target.unlink()
    parent=stage/'learning-and-capability/index.html'
    parent.write_text(re.sub(r'<!-- PSTA_LEARNING_HUB -->[\s\S]*?<!-- /PSTA_LEARNING_HUB -->','',parent.read_text(encoding='utf-8')),encoding='utf-8')
    # A published native input includes these routes in its sitemap. Review mode
    # must remove their exact canonical entries from the copy, retaining others.
    for sitemap in stage.rglob('*sitemap*.xml'):
        tree=ET.parse(sitemap)
        changed=False
        for container in tree.iter():
            for child in list(container):
                if child.tag.rsplit('}',1)[-1]!='url':
                    continue
                locations=[node.text.strip() for node in child if node.tag.rsplit('}',1)[-1]=='loc' and node.text]
                if any(location in canonical_urls for location in locations):
                    container.remove(child)
                    changed=True
        if changed:
            tree.write(sitemap,encoding='utf-8',xml_declaration=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--native',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--include-review',action='store_true')
    args=parser.parse_args()
    if not args.include_review:
        raise SystemExit('Review output requires --include-review; no publication is enabled.')
    repo=Path(__file__).resolve().parents[1]
    records=repo/'content/learning-pages'
    native=args.native.resolve()
    output=args.output.resolve()
    if native==output or native in output.parents or output in native.parents:
        raise SystemExit('Native assembly and review output must be separate trees.')
    if not (native/'learning-and-capability/index.html').is_file():
        raise SystemExit('Build the full native site first with scripts/build_site.py.')
    source_hash=hashlib.sha256(b''.join(p.read_bytes() for p in sorted(records.glob('*.json')))).hexdigest()
    fingerprint=hashlib.sha256(source_hash.encode('ascii'))
    for script in ['build_learning_preview.py','build_learning_pages.py','validate_learning_pages.py']:
        fingerprint.update((repo/'scripts'/script).read_bytes())
    for asset in sorted(p for p in native.rglob('*') if p.is_file()):
        fingerprint.update(asset.relative_to(native).as_posix().encode('utf-8')+b'\0')
        fingerprint.update(hashlib.sha256(asset.read_bytes()).digest())
    build_fingerprint=fingerprint.hexdigest()
    if output.exists():
        marker=output/'review-completion.json'
        if not marker.is_file() or json.loads(marker.read_text(encoding='utf-8')).get('build_fingerprint')!=build_fingerprint:
            raise SystemExit('Existing output has different or incomplete content; inspect it and choose a fresh output path.')
        print('Identical reviewed output already exists; no files changed.')
        return
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.learning-review-',dir=repo.parent)).resolve()
    assert stage.parent==repo.parent and stage!=native and output.parent==output.resolve().parent
    shutil.copytree(native,stage,dirs_exist_ok=True)
    # A publication assembly already contains these generated routes. Remove only
    # verified generated indexes from the temporary copy, leaving native intact.
    source_ids={json.loads(p.read_text(encoding='utf-8'))['id'] for p in records.glob('*.json')}
    remove_published_learning_from_review_copy(stage,source_ids)
    evidence=stage/'review-evidence'
    subprocess.run([sys.executable,'-X','utf8',str(repo/'scripts/build_learning_pages.py'),'--site',str(stage),'--records',str(records),'--evidence',str(evidence),'--include-review'],check=True)
    compiled=stage/'learning-pages.json'
    compiled.write_text(json.dumps([json.loads(p.read_text(encoding='utf-8')) for p in sorted(records.glob('*.json'))],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    subprocess.run([sys.executable,'-X','utf8',str(repo/'scripts/validate_learning_pages.py'),'--site',str(stage),'--records',str(compiled),'--report',str(evidence/'static-results.json')],check=True)
    (stage/'review-completion.json').write_text(json.dumps({'pages':100,'status':'review-needed','published':False,'source_sha256':source_hash,'build_fingerprint':build_fingerprint},indent=2)+'\n',encoding='utf-8')
    # Verify the resolved source stays in the isolated work area, and the explicit
    # destination is outside native/ and on the same volume. Never replace output.
    assert stage.parent==repo.parent and output.drive==stage.drive and not output.exists()
    stage.rename(output)
    print('Validated review edition:',output)

if __name__=='__main__':
    main()
