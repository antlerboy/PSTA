import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {scoreQuestion} from '../content/practice/question-match.mjs';
const questions=JSON.parse(fs.readFileSync(new URL('../content/practice/questions.json',import.meta.url),'utf8'));
const examples=[
 ['The business case is done but I need to produce the Equality Impact Assessment within24 hours what do I do','equality-assessment-tomorrow'],
 ['How do I build genuine codesign into my planning without breaking the bank','affordable-genuine-codesign'],
 ['Where can I go for a learning community and moral support','systems-peer-support-when-practice-is-lonely'],
 ['My provider has gone bust what do I do','provider-gone-bust'],
 ['Patch-based homecare by a process of erosion and exception is turning into the old model help','systems-homecare-patch-drift']
];
for(const [query,id] of examples)test('Finds the real predicament: '+id,()=>{
 const matches=questions.map(q=>({id:q.id,score:scoreQuestion(q,query)})).filter(x=>x.score>0).sort((a,b)=>b.score-a.score);
 assert(matches.slice(0,3).some(x=>x.id===id),'Expected the concrete answer among the first three results');
});
test('Unknown terms produce an honest no-result state',()=>assert(questions.every(q=>scoreQuestion(q,'zzzx-no-such-predicament')===0)));
