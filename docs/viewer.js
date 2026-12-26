// Draws the simplified F-22 from f22.bin with plain WebGL: a flat solid first, then lines on top, so hidden lines stay hidden.
(() => {
  const $ = s => document.querySelector(s);
  const canvas = $('#jet'), stage = $('#stage'), marks = $('#marks');
  const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const fail = () => {
    canvas.hidden = true; canvas.style.display = 'none';
    stage.querySelector('.fallback').hidden = false; stage.querySelector('figcaption').hidden = true;
  };
  const gl = canvas.getContext('webgl', { antialias: true, alpha: true });
  if (!gl) return fail();

  // How far each system moves when the aircraft is taken apart: forward, up, outward (metres)
  const MOVE = [[0, 0, 0], [0, 0, 2.6], [-2.2, 1.7, 1], [-3.6, 0, 0], [.7, 2.3, 0], [0, -1.7, .5], [.4, -3, 0]];
  const LABEL = [['Fuselage', 1.6, 0, 0], ['Wings', -1.8, .3, 4.6], ['Tail', -5.8, 2.6, 2.4], ['Engines', -6.2, .3, .6],
                 ['Cockpit', 5.4, 1.4, 0], ['Landing gear', 4.2, -1, 0], ['Weapon bays', .6, -.5, .6]];
  const VS = `attribute vec3 p;attribute vec2 g;uniform mat3 R;uniform vec4 C;uniform vec3 M[7];uniform float D,X;varying float fade,sweep;
    vec3 mv(float i){for(int k=0;k<7;k++)if(float(k)==i)return M[k];return vec3(0.);}
    void main(){vec3 q=p*.001,m=mv(g.x);m.z*=clamp(q.z*4.,-1.,1.);vec3 v=R*(q+m*X);float w=1.-v.z/D;
      gl_Position=vec4(v.x*C.x+C.z*w,v.y*C.y+C.w*w,(-v.z/40.)*w,w);fade=clamp((v.z+9.)/18.,0.,1.);sweep=9.6-q.x;
      if(g.y>.5)fade=-1.-fade;}`;
  const FS = `precision mediump float;uniform vec4 col;uniform float line,T;varying float fade,sweep;
    void main(){if(sweep>T)discard;if(line<.5){gl_FragColor=col;return;}
      float faint=step(fade,-.5),f=mix(fade,-1.-fade,faint);gl_FragColor=vec4(col.rgb,col.a)*mix(1.,.3,faint)*mix(.4,1.,f);}`;
  const shader = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, shader(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FS));
  gl.bindAttribLocation(prog, 0, 'p'); gl.bindAttribLocation(prog, 1, 'g'); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return fail();
  gl.useProgram(prog);
  const U = n => gl.getUniformLocation(prog, n);
  const u = { R: U('R'), C: U('C'), M: U('M'), D: U('D'), X: U('X'), col: U('col'), line: U('line'), T: U('T') };
  gl.uniform3fv(u.M, MOVE.flat());
  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.enableVertexAttribArray(0); gl.enableVertexAttribArray(1);

  let buf = null, W = 0, H = 0, raf = 0, seen = true, last = 0, start = 0, view = 'free';
  const VIEWS = { free: [-.55, .3, 46], top: [0, Math.PI / 2, 900], side: [0, 0, 900], front: [-Math.PI / 2, 0, 900] };
  const cam = { yaw: -.55, pitch: .3, D: 46, k: 0, X: 0, x: 0, y: 0 }, goal = { yaw: -.55, pitch: .3, D: 46, X: 0 };
  let spin = !still, colours;

  const readColours = () => {
    const css = getComputedStyle(document.documentElement);
    const rgb = n => { const h = css.getPropertyValue(n).trim().replace('#', ''); const f = h.length === 3 ? [...h].map(c => c + c).join('') : h;
      return [0, 2, 4].map(i => parseInt(f.slice(i, i + 2), 16) / 255); };
    colours = { fill: rgb('--jet'), ink: rgb('--ink') };
  };
  const rot = (yaw, pitch) => {
    const a = Math.cos(yaw), b = Math.sin(yaw), c = Math.cos(pitch), d = Math.sin(pitch);
    return [a, b * d, -b * c, 0, c, d, b, -a * d, a * c];     // column order
  };
  const spun = (m, p) => [0, 1, 2].map(i => m[i] * p[0] + m[3 + i] * p[1] + m[6 + i] * p[2]);
  const moved = (g, p, X) => { const m = MOVE[g], s = Math.max(-1, Math.min(1, p[2] * 4)); return [p[0] + m[0] * X, p[1] + m[1] * X, p[2] + m[2] * s * X]; };
  // Rough outline used to fit the aircraft in the frame
  const BOX = [[0, [9.46, 0, 0]], [2, [-9.4, 0, 4.4]], [2, [-9.4, 0, -4.4]], [1, [-3.9, .1, 6.78]], [1, [-3.9, .1, -6.78]], [2, [-7.7, 3.4, 3]], [2, [-7.7, 3.4, -3]],
               [5, [3.6, -1.7, .2]], [5, [-2.6, -1.7, 1.6]], [5, [-2.6, -1.7, -1.6]], [4, [5.5, 1.5, 0]], [6, [1.4, -.8, 1]], [6, [1.4, -.8, -1]], [3, [-7, .3, 1]], [3, [-7, .3, -1]]];
  const fit = (m, D, X) => {
    let a = 1e9, b = -1e9, c = 1e9, d = -1e9;
    for (const [g, p] of BOX) { const v = spun(m, moved(g, p, X)), w = 1 - v[2] / D; a = Math.min(a, v[0] / w); b = Math.max(b, v[0] / w); c = Math.min(c, v[1] / w); d = Math.max(d, v[1] / w); }
    const pad = view === 'free' ? 16 : 46;
    return { k: Math.min((W - pad * 2) / (b - a), (H - pad * 2) / (d - c)), x: (a + b) / 2, y: (c + d) / 2, box: [a, b, c, d] };
  };

  function frame(now) {
    raf = 0;
    const dt = Math.min(.05, (now - last) / 1000 || .016); last = now;
    if (!start) start = now;
    if (spin && view === 'free' && !drag) goal.yaw += dt * .16;
    const ease = still ? 1 : 1 - Math.exp(-dt * 7);
    let busy = spin && view === 'free';
    for (const key of ['yaw', 'pitch', 'X']) { const d = goal[key] - cam[key]; cam[key] += d * ease; if (Math.abs(d) > .0008) busy = true; }
    { const d = 1 / goal.D - 1 / cam.D; cam.D = 1 / (1 / cam.D + d * ease); if (Math.abs(d) > 1e-5) busy = true; }
    const m = rot(cam.yaw, cam.pitch), f = fit(m, cam.D, cam.X);
    if (!cam.k) Object.assign(cam, { k: f.k, x: f.x, y: f.y });
    for (const key of ['k', 'x', 'y']) { const d = f[key] - cam[key]; cam[key] += d * (still ? 1 : 1 - Math.exp(-dt * 5)); if (Math.abs(d) > .01) busy = true; }
    const sx = 2 * cam.k / W, sy = 2 * cam.k / H, reveal = still ? 99 : (now - start) / 1000 * 15;
    if (reveal < 22) busy = true;
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix3fv(u.R, false, m); gl.uniform4f(u.C, sx, sy, -cam.x * sx, -cam.y * sy);
    gl.uniform1f(u.D, cam.D); gl.uniform1f(u.X, cam.X); gl.uniform1f(u.T, reveal);
    const bind = (v, i) => { gl.bindBuffer(gl.ARRAY_BUFFER, v); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 8, 0); gl.vertexAttribPointer(1, 2, gl.UNSIGNED_BYTE, false, 8, 6); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, i); };
    gl.uniform1f(u.line, 0); gl.uniform4f(u.col, ...colours.fill, 1);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(2.5, 90);
    bind(buf.v, buf.i); gl.drawElements(gl.TRIANGLES, buf.ni, gl.UNSIGNED_SHORT, 0);
    gl.uniform1f(u.line, 1); gl.uniform4f(u.col, ...colours.ink, 1);
    bind(buf.lv, buf.li); gl.drawElements(gl.LINES, buf.nl, gl.UNSIGNED_SHORT, 0);
    annotate(m, f);
    if (busy && seen) wake();
  }
  const wake = () => { if (!raf && buf) raf = requestAnimationFrame(frame); };

  // Labels when taken apart, dimensions in the drawing views
  const tags = LABEL.map(([name]) => { const s = document.createElement('span'); s.textContent = name; marks.append(s); return s; });
  const NS = 'http://www.w3.org/2000/svg', dims = document.createElementNS(NS, 'svg'), path = document.createElementNS(NS, 'path');
  dims.append(path); marks.append(dims);
  const dimText = [0, 1].map(() => { const s = document.createElement('span'); s.style.borderLeft = '0'; marks.append(s); return s; });
  const SIZE = { top: ['18.92 m', '13.56 m'], side: ['18.92 m', '5.08 m'], front: ['13.56 m', '5.08 m'] };
  function annotate(m) {
    const at = (g, p) => { const v = spun(m, moved(g, p, cam.X)), w = 1 - v[2] / cam.D; return [W / 2 + (v[0] / w - cam.x) * cam.k, H / 2 - (v[1] / w - cam.y) * cam.k]; };
    const apart = cam.X > .45;
    const placed = [];
    tags.forEach((s, i) => {
      s.style.opacity = apart ? 1 : 0; if (!apart) return;
      let [x, y] = at(i, LABEL[i].slice(1)); const w = s.offsetWidth;
      x = Math.max(2, Math.min(W - w - 2, x)); y = Math.max(2, Math.min(H - 28, y));
      for (const q of placed) if (Math.abs(q[1] - y) < 26 && x < q[0] + q[2] && q[0] < x + w) y = q[1] + 27;
      placed.push([x, y, w]); s.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    });
    const settled = view !== 'free' && cam.X < .02 && Math.abs(goal.yaw - cam.yaw) < .02 && Math.abs(goal.pitch - cam.pitch) < .02 && cam.D > 500;
    dims.style.opacity = settled ? 1 : 0; dimText.forEach(s => { s.style.opacity = settled ? 1 : 0; });
    if (!settled) return;
    const [a, b, c, d] = fit(m, cam.D, 0).box, px = v => W / 2 + (v - cam.x) * cam.k, py = v => H / 2 - (v - cam.y) * cam.k;
    const l = px(a), r = px(b), t = py(d), bot = py(c), y = Math.min(H - 14, bot + 22), x = Math.min(W - 12, r + 20);
    path.setAttribute('d', `M${l} ${y - 7}v14M${r} ${y - 7}v14M${l} ${y}H${r}M${x - 7} ${t}h14M${x - 7} ${bot}h14M${x} ${t}V${bot}`);
    dimText.forEach((s, i) => { s.textContent = SIZE[view][i]; const w = s.offsetWidth;
      s.style.transform = i ? `translate(${Math.min(W - w, x - w / 2)}px,${(t + bot) / 2 - 12}px)` : `translate(${(l + r) / 2 - w / 2}px,${y - 13}px)`; });
  }

  let drag = null;
  const near = (angle, to) => to + Math.round((angle - to) / (2 * Math.PI)) * 2 * Math.PI;
  function setView(name) {
    view = name; const [yaw, pitch, D] = VIEWS[name];
    Object.assign(goal, { yaw: near(cam.yaw, yaw), pitch, D });
    document.querySelectorAll('[data-view]').forEach(b => b.setAttribute('aria-pressed', b.dataset.view === name));
    wake();
  }
  const free = () => { if (view !== 'free') { view = 'free'; goal.D = 46; document.querySelectorAll('[data-view]').forEach(b => b.setAttribute('aria-pressed', b.dataset.view === 'free')); } };
  const setSpin = on => { spin = on; $('#spin').textContent = on ? 'Pause' : 'Rotate'; $('#spin').setAttribute('aria-pressed', on); wake(); };
  document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
  $('#spin').addEventListener('click', () => { if (!spin) setView('free'); setSpin(!spin); });
  $('#explode').addEventListener('input', e => { goal.X = e.target.value / 100; wake(); });
  canvas.addEventListener('pointerdown', e => { drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    if (!drag) return; free(); if (spin) setSpin(false);
    goal.yaw += (e.clientX - drag[0]) * .008; goal.pitch = Math.max(-1.4, Math.min(1.5, goal.pitch + (e.clientY - drag[1]) * .006));
    drag = [e.clientX, e.clientY]; wake();
  });
  for (const type of ['pointerup', 'pointercancel']) canvas.addEventListener(type, () => { drag = null; wake(); });
  canvas.addEventListener('keydown', e => {
    const d = { ArrowLeft: [-.2, 0], ArrowRight: [.2, 0], ArrowUp: [0, -.15], ArrowDown: [0, .15] }[e.key];
    if (!d) return; e.preventDefault(); free(); setSpin(false);
    goal.yaw += d[0]; goal.pitch = Math.max(-1.4, Math.min(1.5, goal.pitch + d[1])); wake();
  });
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); fail(); });
  new ResizeObserver(() => {
    W = canvas.clientWidth; H = canvas.clientHeight; if (!W || !H) return;
    const r = Math.min(2, devicePixelRatio || 1); canvas.width = W * r; canvas.height = H * r; cam.k = 0; wake();
  }).observe(canvas);
  new IntersectionObserver(es => { seen = es[0].isIntersecting; if (seen) { last = performance.now(); wake(); } }).observe(canvas);
  addEventListener('themechange', () => { readColours(); wake(); });
  readColours(); setSpin(spin);

  fetch('f22.bin').then(r => { if (!r.ok) throw 0; return r.arrayBuffer(); }).then(b => {
    const [nv, ni, np, nl] = new Uint32Array(b, 0, 4); let o = 16; const pad = n => Math.ceil(n / 4) * 4;
    const make = (type, size) => { const id = gl.createBuffer(); gl.bindBuffer(type, id); gl.bufferData(type, new Uint8Array(b, o, size), gl.STATIC_DRAW); o += pad(size); return id; };
    const A = gl.ARRAY_BUFFER, E = gl.ELEMENT_ARRAY_BUFFER;
    buf = { v: make(A, nv * 8), i: make(E, ni * 2), lv: make(A, np * 8), li: make(E, nl * 2), ni, nl }; wake();
  }).catch(fail);
})();
