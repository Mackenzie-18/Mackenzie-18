// The rules and search from Checkers-by-Dev18, ported from Python.
// Board: 64 squares. Engine (White) 1, engine king 2; you (Red) -1, your king -2.
const start = () => Int8Array.from({ length: 64 }, (_, i) => {
  const r = i >> 3, c = i & 7;
  return c % 2 !== (r + 1) % 2 ? 0 : r < 3 ? 1 : r > 4 ? -1 : 0;
});
const score = b => { let s = 0; for (const p of b) s += p === 1 ? 1 : p === 2 ? 1.5 : p === -1 ? -1 : p === -2 ? -1.5 : 0; return s; };
const winner = b => { let w = 0, r = 0; for (const p of b) p > 0 ? w++ : p < 0 && r++; return r === 0 ? 1 : w === 0 ? -1 : 0; };

// Follows one diagonal; out maps a landing square to the pieces taken on the way.
function walk(b, from, stop, step, side, col, dc, skipped, out) {
  let last = [];
  for (let r = from; r !== stop; r += step) {
    if (col < 0 || col > 7) break;
    const at = r * 8 + col, p = b[at];
    if (p === 0) {
      if (skipped.length && !last.length) break;
      out.set(at, last.concat(skipped));
      if (last.length) {
        const end = step === -1 ? Math.max(r - 3, 0) : Math.min(r + 3, 8);
        if ((end - (r + step)) * step > 0) {
          walk(b, r + step, end, step, side, col - 1, -1, last, out);
          walk(b, r + step, end, step, side, col + 1, 1, last, out);
        }
      }
      break;
    }
    if (p > 0 === side > 0) break;
    last = [at]; col += dc;
  }
}
function movesOf(b, i) {
  const out = new Map(), p = b[i], r = i >> 3, c = i & 7;
  if (p < 0 || p === 2) for (const d of [-1, 1]) if (r > 0) walk(b, r - 1, Math.max(r - 3, -1), -1, p, c + d, d, [], out);
  if (p > 0 || p === -2) for (const d of [-1, 1]) if (r < 7) walk(b, r + 1, Math.min(r + 3, 8), 1, p, c + d, d, [], out);
  return out;
}
function play(b, from, to, taken) {
  const n = b.slice(), row = to >> 3; let p = n[from];
  if ((row === 0 || row === 7) && Math.abs(p) === 1) p *= 2;
  n[from] = 0; n[to] = p; for (const t of taken) n[t] = 0;
  return n;
}
function* all(b, side) {
  for (let i = 0; i < 64; i++) if (b[i] * side > 0) for (const [to, taken] of movesOf(b, i)) yield { from: i, to, taken };
}
// Minimax. With prune on, branches that cannot change the result are skipped.
function search(b, depth, side, prune, count = { n: 0 }, alpha = -Infinity, beta = Infinity) {
  count.n++;
  if (depth === 0 || winner(b)) return { value: score(b), move: null };
  let best = null, value = -side * Infinity;
  for (const m of all(b, side)) {
    const v = search(play(b, m.from, m.to, m.taken), depth - 1, -side, prune, count, alpha, beta).value;
    if (best === null || (side > 0 ? v > value : v < value)) { value = v; best = m; }
    if (prune) { if (side > 0) alpha = Math.max(alpha, value); else beta = Math.min(beta, value); if (alpha >= beta) break; }
  }
  return best ? { value, move: best } : { value: score(b), move: null };
}

if (typeof window === 'undefined' && typeof self !== 'undefined' && typeof importScripts === 'function')
  self.onmessage = e => {
    const { board, depth, prune, id } = e.data, count = { n: 0 }, t = performance.now();
    const r = search(board, depth, 1, prune, count);
    self.postMessage({ id, ...r, nodes: count.n, ms: performance.now() - t });
  };
if (typeof module !== 'undefined') module.exports = { start, score, winner, movesOf, play, search };
