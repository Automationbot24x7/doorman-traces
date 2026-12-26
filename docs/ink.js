// A tiny "printed at night" drawing kit: few inks, halftone shade, paper grain, and lines that never stand still.
export const INK = { paper: '#f3e8d3', cream: '#fff6e2', night: '#182250', deep: '#0f1738', line: '#141b40', red: '#f2543d', amber: '#ffb52e', lamp: '#ffd873', sky: '#26347a', teal: '#2f8f8a', skin: '#f6c9a0', mauve: '#7d6bb5', wood: '#a85a3a', wood2: '#7f3f2c' };
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const mix = (a, b, k) => a + (b - a) * k;
export const ease = k => { k = clamp(k); return k * k * (3 - 2 * k); };
export const out = k => 1 - Math.pow(1 - clamp(k), 3);
export const back = k => { k = clamp(k); const c = 1.7; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); };
export const rnd = s => { const x = Math.sin(s * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
export const noise = (x, s = 0) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return mix(rnd(i + s * 57), rnd(i + 1 + s * 57), u) * 2 - 1; };

export class Pen {
  constructor(ctx) { this.c = ctx; this.boil = 0; this.seed = 1; this.dots = {}; this.amp = 1.1; }
  frame(t) { this.boil = Math.floor(t * 7); this.seed = 1; }            // lines are redrawn 7 times a second, like a hand would
  j(a = this.amp) { this.seed += 1; return (rnd(this.seed * 1.37 + this.boil * 17.3) - 0.5) * 2 * a; }
  path(p, closed = true, a) {
    const c = this.c, q = p.map(([x, y]) => [x + this.j(a), y + this.j(a)]), n = q.length;
    c.beginPath(); c.moveTo(...q[0]);
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const p0 = q[closed ? (i - 1 + n) % n : Math.max(0, i - 1)], p1 = q[i], p2 = q[(i + 1) % n], p3 = q[closed ? (i + 2) % n : Math.min(n - 1, i + 2)];
      c.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]);
    }
    if (closed) c.closePath();
  }
  poly(p, closed = true, a) { const c = this.c; c.beginPath(); p.forEach(([x, y], i) => c[i ? 'lineTo' : 'moveTo'](x + this.j(a), y + this.j(a))); if (closed) c.closePath(); }
  fill(col) { this.c.fillStyle = col; this.c.fill(); }
  shade(col, k = 0.5, size = 7) {                                         // halftone: ink dots clipped to the last path
    const c = this.c, key = col + k + size;
    if (!this.dots[key]) {
      const d = document.createElement('canvas'); d.width = d.height = size * 2; const g = d.getContext('2d'); g.fillStyle = col;
      for (const [x, y] of [[size / 2, size / 2], [size * 1.5, size * 1.5]]) { g.beginPath(); g.arc(x, y, size * 0.7 * Math.sqrt(k), 0, 7); g.fill(); }
      this.dots[key] = c.createPattern(d, 'repeat');
    }
    c.fillStyle = this.dots[key]; c.fill();
  }
  stroke(col = INK.line, w = 4) { const c = this.c; c.strokeStyle = col; c.lineWidth = w; c.lineJoin = c.lineCap = 'round'; c.stroke(); }
  shape(p, col, { w = 4, line = INK.line, shade, k = 0.5, closed = true, curve = true, a } = {}) {
    this[curve ? 'path' : 'poly'](p, closed, a); if (col) this.fill(col); if (shade) this.shade(shade, k); if (w) this.stroke(line, w);
  }
  box(x, y, w, h, col, o = {}) { this.shape([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], col, { curve: false, ...o }); }
  oval(x, y, rx, ry, col, o = {}) { const p = []; for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2 + (o.rot || 0); p.push([x + Math.cos(a) * rx, y + Math.sin(a) * ry]); } this.shape(p, col, o); }
  line(p, col = INK.line, w = 4, curve = true) { this[curve ? 'path' : 'poly'](p, false); this.stroke(col, w); }
  limb(ax, ay, bx, by, l1, l2, bend, w, col, edge = INK.line) {            // a two-bone arm or leg that reaches from a to b
    const dx = bx - ax, dy = by - ay, d = Math.min(Math.hypot(dx, dy), l1 + l2 - 1) || 1, ang = Math.atan2(dy, dx);
    const k = Math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)) * bend, ex = ax + Math.cos(ang + k) * l1, ey = ay + Math.sin(ang + k) * l1;
    const hx = ax + Math.cos(ang) * d, hy = ay + Math.sin(ang) * d, p = [[ax, ay], [mix(ax, ex, .55), mix(ay, ey, .55)], [ex, ey], [mix(ex, hx, .5), mix(ey, hy, .5)], [hx, hy]];
    this.path(p, false, .6); this.stroke(edge, w + 7); this.path(p, false, .3); this.stroke(col, w); return [hx, hy, ex, ey];
  }
  text(s, x, y, size, col = INK.line, { font = 'Bricolage Grotesque', weight = 700, align = 'left', max } = {}) {
    const c = this.c; c.font = `${weight} ${size}px "${font}", system-ui, sans-serif`; c.textAlign = align; c.textBaseline = 'alphabetic'; c.fillStyle = col; c.fillText(s, x, y, max);
  }
}
export function grain(w, h) {                                              // paper texture, drawn once and laid over everything
  const d = document.createElement('canvas'); d.width = w; d.height = h; const g = d.getContext('2d'), im = g.createImageData(w, h);
  for (let i = 0; i < w * h; i++) { const v = 226 + rnd(i * 0.731) * 29 + noise((i % w) / 23, Math.floor(i / w / 19)) * 7; im.data[i * 4] = v; im.data[i * 4 + 1] = v; im.data[i * 4 + 2] = v; im.data[i * 4 + 3] = 255; }
  g.putImageData(im, 0, 0); return d;
}
