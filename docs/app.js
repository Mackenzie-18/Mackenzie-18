const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const press = (all, one) => all.forEach(b => b.setAttribute('aria-pressed', b === one));

/* ---------- theme ---------- */
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
function theme(name) {
  document.documentElement.dataset.theme = name;
  $('#theme').textContent = name === 'dark' ? 'Light' : 'Dark';
  $('#theme').setAttribute('aria-label', `Switch to ${name === 'dark' ? 'light' : 'dark'} theme`);
  $('meta[name=theme-color]').content = name === 'dark' ? '#0c0e10' : '#f2f4f4';
  dispatchEvent(new Event('themechange'));
}
theme(store.get('mf-theme') || (matchMedia('(prefers-color-scheme:light)').matches ? 'light' : 'dark'));
$('#theme').addEventListener('click', () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; theme(t); store.set('mf-theme', t); });

/* ---------- which section is on screen ---------- */
const links = $$('nav a'), spots = links.map(a => $(a.hash));
const mark = () => {
  let on = -1; spots.forEach((s, i) => { if (s.getBoundingClientRect().top < innerHeight * .4) on = i; });
  if (scrollY + innerHeight > document.documentElement.scrollHeight - 4) on = links.length - 1;
  links.forEach((a, i) => i === on ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'));
};
addEventListener('scroll', mark, { passive: true }); mark();

/* ---------- Scene pictures: F-22 and The Fall ---------- */
const ALT = { sunset: 'Rear view on the runway at sunset with afterburner', night: 'Front view in rain at night on a wet ramp', 'hard-turn': 'Hard turn at altitude with vapour over the wings',
  hangar: 'The aircraft in a hangar', cockpit: 'Open canopy with pilot and ejection seat', 'weapon-bays': 'Open weapon bays seen from low at the side', 'how-it-is-built': 'Wireframe at the tail, clay in the middle, finished paint at the nose' };
$$('.scenes').forEach(box => {
  const shots = [...box.querySelectorAll('[data-img]')], scene = box.querySelector('img'), caption = box.querySelector('.caption'); let want = '';
  shots.forEach(b => {
    const src = `img/${b.dataset.img}.jpg`;
    b.addEventListener('pointerenter', () => { new Image().src = src; }, { once: true });
    b.addEventListener('click', async () => {
      press(shots, b); want = src; const next = new Image(); next.src = src;
      if (caption) { caption.children[0].textContent = b.dataset.title; caption.children[1].textContent = b.dataset.note; }
      try { await next.decode(); } catch { return; }
      if (want !== src) return;
      scene.style.opacity = 0;
      setTimeout(() => { if (want === src) { scene.src = src; scene.alt = b.dataset.alt || ALT[b.dataset.img]; scene.style.opacity = 1; } }, still ? 0 : 200);
    });
  });
});
$$('#rounds li').forEach((li, i) => { const bar = el('i'); bar.style.setProperty('--n', li.dataset.n); bar.style.setProperty('--i', i); li.prepend(bar); });
new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { es[0].target.classList.add('in'); o.disconnect(); } }, { threshold: .6 }).observe($('#rounds'));

/* ---------- Null-Delusions walkthrough ---------- */
const CASES = {
  count: [['Add context', 'Installed library details are attached when a message mentions them. None needed here.'],
    ['Ask Gemini', 'The prompt asks for a program, not a guess.', 'print(sum("l" in m.lower()\n  for m in months))'],
    ['Check syntax', 'The code is parsed into a syntax tree. It is valid.'], ['Run it', 'A separate Python process, stopped after 10 seconds.'], ['Reply', 'The calculated output is shown.', 'Python calculated output- 2']],
  broken: [['Ask Gemini', 'The reply contains a code block.', 'for m in months print(m)'], ['Check syntax', 'Parsing fails, and the exact line is known.', 'line 1: invalid syntax'],
    ['Send it back', 'The error goes to the model, up to two times.'], ['Check again', 'The corrected code parses.', 'for m in months: print(m)'], ['Reply', 'Still broken after two retries? The app says so instead of showing it.']],
  code: [['Add context', 'Installed library details are attached when a message mentions them. None needed here.'], ['Ask Gemini', 'The reply contains the function.', 's[::-1]'],
    ['Check syntax', 'The code is parsed into a syntax tree. It is valid.'], ['Skip running', 'You asked for code, so it is shown and not run.'], ['Reply', 'The code appears with a copy button.']],
};
const cases = $$('[data-case]'); let timers = [];
function trace(name, instant) {
  timers.forEach(clearTimeout); timers = [];
  const items = CASES[name].map(([title, body, code]) => el('li', {}, el('b', { textContent: title }), el('span', { textContent: body }), ...(code ? [el('code', { textContent: code })] : [])));
  $('#trace').replaceChildren(...items);
  items.forEach((li, i) => instant || still ? li.classList.add('on') : timers.push(setTimeout(() => li.classList.add('on'), 120 + i * 520)));
}
cases.forEach(b => b.addEventListener('click', () => { press(cases, b); trace(b.dataset.case); }));
trace('count', true);
new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { trace($('[data-case][aria-pressed=true]').dataset.case); o.disconnect(); } }, { threshold: .7 }).observe($('#trace'));

/* ---------- checkers ---------- */
{
  let rules, worker, board, picked = null, moves = new Map(), busy = false, last = [], id = 0, over = false;
  const grid = $('#board'), say = t => { $('#turn').textContent = t; }, where = i => `${'abcdefgh'[i & 7]}${8 - (i >> 3)}`;
  const name = p => p === 0 ? 'empty' : `${p < 0 ? 'your' : 'engine'} ${Math.abs(p) === 2 ? 'king' : 'piece'}`;
  const cells = Array.from({ length: 64 }, (_, i) => {
    const dark = ((i >> 3) + (i & 7)) % 2 === 1, c = el(dark ? 'button' : 'div', { className: dark ? 'dark' : '' });
    if (dark) { c.type = 'button'; c.addEventListener('click', () => tap(i)); } else c.setAttribute('aria-hidden', 'true');
    return c;
  });
  for (let r = 0; r < 8; r++) { const row = el('div'); row.setAttribute('role', 'row'); row.style.display = 'contents'; row.append(...cells.slice(r * 8, r * 8 + 8)); grid.append(row); }
  const draw = () => cells.forEach((c, i) => {
    if (c.tagName !== 'BUTTON') return;
    const p = board[i], to = moves.has(i);
    c.className = `dark${p < 0 || to ? ' can' : ''}${picked === i ? ' sel' : ''}${to ? ' to' : ''}${last.includes(i) ? ' last' : ''}`;
    c.replaceChildren(...(p ? [el('span', { className: `man ${p < 0 ? 'you' : 'cpu'}${Math.abs(p) === 2 ? ' king' : ''}` })] : []));
    c.setAttribute('aria-label', `${where(i)}, ${name(p)}${to ? ', move here' : ''}`);
  });
  const slide = (from, to) => {
    const man = cells[to].firstChild; if (!man || still) return;
    const a = cells[from].getBoundingClientRect(), b = cells[to].getBoundingClientRect();
    cells[to].style.zIndex = 3;
    man.animate([{ transform: `translate(${a.x - b.x}px,${a.y - b.y}px)` }, { transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.3,.7,.2,1)' }).onfinish = () => { cells[to].style.zIndex = ''; };
  };
  const apply = m => { board = rules.play(board, m.from, m.to, m.taken); last = [m.from, m.to]; picked = null; moves = new Map(); draw(); slide(m.from, m.to); };
  const canMove = side => board.some((p, i) => p * side > 0 && rules.movesOf(board, i).size);
  const ended = () => {
    const w = rules.winner(board) || (!canMove(busy ? 1 : -1) ? (busy ? -1 : 1) : 0);
    if (w) { over = true; busy = false; say(w < 0 ? 'You win. Good game.' : 'The engine wins this one.'); }
    return w;
  };
  function tap(i) {
    if (busy || over) return;
    if (moves.has(i)) { apply({ from: picked, to: i, taken: moves.get(i) }); busy = true; if (!ended()) think(); return; }
    if (board[i] < 0) { picked = i; moves = rules.movesOf(board, i); say(moves.size ? 'Now pick a marked square.' : 'That piece cannot move yet.'); } else { picked = null; moves = new Map(); }
    draw();
  }
  function think() { say('The engine is thinking.'); worker.postMessage({ id: ++id, board, depth: +$('#depth').value, prune: $('#prune').checked }); }
  function reply({ data }) {
    if (data.id !== id) return;
    $('#nodes').textContent = data.nodes.toLocaleString('en'); $('#ms').textContent = `${data.ms < 10 ? data.ms.toFixed(1) : Math.round(data.ms)} ms`;
    $('#score').textContent = data.value > 0 ? `+${data.value}` : `${data.value}`.replace('-', '−');
    if (!data.move) { over = true; busy = false; say('You win. The engine has no moves.'); return; }
    apply(data.move); busy = false;
    if (!ended()) say(data.move.taken.length ? `The engine took ${data.move.taken.length === 1 ? 'a piece' : `${data.move.taken.length} pieces`}. Your move.` : 'Your move.');
  }
  const reset = () => { id++; board = rules.start(); picked = null; moves = new Map(); last = []; busy = over = false; $('#nodes').textContent = '0'; $('#ms').textContent = '0 ms'; $('#score').textContent = '0'; say('Your move. Pick a light piece.'); draw(); };
  $('#depth').addEventListener('input', e => { $('#depthOut').textContent = e.target.value; });
  $('#again').addEventListener('click', () => { if (busy) { worker.terminate(); worker = new Worker('checkers.js'); worker.onmessage = reply; } reset(); });
  const s = el('script', { src: 'checkers.js' });
  s.onload = () => { rules = { start, winner, movesOf, play }; worker = new Worker('checkers.js'); worker.onmessage = reply; reset(); };
  document.head.append(s);
}

/* ---------- details from profile.json, saved daily to data.json ---------- */
const safe = url => /^(https:\/\/|mailto:)/.test(url || '');
const nice = iso => new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
fetch('data.json').then(r => r.json()).then(d => {
  $('#earlier').append(...d.earlier.map(p => el('li', {}, el('a', { href: `https://github.com/${d.username}/${p.repo}`, textContent: p.repo }), el('span', { textContent: `${p.text} ${p.tags}, ${p.year}.` }))));
  $('#kit').append(...d.toolkit.map(t => { const th = el('th', { textContent: t.tools }); th.scope = 'row'; return el('tr', {}, th, el('td', {}, `${t.area}. `, el('span', { textContent: t.used }))); }));
  const extra = d.contacts.filter(c => safe(c.url));
  $('#contacts').prepend(...extra.map(c => el('li', {}, el('a', { href: c.url, textContent: c.label }), el('span', { textContent: c.text }))));
  for (const p of d.projects) if (safe(p.live)) $(`[data-project="${p.repo}"]`)?.prepend(el('a', { className: 'button', href: p.live, textContent: 'Open the live demo' }));
  $('#actText').textContent = `${d.year} public contributions in the last 12 months, ${d.all} in total, across ${d.repos} public repositories.`;
  $('#updated').textContent = `Data updated ${nice(d.updated)}.`;
  const end = new Date(`${d.updated}T00:00:00Z`), first = new Date(end); first.setUTCDate(end.getUTCDate() - end.getUTCDay() - 52 * 7);
  let out = '', month = -1;
  for (let k = 0; ; k++) {
    const day = new Date(first); day.setUTCDate(first.getUTCDate() + k); if (day > end) break;
    const iso = day.toISOString().slice(0, 10), n = d.days[iso] || 0, x = Math.floor(k / 7) * 18.8, y = 20 + (k % 7) * 18.8;
    if (k % 7 === 0 && day.getUTCMonth() !== month) { if (day.getUTCDate() <= 7) out += `<text x="${x}" y="11">${day.toLocaleDateString('en', { month: 'short', timeZone: 'UTC' })}</text>`; month = day.getUTCMonth(); }
    out += `<rect x="${x}" y="${y}" width="15.6" height="15.6" rx="2" fill="${n ? 'var(--accent)' : 'var(--line)'}" opacity="${n ? Math.min(1, .5 + n * .1) : .55}">${n ? `<title>${n} on ${nice(iso)}</title>` : ''}</rect>`;
  }
  $('#cal').innerHTML = `<svg viewBox="0 0 994 152">${out}</svg>`;
  $('#cal').scrollLeft = 9999;   // on phones, show the latest months first
  $('#cal').setAttribute('aria-label', $('#actText').textContent);
}).catch(() => { $('#actText').textContent = 'Activity could not be loaded. It is also on GitHub.'; });
$('#print').addEventListener('click', () => print());
