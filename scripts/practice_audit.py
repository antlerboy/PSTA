"""Narrow audit allowance for cleared external originals, never page assets."""
import json
from urllib.parse import urlsplit
from practice_schema import load, source_key, validate_questions

def approved_sources(root):
    resource_path=root/'assets/practice-library/resources.json'
    if not resource_path.exists():return set()
    records=load(resource_path)
    keys={source_key(r['url']) for r in records}
    for r in records:
        keys.update(source_key(rel[k]) for rel in r['relationships'] for k in ('target','evidence'))
    question_path=root/'assets/practice-library/questions.json'
    if question_path.exists():
        questions=validate_questions(json.loads(question_path.read_text(encoding='utf-8')),records)
        keys.update(source_key(s['url']) for q in questions for s in q['sources'])
    return keys

def cleared_external_legacy_links(assets,links,approved):
    if any('wp-content/' in value for value in assets):return False
    for value,_,_ in links:
        if 'wp-content/' not in value:continue
        try:
            key=source_key(value)
            if urlsplit(key).hostname=='publicservicetransformation.org' or key not in approved:return False
        except ValueError:return False
    return True
