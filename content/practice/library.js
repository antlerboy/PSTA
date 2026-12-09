const BASE = '/community/practice/';
const STORAGE = 'psta-practice-reading-v1';
const form = document.querySelector('#practice-filters');
const filterKeys = Array.from(form.querySelectorAll('select[name]:not([name="sort"])'), control => control.name);
const fields = ['q', ...filterKeys, 'sort'];
const results = document.querySelector('#practice-results');
const status = document.querySelector('#practice-status');
const readingStatus = document.querySelector('#reading-status');
let records = [];
let saved = new Set();
let storageAvailable = true;
let onlySaved = false;
const readingActions = ['export-reading','share-reading','clear-reading','saved-only'].map(id=>document.getElementById(id));
for (const action of readingActions) action.disabled = true;
const normal = s => String(s).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\bco[ -]?design\b/g,'codesign').replace(/\bco[ -]?production\b/g,'coproduction');
const node = (tag, content, cls) => { const n = document.createElement(tag); if (content) n.textContent = content; if (cls) n.className = cls; return n; };
function validIds(values) { return values.filter(id => records.some(r => r.id === id)); }
function persist() {
  try { localStorage.setItem(STORAGE, JSON.stringify([...saved])); }
  catch { storageAvailable = false; }
  readingStatus.textContent = `${saved.size} saved. ${storageAvailable ? 'Stored in this browser.' : 'Browser storage unavailable; this set lasts for this visit. Download it to keep it.'}`;
}
function readUrl() {
  const params = new URLSearchParams(location.search);
  for (const key of fields) {
    const parameter = params.get(key) || (key === 'sort' ? 'relevance' : '');
    const value = key === 'audience' ? parameter.trim().toLowerCase() : parameter;
    if (key === 'q' || [...form.elements[key].options].some(o => o.value === value)) form.elements[key].value = value;
    else form.elements[key].value = '';
  }
  onlySaved = params.get('saved') === '1';
  if (params.has('set')) {
    saved = new Set([...saved, ...validIds((params.get('set') || '').split(',').slice(0, 200))]);
    persist();
  }
  render();
}
function writeUrl() {
  const url = new URL(location.href);
  for (const key of fields) {
    const value = form.elements[key].value;
    if (value && !(key === 'sort' && value === 'relevance')) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  if (onlySaved) url.searchParams.set('saved', '1'); else url.searchParams.delete('saved');
  // A shared set is a snapshot. Later changes use the browser's current set.
  url.searchParams.delete('set');
  if (url.href === location.href) return;
  history.pushState(null, '', url);
  render();
}
function card(r) {
  const article = node('article', '', 'practice-card');
  article.append(node('p', r.type, 'practice-kicker'));
  const h3 = node('h3'); const link = node('a', r.title); link.href = BASE + 'resources/' + r.id + '/'; h3.append(link); article.append(h3);
  article.append(node('p', r.summary));
  article.append(node('p', `${r.organisation} · ${r.author.join(', ')}`, 'practice-meta'));
  const button = node('button', saved.has(r.id) ? 'Remove from reading set' : 'Save to reading set', 'practice-save');
  button.type = 'button'; button.setAttribute('aria-pressed', String(saved.has(r.id))); button.setAttribute('aria-label', `${saved.has(r.id) ? 'Remove' : 'Save'} ${r.title}`);
  button.addEventListener('click', () => {
    if (saved.has(r.id)) saved.delete(r.id); else saved.add(r.id);
    persist();
    const current = new URL(location.href); current.searchParams.delete('set'); history.replaceState(null, '', current);
    if (onlySaved) { render(); (results.querySelector('button') || document.querySelector('#saved-only')).focus(); }
    else { button.textContent = saved.has(r.id) ? 'Remove from reading set' : 'Save to reading set'; button.setAttribute('aria-pressed', String(saved.has(r.id))); button.setAttribute('aria-label', `${saved.has(r.id) ? 'Remove' : 'Save'} ${r.title}`); }
  });
  article.append(button); return article;
}
function render() {
  const query = normal(form.elements.q.value).trim().split(/\s+/).filter(Boolean);
  const selected = filterKeys.filter(key => form.elements[key].value);
  const matches = records.map(r => {
    const haystack = normal([r.title, r.summary, r.use, r.limits, r.organisation, ...r.author, ...r.topics, ...r.questions, ...r.setting, ...r.audience].join(' '));
    const score = query.reduce((n, q) => n + (normal(r.title).includes(q) ? 5 : haystack.includes(q) ? 1 : 0), 0);
    return {r, score, haystack};
  }).filter(({r, haystack}) =>
    query.every(q => haystack.includes(q)) && (!onlySaved || saved.has(r.id)) &&
    selected.every(key => {
      const value = form.elements[key].value;
      if (key === 'audience') return r.audience.some(label => label.trim().toLowerCase() === value);
      return Array.isArray(r[key]) ? r[key].includes(value) : r[key] === value;
    })
  );
  const sort = form.elements.sort.value;
  matches.sort((a, b) => (sort === 'recent' ? b.r.added.localeCompare(a.r.added) : sort === 'relevance' ? b.score - a.score : 0) || a.r.title.localeCompare(b.r.title, 'en-GB'));
  const frag = document.createDocumentFragment();
  if (matches.length) for (const {r} of matches) frag.append(card(r));
  else { const p = node('div', '', 'practice-empty'); p.append(node('h3', onlySaved && !saved.size ? 'Your reading set is empty' : 'No resources match these filters')); p.append(node('p', 'Try fewer terms or reset the filters. You can also suggest a public resource through the contribution route.')); frag.append(p); }
  results.replaceChildren(frag);
  status.textContent = `${matches.length} of ${records.length} public resources${onlySaved ? ' in your saved set' : ''}.`;
  document.querySelector('#saved-only').setAttribute('aria-pressed', String(onlySaved));
}
form.addEventListener('submit', event => { event.preventDefault(); writeUrl(); });
form.addEventListener('change', writeUrl);
form.addEventListener('reset', event => { event.preventDefault(); for (const k of fields) form.elements[k].value = k === 'sort' ? 'relevance' : ''; onlySaved = false; writeUrl(); });
document.querySelector('#saved-only').addEventListener('click', () => { onlySaved = !onlySaved; writeUrl(); });
window.addEventListener('popstate', readUrl);
document.querySelector('#export-reading').addEventListener('click', () => {
  const chosen = records.filter(r => saved.has(r.id));
  if (!chosen.length) { readingStatus.textContent = 'Save a resource before downloading a reading set.'; return; }
  const text = 'Public service practice – reading set\n\n' + chosen.map(r => `${r.title}\n${r.url}\n${r.summary}\n`).join('\n');
  const url = URL.createObjectURL(new Blob([text], {type:'text/plain;charset=utf-8'}));
  const a = node('a'); a.href = url; a.download = 'the PSTA public service practice reading set.txt'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  readingStatus.textContent = `Downloaded ${chosen.length} source links. Nothing was submitted.`;
});
document.querySelector('#share-reading').addEventListener('click', async () => {
  if (!saved.size) { readingStatus.textContent = 'Save a resource before sharing a reading set.'; return; }
  const url = new URL(BASE, location.origin); url.searchParams.set('set', [...saved].join(',')); url.searchParams.set('saved', '1');
  try { await navigator.clipboard.writeText(url.href); readingStatus.textContent = 'Reading set link copied. Anyone with the link can see your selection.'; }
  catch { const input = node('input'); input.value = url.href; input.setAttribute('aria-label', 'Reading set link to copy'); readingStatus.replaceChildren(node('span', 'Copy this link: '), input); input.focus(); input.select(); }
});
document.querySelector('#clear-reading').addEventListener('click', () => { saved.clear(); const current = new URL(location.href); current.searchParams.delete('set'); history.replaceState(null, '', current); persist(); render(); });
try {
  const response = await fetch('/assets/practice-library/resources.json', {credentials:'omit'});
  if (!response.ok) throw new Error('Catalogue unavailable');
  records = await response.json();
  try { const raw = JSON.parse(localStorage.getItem(STORAGE) || '[]'); if (Array.isArray(raw)) saved = new Set(validIds(raw)); }
  catch { storageAvailable = false; }
  persist(); readUrl();
  for (const action of readingActions) action.disabled = false;
} catch {
  status.textContent = 'Interactive search couldn’t load. The full resource list below and its individual pages are still available. Reload to retry.';
  for (const control of form.elements) control.disabled = true;
}
