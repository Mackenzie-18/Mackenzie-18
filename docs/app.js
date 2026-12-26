"use strict";
const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem("mf-" + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("mf-" + k, JSON.stringify(v)); } catch { /* private window */ } },
};
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
const replay = (n, cls) => { n.classList.remove(cls); void n.offsetWidth; n.classList.add(cls); };
let data = null;

/* ---------- 07 sound: quiet until the slider is moved ---------- */
let audio, volume = 0;
function blip(freq = 440, len = .12) {
  if (!volume) return;
  audio ||= new (window.AudioContext || window.webkitAudioContext)();
  audio.resume();
  const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime;
  o.frequency.setValueAtTime(freq, t); o.frequency.exponentialRampToValueAtTime(freq * 1.6, t + len);
  g.gain.setValueAtTime(volume * .16, t); g.gain.exponentialRampToValueAtTime(.0001, t + len);
  o.connect(g).connect(audio.destination); o.start(t); o.stop(t + len);
}
{
  const box = $("squeeze"), input = $("volume"); let last = 0, timer;
  input.addEventListener("input", () => {
    const v = +input.value; volume = v / 100;
    box.style.setProperty("--v", v);
    box.style.setProperty("--q", clamp(1 - Math.abs(v - last) * .035, .74, 1)); last = v;
    input.setAttribute("aria-valuetext", v ? v + "%" : "Off");
    clearTimeout(timer); timer = setTimeout(() => { box.style.setProperty("--q", 1); blip(300 + v * 4); }, 90);
  });
  input.value = 0; input.setAttribute("aria-valuetext", "Off");
}

/* ---------- 06 jelly toggle ---------- */
{
  const b = $("theme"), set = light => {
    document.documentElement.dataset.theme = light ? "light" : "dark"; b.setAttribute("aria-checked", light); drawSkyline();
  };
  var applyTheme = () => set(store.get("light", matchMedia("(prefers-color-scheme:light)").matches));
  b.addEventListener("click", () => { const l = b.getAttribute("aria-checked") !== "true"; store.set("light", l); set(l); replay(b, "wob"); blip(l ? 620 : 380); });
}

/* ---------- 08 plush rating ---------- */
{
  const box = $("plush"), show = n => {
    [...box.children].forEach((l, i) => l.classList.toggle("on", i < n));
    if (n) $("rated").textContent = `You gave it ${n} out of 5. Saved only in this browser.`;
  };
  const saved = store.get("rating", 0);
  for (let i = 1; i <= 5; i++) {
    const input = el("input", { type: "radio", name: "rating", value: i, checked: i === saved, ariaLabel: `${i} out of 5` });
    input.addEventListener("change", () => { store.set("rating", i); show(i); blip(300 + i * 90); });
    box.append(el("label", {}, input, String(i)));
  }
  show(saved);
}

/* ---------- 01 inflate to confirm ---------- */
{
  const b = $("inflate"), label = b.querySelector("b"), idle = label.textContent;
  let air = 0, held = false, raf = 0, before = 0;
  const tick = now => {
    const dt = Math.min(300, now - before); before = now;
    air = clamp(air + (held ? dt / 900 : -dt / 260), 0, 1);
    b.style.setProperty("--air", air); b.classList.toggle("full", air === 1);
    label.textContent = air === 1 ? "Release to open" : held ? "Keep holding" : idle;
    raf = (held && air < 1) || (!held && air > 0) ? requestAnimationFrame(tick) : 0;
  };
  const run = () => { if (!raf) { before = performance.now(); raf = requestAnimationFrame(tick); } };
  const down = () => { if (!held) { held = true; run(); blip(200, .3); } };
  const up = ok => { if (!held) return; held = false; if (ok && air === 1) { blip(880, .2); window.open("https://github.com/Mackenzie-18", "_blank", "noopener"); } run(); };
  b.addEventListener("pointerdown", e => { if (e.button === 0) { b.setPointerCapture(e.pointerId); down(); } });
  b.addEventListener("pointerup", () => up(true));
  b.addEventListener("pointercancel", () => up(false));
  b.addEventListener("contextmenu", e => e.preventDefault());
  b.addEventListener("keydown", e => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); down(); } });
  b.addEventListener("keyup", e => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); up(true); } });
  b.addEventListener("blur", () => up(false));
}

/* ---------- projects: 03 bubbles, 05 pinch, 09 cart ---------- */
const picked = new Set(), hidden = new Set(), cart = new Set(store.get("cart", []));
const tagsOf = p => p.tags.split("·").map(s => s.trim());

function renderBubbles() {
  const tags = [...new Set(data.projects.flatMap(tagsOf))];
  $("bubbles").replaceChildren(...tags.map(tag => {
    const b = el("button", { type: "button", className: "bubble", textContent: tag });
    b.setAttribute("aria-pressed", picked.has(tag));
    b.addEventListener("click", () => {
      picked.has(tag) ? picked.delete(tag) : picked.add(tag);
      b.setAttribute("aria-pressed", picked.has(tag)); blip(picked.has(tag) ? 560 : 340); filter();
    });
    return b;
  }));
}
function filter() {
  let shown = 0;
  for (const card of $("grid").children) {
    const p = card.project, on = !hidden.has(p.repo) && (!picked.size || tagsOf(p).some(t => picked.has(t)));
    card.hidden = !on; shown += on;
  }
  const line = $("count"); line.textContent = `Showing ${shown} of ${data.projects.length}. Pinch a card to hide it. `;
  if (hidden.size || picked.size) {
    const all = el("button", { type: "button", textContent: "Show all" });
    all.addEventListener("click", () => { hidden.clear(); picked.clear(); $("toast").hidden = true; renderBubbles(); filter(); });
    line.append(all);
  }
}
let toastTimer;
function hide(card) {
  if (card.classList.contains("gone")) return;
  const repo = card.project.repo; card.classList.add("gone"); blip(180, .2);
  setTimeout(() => {
    hidden.add(repo); card.classList.remove("gone", "pinching"); card.style.removeProperty("--s"); filter();
    const t = $("toast"); t.firstElementChild.textContent = `${repo} hidden`; t.hidden = false;
    t.lastElementChild.onclick = () => { hidden.delete(repo); t.hidden = true; filter(); blip(500); };
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
  }, calm ? 0 : 320);
}
function pinchable(card) {
  const pts = new Map(); let start = 0, scale = 1, timer;
  const gap = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  const apply = s => { scale = clamp(s, .4, 1); card.classList.add("pinching"); card.style.setProperty("--s", scale); };
  const settle = () => { if (scale < .68) hide(card); else { card.classList.remove("pinching"); card.style.setProperty("--s", 1); } scale = 1; };
  card.addEventListener("pointerdown", e => { if (e.pointerType === "touch") { pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); if (pts.size === 2) start = gap(); } });
  card.addEventListener("pointermove", e => {
    if (pts.has(e.pointerId)) { pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); if (pts.size === 2 && start) apply(gap() / start); return; }
    if (calm || e.pointerType !== "mouse") return;
    const r = card.getBoundingClientRect(), k = card.classList.contains("wide") ? 5 : 12;
    card.style.setProperty("--ry", ((e.clientX - r.left) / r.width - .5) * k + "deg");
    card.style.setProperty("--rx", (.5 - (e.clientY - r.top) / r.height) * k + "deg");
  });
  const end = e => { if (pts.delete(e.pointerId) && start) { start = 0; settle(); } };
  card.addEventListener("pointerup", end); card.addEventListener("pointercancel", end);
  card.addEventListener("pointerleave", () => { card.style.setProperty("--rx", "0deg"); card.style.setProperty("--ry", "0deg"); });
  // A trackpad pinch arrives as ctrl + wheel. Zooming in is left to the browser.
  card.addEventListener("wheel", e => {
    if (!e.ctrlKey || e.deltaY <= 0) return;
    e.preventDefault(); apply(scale - clamp(e.deltaY, 1, 24) * .009); clearTimeout(timer); timer = setTimeout(settle, 140);
  }, { passive: false });
}
function renderCards() {
  $("grid").replaceChildren(...data.projects.map(p => {
    const card = el("article", { className: "card glass" + (p.wide ? " wide" : "") }); card.project = p;
    const save = el("button", { type: "button", textContent: "+", title: "Save" }), x = el("button", { type: "button", textContent: "×", title: "Hide" });
    save.ariaLabel = `Save ${p.repo}`; x.ariaLabel = `Hide ${p.repo}`;
    save.addEventListener("click", () => { cart.has(p.repo) ? cart.delete(p.repo) : cart.add(p.repo); renderCart(true); });
    x.addEventListener("click", () => hide(card)); card.saveButton = save;
    card.append(
      el("img", { src: "peek/" + encodeURIComponent(p.peek), alt: `Preview of ${p.repo}` }),
      el("div", { className: "tools" }, save, x),
      el("h3", {}, el("a", { href: `https://github.com/${data.username}/${encodeURIComponent(p.repo)}`, textContent: p.repo, draggable: false })),
      el("p", { textContent: p.text }), el("small", { textContent: p.tags }));
    pinchable(card); return card;
  }));
}
function renderCart(bounce) {
  const names = data.projects.map(p => p.repo).filter(r => cart.has(r)), pill = $("cartpill"), list = $("cartlist");
  store.set("cart", names); $("cart").hidden = !names.length; pill.textContent = `Saved ${names.length}`;
  if (!names.length) { list.hidden = true; pill.setAttribute("aria-expanded", false); }
  list.replaceChildren(...names.map(r => {
    const rm = el("button", { type: "button", textContent: "×" }); rm.ariaLabel = `Remove ${r}`;
    rm.addEventListener("click", () => { cart.delete(r); renderCart(true); });
    return el("div", {}, el("a", { href: `https://github.com/${data.username}/${encodeURIComponent(r)}`, textContent: r }), rm);
  }));
  for (const c of $("grid").children) { const on = cart.has(c.project.repo); c.saveButton.setAttribute("aria-pressed", on); c.saveButton.textContent = on ? "✓" : "+"; }
  if (bounce) { replay(pill, "boing"); blip(640); }
}
$("cartpill").addEventListener("click", () => { const l = $("cartlist"); l.hidden = !l.hidden; $("cartpill").setAttribute("aria-expanded", !l.hidden); replay($("cartpill"), "boing"); blip(460); });

/* ---------- 3D contribution skyline ---------- */
const sky = { yaw: -.2, hits: [] };
const nice = iso => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
function drawSkyline() {
  const cv = $("skyline"), w = cv.clientWidth, h = cv.clientHeight; if (!data || !w) return;
  const dpr = Math.min(2, devicePixelRatio || 1); cv.width = w * dpr; cv.height = h * dpr;
  const g = cv.getContext("2d"); g.scale(dpr, dpr);
  const light = document.documentElement.dataset.theme === "light";
  const cells = light ? ["#d3daee", "#62c5da", "#2fb0ca", "#0e8aa5", "#0b5569"] : ["#2a3350", "#1b7f95", "#12a3bf", "#22d3ee", "#a5f3fc"];
  const weeks = w < 480 ? 27 : 53, half = weeks / 2;      // half a year on phones
  const end = new Date(data.updated + "T00:00:00Z"), start = new Date(end); start.setUTCDate(end.getUTCDate() - end.getUTCDay() - (weeks - 1) * 7);
  const cy = Math.cos(sky.yaw), sy = Math.sin(sky.yaw), pitch = .62;
  const unit = Math.min(w / (weeks + 5) / Math.max(cy, .6), h * .4 / ((half * Math.abs(sy) + 5.3 * cy) * pitch));
  const proj = (x, z, y) => { const X = x * cy - z * sy, Z = x * sy + z * cy; return [w / 2 + X * unit, h * .58 + Z * unit * pitch - y]; };
  const face = (p, c, shade) => { g.beginPath(); p.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.fillStyle = c; g.fill(); if (shade) { g.fillStyle = `rgba(0,0,0,${shade})`; g.fill(); } };
  const boxes = []; sky.hits = [];
  for (let c = 0; c < weeks; c++) for (let r = 0; r < 7; r++) {
    const d = new Date(start); d.setUTCDate(start.getUTCDate() + c * 7 + r); if (d > end) continue;
    const iso = d.toISOString().slice(0, 10), n = data.days[iso] || 0, x = c - half, z = (r - 3.5) * 1.5;
    boxes.push({ x, z, n, iso, depth: (x + .5) * sy + (z + .6) * cy });
  }
  const s = .43, corners = b => [[b.x - s, b.z - s * 1.4], [b.x + s, b.z - s * 1.4], [b.x + s, b.z + s * 1.4], [b.x - s, b.z + s * 1.4]];
  for (const b of boxes) face(corners(b).map(([x, z]) => proj(x, z, 0)), cells[0]);
  for (const b of boxes.filter(b => b.n).sort((p, q) => p.depth - q.depth)) {
    const c = corners(b), ht = Math.min(h * .36, 12 + 20 * Math.sqrt(b.n)), col = cells[b.n < 3 ? 1 : b.n < 6 ? 2 : b.n < 10 ? 3 : 4];
    const normal = [[0, -1], [1, 0], [0, 1], [-1, 0]];
    for (let i = 0; i < 4; i++) { const [nx, nz] = normal[i]; if (nx * sy + nz * cy <= 0) continue; const [p, q] = [c[i], c[(i + 1) % 4]]; face([proj(...p, 0), proj(...q, 0), proj(...q, ht), proj(...p, ht)], col, nz ? .2 : .42); }
    face(c.map(([x, z]) => proj(x, z, ht)), col);
    const [hx, hy] = proj(b.x, b.z, ht); sky.hits.push({ x: hx, y: hy, h: ht, text: `${b.n} contribution${b.n > 1 ? "s" : ""}, ${nice(b.iso)}` });
  }
}
{
  const cv = $("skyline"), tip = $("tip"); let from = null;
  const turn = v => { sky.yaw = clamp(v, -1.1, 1.1); tip.hidden = true; drawSkyline(); };
  cv.addEventListener("pointerdown", e => { from = { x: e.clientX, yaw: sky.yaw }; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", e => {
    if (from) return turn(from.yaw - (e.clientX - from.x) * .005);
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const hit = sky.hits.findLast(p => Math.abs(p.x - x) < 12 && y > p.y - 12 && y < p.y + p.h + 8);
    tip.hidden = !hit; if (hit) { tip.textContent = hit.text; tip.style.left = clamp(cv.offsetLeft + hit.x, 100, cv.offsetWidth - 60) + "px"; tip.style.top = cv.offsetTop + hit.y + "px"; }
  });
  const stop = () => { from = null; }; cv.addEventListener("pointerup", stop); cv.addEventListener("pointercancel", stop);
  cv.addEventListener("pointerleave", () => { tip.hidden = true; });
  cv.addEventListener("keydown", e => { const k = { ArrowLeft: -.12, ArrowRight: .12 }[e.key]; if (k) { e.preventDefault(); turn(sky.yaw + k); } });
  addEventListener("resize", drawSkyline);
}
function renderStats() {
  $("stats").replaceChildren(...[["all time", data.all], ["last 12 months", data.year], ["longest streak, days", data.longest], ["public repos", data.repos]]
    .map(([k, v]) => el("div", {}, el("dt", { textContent: k }), el("dd", { textContent: v }))));
  drawSkyline();
}

/* ---------- 02 slingshot refresh ---------- */
async function load(live) {
  const get = async url => { const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error(r.status); return r.json(); };
  if (!live) return get("data.json");
  try { return await get("https://raw.githubusercontent.com/Mackenzie-18/Mackenzie-18/main/docs/data.json"); } catch { return get("data.json"); }
}
{
  const knob = $("knob"), band = $("band"); let from = null, x = 0, y = 0, busy = false, moved = false;
  const put = () => { knob.style.transform = `translate(${x}px,${y}px)`; band.setAttribute("d", `M-70 14Q${x * 1.4} ${14 + y * 1.25} ${x} ${14 + y}Q${x * 1.4} ${14 + y * 1.25} 70 14`); };
  const fling = (vx, vy) => {
    if (calm) { x = y = 0; return put(); }
    let last = performance.now();
    const step = now => {
      const dt = Math.min(.032, (now - last) / 1000); last = now;
      vx += (-x * 260 - vx * 11) * dt; vy += (-y * 260 - vy * 11) * dt; x += vx * dt; y += vy * dt; put();
      if (!from && Math.abs(x) + Math.abs(y) + Math.abs(vx) + Math.abs(vy) > 1.5) requestAnimationFrame(step); else if (!from) { x = y = 0; put(); }
    };
    requestAnimationFrame(step);
  };
  const refresh = async () => {
    if (busy) return; busy = true; knob.classList.add("spin"); $("fresh").textContent = "Refreshing";
    try {
      const [fresh] = await Promise.all([load(true), new Promise(r => setTimeout(r, 600))]);
      data = { ...data, ...fresh, projects: data.projects }; renderStats(); $("fresh").textContent = `Up to date. GitHub data from ${nice(data.updated)}.`; blip(740, .2);
    } catch { $("fresh").textContent = "Couldn't refresh. Check your connection and try again."; }
    knob.classList.remove("spin"); busy = false;
  };
  knob.addEventListener("pointerdown", e => { from = { x: e.clientX, y: e.clientY }; moved = false; knob.setPointerCapture(e.pointerId); });
  knob.addEventListener("pointermove", e => { if (!from) return; x = clamp(e.clientX - from.x, -60, 60); y = clamp(e.clientY - from.y, 0, 110); moved ||= Math.hypot(x, y) > 6; put(); });
  const release = ok => { if (!from) return; from = null; const go = ok && y > 45; fling(-x * 14, -y * 16); if (go) refresh(); else if (moved) $("fresh").textContent = "Pull a little further"; };
  knob.addEventListener("pointerup", () => release(true)); knob.addEventListener("pointercancel", () => release(false));
  knob.addEventListener("click", e => { if (e.detail === 0) refresh(); });   // keyboard and screen readers
  put();
}

/* ---------- 04 squishy dock ---------- */
{
  const dock = $("dock"), links = [...dock.children];
  if (!calm && matchMedia("(hover:hover)").matches) {
    dock.addEventListener("pointermove", e => links.forEach(a => { const r = a.getBoundingClientRect(), d = Math.abs(e.clientX - r.left - r.width / 2); a.style.setProperty("--k", 1 + .42 * Math.exp(-d * d / 3600)); }));
    dock.addEventListener("pointerleave", () => links.forEach(a => a.style.setProperty("--k", 1)));
  }
  links.forEach((a, i) => a.addEventListener("click", () => blip(360 + i * 70)));
  const seen = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) links.forEach(a => a.hash === "#" + e.target.id ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")); }), { rootMargin: "-45% 0px -50%" });
  links.forEach(a => seen.observe(document.querySelector(a.hash)));
  if (navigator.userAgentData?.brands?.some(b => b.brand === "Chromium")) document.documentElement.classList.add("refract");
}

/* ---------- 3D liquid glass drops (WebGL) ---------- */
{
  const cv = $("drops"), gl = cv.getContext("webgl", { alpha: true, antialias: false, powerPreference: "low-power" });
  const frag = `precision highp float;uniform vec2 r,m;uniform float t,light;
  float sm(float a,float b,float k){float h=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,h)-k*h*(1.-h);}
  float map(vec3 p){float a=r.x/r.y;
    float d=length(p-vec3(-a*1.22+.12*sin(t*.5),.55+.16*cos(t*.6),0.))-.42;
    d=sm(d,length(p-vec3(-a*.93+.14*cos(t*.4),.98+.12*sin(t*.7),.1))-.2,.35);
    d=min(d,sm(length(p-vec3(a*1.14+.1*cos(t*.45),-.42+.12*sin(t*.5),0.))-.5,length(p-vec3(a*.88+.1*sin(t*.38),-.98+.08*cos(t*.6),.15))-.2,.4));
    return sm(d,length(p-vec3(m.x*a*1.45,m.y*1.45,.35))-.15,.45);}
  vec3 bg(vec3 d){vec3 a=vec3(.13,.83,.93),b=vec3(.65,.55,.98),c=vec3(.96,.45,.71);
    vec3 k=mix(a,b,smoothstep(-.7,.7,d.x+.4*sin(d.y*4.+t*.3)));k=mix(k,c,smoothstep(.2,.95,d.y*.8-d.x*.4));return k*(.42+.75*smoothstep(-.6,.9,d.y));}
  void main(){vec2 u=(2.*gl_FragCoord.xy-r)/r.y;vec3 o=vec3(0,0,4.2),d=normalize(vec3(u,-2.9));float s=2.6,h=1.,mh=1.,px=2.9/r.y;
    for(int i=0;i<44;i++){h=map(o+d*s);mh=min(mh,h);if(h<.004||s>6.)break;s+=h*.9;}
    if(h>.02){float g=clamp(1.-mh/px,0.,1.)*.85;gl_FragColor=vec4(min(bg(d)+.3,1.)*g,g);return;}
    vec3 p=o+d*s;vec2 e=vec2(.004,0);vec3 n=normalize(vec3(map(p+e.xyy)-map(p-e.xyy),map(p+e.yxy)-map(p-e.yxy),map(p+e.yyx)-map(p-e.yyx)));
    float f=pow(1.-max(dot(n,-d),0.),2.6);vec3 q;q.r=bg(refract(d,n,.90)).r;q.g=bg(refract(d,n,.86)).g;q.b=bg(refract(d,n,.82)).b;
    vec3 l=normalize(vec3(-.5,.9,.7));float sp=pow(max(dot(reflect(d,n),l),0.),60.)+.35*pow(max(dot(reflect(d,n),normalize(vec3(.7,-.5,.6))),0.),24.);
    vec3 k=mix(q,bg(reflect(d,n))+.35,f)+sp;float al=clamp(mix(.34,.96,f)+sp,0.,1.);
    k=mix(k,k*.95+.12,light);gl_FragColor=vec4(min(k,1.)*al,al);}`;
  const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  if (gl) {
    const pr = gl.createProgram();
    gl.attachShader(pr, make(gl.VERTEX_SHADER, "attribute vec2 p;void main(){gl_Position=vec4(p,0,1);}")); gl.attachShader(pr, make(gl.FRAGMENT_SHADER, frag)); gl.linkProgram(pr);
    if (gl.getProgramParameter(pr, gl.LINK_STATUS)) {
      gl.useProgram(pr); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.bindAttribLocation(pr, 0, "p"); gl.vertexAttribPointer(gl.getAttribLocation(pr, "p"), 2, gl.FLOAT, false, 0, 0);
      const U = n => gl.getUniformLocation(pr, n), ur = U("r"), um = U("m"), ut = U("t"), ul = U("light");
      const goal = [.35, .62], m = [.35, .62]; let visible = true, raf = 0, last = 0, res = 1;
      const size = () => { cv.width = cv.clientWidth * res; cv.height = cv.clientHeight * res; gl.viewport(0, 0, cv.width, cv.height); };
      const frame = now => {
        raf = 0; const gap = now - last; last = now;
        if (gap > 45 && gap < 400 && res > .5) { res -= .1; size(); }      // slow device: draw fewer pixels
        for (const i of [0, 1]) m[i] += (goal[i] - m[i]) * .05;
        gl.uniform2f(ur, cv.width, cv.height); gl.uniform2f(um, ...m); gl.uniform1f(ut, calm ? 2 : now / 1000); gl.uniform1f(ul, document.documentElement.dataset.theme === "light");
        gl.drawArrays(gl.TRIANGLES, 0, 3); if (visible && !calm && !document.hidden) raf = requestAnimationFrame(frame);
      };
      const wake = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
      new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) wake(); }).observe(cv);
      document.addEventListener("visibilitychange", wake); addEventListener("resize", () => { size(); wake(); });
      if (!calm) addEventListener("pointermove", e => { const r = cv.getBoundingClientRect(); goal[0] = clamp((e.clientX - r.left) / r.width * 2 - 1, -1, 1); goal[1] = clamp(1 - (e.clientY - r.top) / r.height * 2, -1, 1); }, { passive: true });
      size(); wake();
    }
  }
}

/* ---------- cursor trail ---------- */
if (!calm && matchMedia("(hover:hover) and (pointer:fine)").matches) {
  const cv = $("trail"), g = cv.getContext("2d"), pts = Array.from({ length: 16 }, () => ({ x: 0, y: 0 })); let tx = 0, ty = 0, raf = 0, on = false;
  const size = () => { cv.width = innerWidth; cv.height = innerHeight; }; size(); addEventListener("resize", size);
  const frame = () => {
    raf = 0; g.clearRect(0, 0, cv.width, cv.height); let px = tx, py = ty, spread = 0;
    pts.forEach((p, i) => { p.x += (px - p.x) * .42; p.y += (py - p.y) * .42; px = p.x; py = p.y; spread = Math.max(spread, Math.abs(p.x - tx) + Math.abs(p.y - ty)); });
    if (spread < 1.5) return;
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i], r = 9 * (1 - i / pts.length) + 1.5, c = g.createRadialGradient(p.x - r * .3, p.y - r * .35, 0, p.x, p.y, r);
      c.addColorStop(0, "rgba(255,255,255,.75)"); c.addColorStop(.5, `hsla(${190 + i * 9},90%,68%,.32)`); c.addColorStop(1, `hsla(${190 + i * 9},90%,62%,.12)`);
      g.fillStyle = c; g.beginPath(); g.arc(p.x, p.y, r, 0, 7); g.fill();
    }
    raf = requestAnimationFrame(frame);
  };
  addEventListener("pointermove", e => { tx = e.clientX; ty = e.clientY; if (!on) { on = true; pts.forEach(p => { p.x = tx; p.y = ty; }); } if (!raf) raf = requestAnimationFrame(frame); }, { passive: true });
}

/* ---------- start ---------- */
applyTheme();
load(false).then(d => { data = d; $("role").textContent = d.role; renderBubbles(); renderCards(); renderCart(false); filter(); renderStats(); })
  .catch(() => { $("count").textContent = "The projects couldn't be loaded. Try reloading the page."; });
