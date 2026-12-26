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

/* ---------- Null-Delusions terminal: replays docs/terminal.json ---------- */
const screen = $('#screen'), secs = ms => `${(ms / 1000).toFixed(1)} s`;
function lines({ question, steps, reply }) {
  const out = [['you', 'You:', question]]; let sent = 0, code = ''; const ran = steps.some(s => s.kind === 'run');
  for (const s of steps) {
    if (s.kind === 'context') out.push(['step', 'context', s.added ? 'facts about the installed library attached' : 'nothing to attach']);
    if (s.kind === 'reply') { out.push(['step', 'gemini', `${s.code ? 'replied with a program' : 'replied'} after ${secs(s.ms - sent)}`]); if (ran && s.code && s.code !== code) out.push(['code', '', s.code]); code = s.code; }
    if (s.kind === 'check') out.push(s.ok ? ['step', 'syntax', s.blocks ? 'code is valid' : 'no code to check'] : ['step bad', 'syntax', `sent back to Gemini: ${s.error}`]);
    if (s.kind === 'run') out.push(['step', 'python', 'program run in a separate process']);
    sent = s.ms;
  }
  if (code && !ran) out.push(['step', 'python', 'not run, because you asked for code']);
  return [...out, ['answer', '', reply]];
}
fetch('terminal.json').then(r => r.ok ? r.json() : Promise.reject()).then(({ recorded, runs }) => {
  const tidy = t => t.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(); let timers = [];
  const add = ([kind, name, body]) => { screen.append(el('p', { className: kind + (name ? '' : ' wide') }, ...(name ? [el('b', { textContent: name })] : []), el('span', { textContent: body }))); screen.scrollTop = screen.scrollHeight; };
  const stop = () => { timers.forEach(clearTimeout); timers = []; };
  const buttons = runs.map((run, i) => el('button', { type: 'button', textContent: run.question, onclick: () => play(i) })); $('#asks').append(...buttons);
  function play(i) {
    stop(); press(buttons, buttons[i]); screen.replaceChildren(); let at = 0;
    for (const line of lines(runs[i])) { if (still) { add(line); continue; } timers.push(setTimeout(add, at, line)); at += line[1] === 'context' ? 900 : 450; }
  }
  const say = body => { stop(); add(['step wide', '', body]); };
  $('#prompt').addEventListener('submit', e => {
    e.preventDefault(); const raw = $('#ask').value.trim(), t = tidy(raw); $('#ask').value = ''; if (!t) return;
    if (t === 'clear') { stop(); screen.replaceChildren(); return; }
    const i = /^\d+$/.test(t) ? t - 1 : runs.findIndex(r => tidy(r.question) === t);
    if (runs[i]) return play(i);
    stop(); add(['you', 'You:', raw]);
    say((t === 'help' ? '' : 'This page replays recorded answers, so it can only answer these. Run the project yourself to ask anything.\n') + runs.map((r, n) => `${n + 1}  ${r.question}`).join('\n') + '\nclear  empties the screen');
  });
  $('#recorded').textContent = `, recorded on ${new Date(recorded + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}`;
  $('#ask').placeholder = `Type 1 to ${runs.length}, or help`;
  new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { if (!screen.childElementCount) play(0); o.disconnect(); } }, { threshold: .5 }).observe(screen);
}).catch(() => { $('.talk').hidden = true; });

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
