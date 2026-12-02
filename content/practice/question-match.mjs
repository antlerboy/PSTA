const stop = new Set('a an and are as at be been being but by can could did do does for from had has have how i if in into is it its me my need of on or our please should so that the their them there these they this to us was we were what when where which who why will with without would you your help'.split(' '));
export function normalise(value) {
  return String(value).normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
    .replace(/\bco[ -]?design\b/g,'codesign').replace(/\bco[ -]?production\b/g,'coproduction')
    .replace(/\bhome[ -]?care\b/g,'homecare').replace(/\bturning back\b/g,'drift')
    .replace(/\b(erosion|eroding|drifting|drifts|reverting)\b/g,'drift')
    .replace(/\beia\b/g,'equality').replace(/\b(bankrupt|insolvent)\b/g,'bust');
}
export function queryTerms(query) {
  return [...new Set(normalise(query).split(/[^a-z0-9]+/).filter(word=>word.length>1&&!stop.has(word)))];
}
export function scoreQuestion(question,query) {
  const terms=queryTerms(query);
  if(!terms.length)return 1;
  const title=normalise(question.question);
  const text=normalise([question.question,...question.answer,...question.topics,...question.audience].join(' '));
  let matched=0,score=0;
  for(const term of terms)if(text.includes(term)){matched++;score+=title.includes(term)?5:1;}
  // Long descriptions contain incidental words. Rank useful matches instead of
  // requiring a visitor to reproduce the catalogue's exact sentence.
  const needed=terms.length<=3?terms.length:Math.ceil(terms.length*.6);
  return matched>=needed?score:0;
}
