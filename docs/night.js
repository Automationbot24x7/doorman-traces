// The night hotel: a big agent asleep upstairs, a doorman downstairs. Everything is drawn from numbers in "s".
import { INK, clamp, mix, ease, out, back, rnd, noise } from './ink.js';
const { sin, cos, PI, floor, max, min, abs } = Math;

export const rest = () => ({
  minutes: 12, up: 0, eye: 0, read: 0, mouth: 0, flood: 0, sheets: 0, stack: 1, angry: 0,
  man: { x: 905, look: [0, 0], brow: 0, talk: 0, left: null, right: null, hold: null, tip: 0, step: 0 },
  guest: { x: 318, talk: 0, look: 0, wave: 0 }, bubbles: [], letters: [], over: [], tag: null, light: 1,
});

export function draw(P, s, t) {
  const c = P.c; P.frame(t);
  sky(P, t); street(P, t); house(P, s, t); upstairs(P, s, t); lobby(P, s, t); guest(P, s, t); snow(P, t, 1);
  for (const l of s.over) envelope(P, l.x, l.y, l.a || 0, l.k || 1, INK.cream, l.seal);
  for (const b of s.bubbles) bubble(P, b, t);
}

function sky(P, t) {
  const c = P.c; c.fillStyle = INK.night; c.fillRect(-900, -700, 3400, 2300);
  c.beginPath(); c.rect(-900, -700, 3400, 1000); P.shade(INK.deep, .55, 9);
  for (let i = 0; i < 70; i++) { const x = -300 + rnd(i) * 2200, y = -300 + rnd(i + 90) * 800, r = 1.4 + rnd(i + 40) * 2.2, k = .55 + .45 * sin(t * (1 + rnd(i) * 2) + i); c.globalAlpha = k; c.beginPath(); c.arc(x, y, r, 0, 7); P.fill(INK.cream); }
  c.globalAlpha = 1; P.oval(176, 168, 66, 66, INK.cream, { w: 0, a: .8 }); P.oval(196, 158, 54, 58, INK.lamp, { w: 0, a: .8, shade: INK.amber, k: .3 });
  for (const [x, y, r] of [[172, 140, 9], [200, 190, 13], [216, 146, 6]]) P.oval(x, y, r, r * .9, INK.amber, { w: 0, a: .5 });
}
function snow(P, t, layer) {
  const c = P.c; c.fillStyle = INK.cream;
  for (let i = 0; i < 90; i++) {
    const v = 26 + rnd(i + 7) * 34, y = ((rnd(i) * 1100 + t * v) % 1100) - 150, x = -140 + rnd(i + 300) * 560 + sin(t * .7 + i) * 14;
    if (x > 398 && y > 0) continue; c.globalAlpha = .85; c.beginPath(); c.arc(x, y, 1.8 + rnd(i + 55) * 2.6, 0, 7); c.fill();
  } c.globalAlpha = 1;
}
function street(P, t) {
  P.shape([[-900, 852], [-300, 840], [80, 846], [300, 838], [420, 842], [420, 1300], [-900, 1300]], INK.cream, { w: 0, shade: '#c9d2ea', k: .25 });
  P.shape([[1480, 842], [1640, 836], [1900, 846], [2500, 840], [2500, 1300], [1480, 1300]], INK.cream, { w: 0, shade: '#c9d2ea', k: .25 });
  P.box(420, 838, 1062, 500, INK.wood2, { w: 0, shade: INK.line, k: .3 });
  // street lamp
  P.line([[92, 846], [92, 520]], '#3d4d99', 11, false); P.line([[92, 524], [92, 500], [126, 486]], '#3d4d99', 9); P.box(78, 826, 28, 22, '#3d4d99', { w: 0 });
  P.shape([[108, 488], [146, 488], [156, 524], [98, 524]], INK.lamp, { curve: false });
  const g = P.c.createRadialGradient(127, 520, 8, 127, 520, 210); g.addColorStop(0, 'rgba(255,216,115,.42)'); g.addColorStop(1, 'rgba(255,216,115,0)'); P.c.fillStyle = g; P.c.fillRect(-90, 300, 440, 560);
}
function house(P, s, t) {
  const c = P.c;
  P.shape([[372, 78], [470, 2], [1430, 2], [1530, 78]], INK.wood2, { curve: false, shade: INK.line, k: .35 });
  P.box(1290, -70, 74, 92, INK.wood, { shade: INK.wood2, k: .5 });
  for (let i = 0; i < 4; i++) { const k = (t * .16 + i / 4) % 1; c.globalAlpha = (1 - k) * .5; P.oval(1326 + sin(t + i * 2) * 14 + k * 46, -84 - k * 150, 16 + k * 34, 13 + k * 26, INK.cream, { w: 0, a: 2 }); } c.globalAlpha = 1;
  P.shape([[360, 84], [380, 58], [470, -8], [720, -14], [1100, -12], [1432, -8], [1520, 56], [1542, 84], [1400, 76], [1180, 86], [900, 76], [640, 86], [480, 76]], INK.cream, { w: 4, shade: '#c9d2ea', k: .22 });
  P.box(398, 84, 1106, 760, INK.wood, { shade: INK.wood2, k: .42 });
  for (let y = 110; y < 830; y += 34) for (let i = 0; i < 2; i++) P.line([[i ? 1478 : 404, y], [i ? 1498 : 424, y]], INK.wood2, 3, false);
}
function glow(P, x, y, r, a, col = '255,206,96') { const c = P.c, g = c.createRadialGradient(x, y, 4, x, y, r); g.addColorStop(0, `rgba(${col},${a})`); g.addColorStop(1, `rgba(${col},0)`); c.fillStyle = g; c.fillRect(x - r, y - r, r * 2, r * 2); }

// ---------- upstairs ----------
function upstairs(P, s, t) {
  const c = P.c, lit = s.minutes < 60, left = clamp(1 - s.minutes / 60);
  c.save(); c.beginPath(); c.rect(428, 108, 1046, 364); c.clip();
  c.fillStyle = lit ? '#3a4a9c' : INK.sky; c.fillRect(428, 108, 1046, 364);
  for (let x = 440; x < 1480; x += 46) { c.beginPath(); c.rect(x, 108, 20, 364); P.shade(lit ? '#5263b8' : '#1d2a68', .5, 6); }
  // window with moonlight
  P.box(470, 150, 104, 132, INK.night, { w: 7, line: INK.wood2 }); c.save(); c.beginPath(); c.rect(474, 154, 96, 124); c.clip(); for (let i = 0; i < 16; i++) { c.globalAlpha = .8; c.beginPath(); c.arc(476 + rnd(i) * 94, 150 + ((rnd(i + 9) * 130 + t * (18 + rnd(i) * 14)) % 134), 2.1, 0, 7); P.fill(INK.cream); } c.restore(); c.globalAlpha = 1;
  P.line([[522, 150], [522, 282]], INK.wood2, 5, false); P.line([[470, 216], [574, 216]], INK.wood2, 5, false);
  // a sampler on the wall
  P.box(1010, 134, 176, 62, INK.cream, { w: 5, line: INK.wood2 }); P.text('do not wake', 1098, 163, 22, INK.red, { align: 'center' }); P.text('for small talk', 1098, 185, 18, INK.line, { align: 'center', weight: 500 });
  if (lit) glow(P, 1262, 330 + (1 - left) * 84, 330 + 12 * noise(t * 5), .5);
  stack(P, s, t); giant(P, s, t); candle(P, s, t, left, lit); sheets(P, s, t);
  if (!lit) { c.fillStyle = `rgba(15,23,56,${.34 * (1 - s.up * .75)})`; c.fillRect(428, 108, 1046, 364); }
  c.restore();
  P.box(416, 470, 1070, 32, INK.wood2, { shade: INK.line, k: .3 });
}
function stack(P, s, t) {                                                 // his memory: one sheet per thousand tokens
  const n = floor(50 * clamp(s.stack)), y0 = 466;
  for (let i = 0; i < n; i++) { const w = 128 + rnd(i) * 10, x = 1318 + (rnd(i + 60) - .5) * 12 + sin(i * .3) * 3; P.c.beginPath(); P.c.rect(x, y0 - i * 5.2 - 5, w, 5.4); P.fill(i % 7 == 3 ? '#e6d8bd' : INK.cream); P.c.strokeStyle = 'rgba(20,27,64,.55)'; P.c.lineWidth = 1.3; P.c.stroke(); }
  if (n > 8) { const y = y0 - n * 5.2; P.line([[1318, y], [1450, y - 1]], INK.line, 3); }
  if (s.tag) { const y = y0 - n * 5.2 - 20; P.box(1302, y - 40, 162, 50, INK.amber, { w: 4 }); P.text(s.tag, 1383, y - 14, 25, INK.line, { align: 'center', weight: 800 }); P.text('tokens of memory', 1383, y + 3, 15, INK.line, { align: 'center', weight: 500 }); }
}
function candle(P, s, t, left, lit) {
  P.box(1210, 412, 100, 60, INK.wood, { shade: INK.wood2, k: .5 }); P.box(1202, 402, 116, 14, INK.wood2);
  P.shape([[1226, 402], [1232, 392], [1290, 392], [1296, 402]], INK.amber, { curve: false, w: 4 });
  const h = 10 + left * 128, y = 392 - h; P.box(1244, y, 34, h, INK.cream, { w: 4, shade: '#e9cfa4', k: .3 });
  for (let i = 1; i < 6; i++) { const yy = 392 - 10 - i / 6 * 128; if (yy > y + 4) P.line([[1246, yy], [1258, yy]], INK.red, 3, false); }
  P.line([[1261, y], [1261 + noise(t * 2) * 1.5, y - 11]], INK.line, 3.5);
  if (lit) { const f = noise(t * 6) * 5, k = 1 + noise(t * 9, 3) * .12; P.shape([[1261, y - 48 * k + 4], [1272 + f * .5, y - 22], [1261, y - 6], [1250 + f * .5, y - 20]], INK.amber, { w: 3, line: INK.red }); P.shape([[1261 + f * .3, y - 28 * k], [1266, y - 16], [1261, y - 9], [1256, y - 16]], INK.cream, { w: 0 }); }
  else for (let i = 0; i < 4; i++) { const k = (t * .35 + i / 4) % 1; P.c.globalAlpha = (1 - k) * .75; P.line([[1261 + sin(t * 2 + i) * 4, y - 12 - k * 92], [1261 + sin(t * 2 + i + 1.4) * (8 + 16 * k), y - 30 - k * 92]], INK.cream, 4); P.c.globalAlpha = 1; }
}
function giant(P, s, t) {
  const c = P.c, u = ease(s.up), br = sin(t * 1.55) * (1 - u) + sin(t * 3.2) * u * .35, fur = '#8f7bd0', fur2 = '#6a57ab', hx = mix(676, 800, u), hy = mix(300, 214, u) - br * 2.5, tilt = mix(-.34, .06, u) + noise(t * .8, 5) * .03;
  // bed
  P.box(556, 250, 26, 222, INK.wood2); P.box(560, 398, 640, 60, INK.wood, { shade: INK.wood2, k: .5 });
  P.shape([[590, 322], [700, 308], [756, 340], [748, 396], [600, 398], [578, 360]], INK.cream, { shade: '#c9d2ea', k: .3 });
  // body
  const by = mix(226, 250, u) - br * 9;
  P.shape([[640, 400], [650, mix(330, 260, u)], [mix(760, 730, u), mix(262, 238, u) - br * 5], [mix(900, 830, u), by], [mix(1040, 930, u), mix(262, 300, u) - br * 6], [1130, 340], [1180, 398], [900, 410]], fur, { shade: fur2, k: .4 });
  // blanket
  const bl = mix(0, 62, u);
  P.shape([[mix(770, 700, u), 402], [mix(776, 720, u), mix(286, 356, u) - br * 5], [mix(900, 850, u), mix(236, 322, u) - br * 8], [1040, mix(268, 318, u) - br * 5], [1140, 344], [1196, 392], [1196, 440], [960, 452], [mix(770, 700, u), 446]], INK.red, { shade: '#b93426', k: .38 });
  for (let i = 0; i < 4; i++) { const x = mix(850, 800, u) + i * 88, y = mix(330, 372, u) + (i % 2) * 26 - br * 4; P.shape([[x, y - 14], [x + 15, y], [x, y + 14], [x - 15, y]], INK.amber, { curve: false, w: 0, a: 1.4 }); }
  P.oval(1172, 372 - br * 2, 30, 24, fur, { shade: fur2, k: .4 }); for (let i = 0; i < 3; i++) P.oval(1190 + i * 2, 356 + i * 13 - br * 2, 7, 6, INK.skin, { w: 3 });
  // arms
  const flutter = s.read * sin(t * 21) * 7;
  const hand = (x, y) => { P.oval(x, y, 23, 20, fur, { shade: fur2, k: .4 }); };
  if (u > .05) {
    const la = [mix(720, 892, u), mix(360, 292, u) + flutter], ra = [mix(860, 1000, u), mix(300, 286, u) - flutter];
    if (s.read > .02 || u > .6) { const w = 118, y = 296, r = (t * 900 * s.read) % 24; P.shape([[880, y - 62], [1012, y - 66], [1016, y + 34], [884, y + 40]], INK.cream, { curve: false, a: 1.5 + s.read * 2 }); c.save(); c.beginPath(); c.rect(886, y - 58, 124, 88); c.clip(); for (let i = -1; i < 6; i++) P.line([[894, y - 56 + i * 18 + r * .75], [894 + 70 + rnd(i + floor(t * 12 * s.read)) * 40, y - 56 + i * 18 + r * .75]], '#8d93b5', 4, false); c.restore(); }
    P.limb(728, 318, la[0], la[1], 104, 104, 1, 34, fur); hand(...la); P.limb(mix(880, 852, u), mix(312, 282, u), ra[0] + 6, ra[1], 92, 92, -1, 34, fur); hand(ra[0] + 8, ra[1]);
  } else { P.limb(742, 356, 846, 352 - br * 8, 74, 74, -1, 34, fur); hand(850, 350 - br * 8); }
  // head
  c.save(); c.translate(hx, hy); c.rotate(tilt);
  P.oval(-62, -34, 22, 25, fur, { shade: fur2, k: .4 }); P.oval(58, -46, 22, 25, fur, { shade: fur2, k: .4 });
  P.shape([[-86, 6], [-74, -48], [-22, -76], [38, -72], [82, -34], [88, 16], [58, 60], [0, 74], [-58, 58]], fur, { shade: fur2, k: .3 });
  for (let i = 0; i < 7; i++) { const a = 2.2 + i * .28; P.line([[cos(a) * 84, sin(a) * 68], [cos(a) * 97, sin(a) * 80 + 4]], INK.line, 4); }
  P.oval(6, 24, 46, 34, '#d9cdf3', { w: 3.5 });
  // nightcap
  const sw = sin(t * 1.55) * 7 * (1 - u) + noise(t * 1.4, 2) * 10 * u;
  P.shape([[68, -56], [46, -90], [6, -114], [-42, -124 + sw * .3], [-88, -116 + sw * .7], [-116, -80 + sw], [-104, -72 + sw], [-84, -88 + sw * .6], [-68, -80], [-72, -42], [0, -66]], INK.teal, { shade: '#1f6663', k: .45 }); P.line([[-40, -112 + sw * .3], [-34, -92], [-40, -74]], '#1f6663', 5); P.shape([[-80, -36], [-10, -74], [66, -60], [70, -42], [-4, -54], [-70, -20]], INK.cream); P.oval(-112, -66 + sw, 18, 17, INK.cream);
  // eyes
  const e = ease(s.eye), px = s.read > .05 ? sin(t * 17) * 7 : noise(t * .9, 8) * 5;
  for (const x of [-26, 38]) {
    if (e < .12) P.line([[x - 15, -8], [x, 0 + br], [x + 15, -8]], INK.line, 5);
    else { P.oval(x, -8, 16, 16 * e, INK.cream, { w: 4 }); P.c.beginPath(); P.c.arc(x + px * .8, -7, 6.5 * min(1, e + .2), 0, 7); P.fill(INK.line); if (e < .75) P.line([[x - 17, -14], [x + 17, -14 + 3]], INK.line, 6); }
    P.line([[x - 17, -32 - e * 7 + s.angry * (x < 0 ? -4 : 10)], [x + 15, -33 - e * 7 + s.angry * (x < 0 ? 10 : -4)]], INK.line, 6);
  }
  P.oval(8, 10, 13, 9, INK.line, { w: 0 });
  const m = max(s.mouth, (1 - u) * clamp(.32 + br * .42)); P.oval(8, 38, 13 + m * 5, 3 + m * 13, INK.line, { w: 0, a: .7 }); if (m > .35) P.oval(8, 42 + m * 4, 8, 4 * m, INK.red, { w: 0, a: .4 });
  c.restore();
  if (u < .3) for (let i = 0; i < 3; i++) { const k = (t * .22 + i / 3) % 1; c.globalAlpha = sin(k * PI) * .95 * (1 - u * 3); P.text('z', hx + 62 + k * 74 + sin(t + i) * 8, hy - 66 - k * 88, 26 + k * 30, INK.cream, { weight: 800 }); c.globalAlpha = 1; }
}
function sheets(P, s, t) {                                                 // pages flying from the stack through his hands into a heap
  const c = P.c, heap = floor(46 * clamp(s.flood));
  for (let i = 0; i < heap; i++) { const x = 440 + rnd(i + 5) * 740, y = 470 - rnd(i + 17) * 34 - (i / 46) * 44 * sin(clamp((x - 440) / 740) * PI), a = (rnd(i + 80) - .5) * 1.4; page(P, x, y, a, 1); }
  if (s.sheets > .01) for (let i = 0; i < 15; i++) {
    const k = (t * 1.5 + i / 15) % 1, a = k < .5; if (rnd(i + 3) > s.sheets) continue;
    const q = a ? k * 2 : (k - .5) * 2, x = a ? mix(1370, 960, q) : mix(920, 500 + rnd(i) * 420, q), y = a ? mix(210, 270, q) - sin(q * PI) * 78 : mix(270, 452, q * q) - sin(q * PI) * 62; page(P, x, y, t * 7 + i * 2, 1);
  }
}
function page(P, x, y, a, k) { const c = P.c; c.save(); c.translate(x, y); c.rotate(a); P.box(-19, -13, 38, 26, INK.cream, { w: 2.6, a: 1.6 }); for (let i = 0; i < 3; i++) P.line([[-13, -6 + i * 6], [9 + (i % 2) * 4, -6 + i * 6]], '#8d93b5', 2, false); c.restore(); }

// ---------- downstairs ----------
export const HOLES = [[1196, 566], [1262, 566], [1328, 566], [1394, 566], [1196, 636], [1262, 636], [1328, 636], [1394, 636], [1196, 706], [1262, 706], [1328, 706], [1394, 706]];
function lobby(P, s, t) {
  const c = P.c; c.save(); c.beginPath(); c.rect(428, 502, 1046, 336); c.clip();
  c.fillStyle = '#f0b24a'; c.fillRect(428, 502, 1046, 336); for (let y = 520; y < 790; y += 44) for (let x = 440 + (floor(y / 44) % 2) * 26; x < 1480; x += 52) P.shape([[x, y - 9], [x + 9, y], [x, y + 9], [x - 9, y]], '#e39a35', { curve: false, w: 0, a: .7 });
  c.beginPath(); c.rect(428, 716, 1046, 76); P.fill(INK.wood); P.shade(INK.wood2, .4); P.line([[428, 716], [1474, 716]], INK.line, 5, false);
  for (let i = -2; i < 24; i++) { P.poly([[428 + i * 48, 792], [476 + i * 48, 792], [440 + i * 52, 840], [388 + i * 52, 840]], true, .4); P.fill(i % 2 ? INK.cream : INK.night); }
  P.line([[428, 792], [1474, 792]], INK.line, 5, false);
  // open door to the street
  P.box(436, 560, 124, 278, INK.night, { w: 8, line: INK.wood2 }); for (let i = 0; i < 12; i++) { c.globalAlpha = .8; c.beginPath(); c.arc(444 + rnd(i + 33) * 108, 566 + ((rnd(i) * 260 + t * 30) % 262), 2.2, 0, 7); P.fill(INK.cream); } c.globalAlpha = 1;
  P.shape([[560, 556], [622, 574], [622, 834], [560, 838]], INK.teal, { curve: false, shade: '#1f6663', k: .4 }); P.oval(610, 706, 6, 6, INK.amber);
  P.shape([[444, 832], [560, 832], [640, 842], [430, 842]], INK.red, { curve: false, shade: '#b93426' });
  // clock
  P.oval(690, 588, 36, 36, INK.cream, { w: 6 }); const a = s.minutes / 60 * PI * 2 - PI / 2, a2 = a / 12 - .9; P.line([[690, 588], [690 + cos(a) * 26, 588 + sin(a) * 26]], INK.line, 4.5); P.line([[690, 588], [690 + cos(a2) * 16, 588 + sin(a2) * 16]], INK.red, 5.5);
  // pigeonholes
  P.box(1160, 528, 276, 224, INK.wood, { w: 6, shade: INK.wood2, k: .35 });
  HOLES.forEach(([x, y], i) => { P.box(x - 28, y - 26, 56, 52, INK.wood2, { w: 3.5 }); const n = floor(rnd(i + 21) * 3); for (let k = 0; k < n; k++) envelope(P, x - 4 + k * 5, y + 9 - k * 6, -.12 + k * .13, .62, k ? INK.cream : '#e9dcc0'); });
  ['mail', 'pages', 'posts', 'chats'].forEach((n, i) => { P.box(1172 + i * 66, 510, 50, 23, INK.cream, { w: 3 }); P.text(n, 1197 + i * 66, 527, 15.5, INK.line, { align: 'center' }); });
  glow(P, 1078, 640, 250, .5 * s.light);
  doorman(P, s, t); desk(P, s, t);
  for (const l of s.letters) envelope(P, l.x, l.y, l.a || 0, l.k || 1, l.junk ? '#d8ccb4' : INK.cream, l.junk ? null : l.seal);
  c.restore();
}
export function envelope(P, x, y, a = 0, k = 1, col = INK.cream, seal) { const c = P.c; c.save(); c.translate(x, y); c.rotate(a); c.scale(k, k); P.box(-34, -22, 68, 44, col, { w: 4 / k * min(1, k + .1) }); P.line([[-33, -20], [0, 6], [33, -20]], INK.line, 3.4, false); if (seal) P.oval(0, 5, 9, 9, INK.red, { w: 3 }); c.restore(); }
function desk(P, s, t) {
  P.box(752, 706, 366, 132, INK.red, { w: 5, shade: '#b93426', k: .4 }); for (let i = 0; i < 4; i++) P.box(770 + i * 86, 728, 70, 88, null, { w: 3.5, line: '#8f2417' });
  P.box(736, 690, 398, 20, INK.wood2, { w: 5 });
  P.shape([[776, 690], [782, 672], [798, 664], [814, 672], [820, 690]], INK.amber, { w: 4 }); P.oval(798, 661, 4, 4, INK.line, { w: 0 });                              // bell
  P.shape([[866, 690], [874, 672], [920, 678], [966, 672], [974, 690]], INK.cream, { curve: false, w: 4 }); P.line([[920, 678], [920, 690]], INK.line, 3.5); for (let i = 0; i < 2; i++) { P.line([[882, 678 + i * 5], [910, 681 + i * 4]], '#8d93b5', 2); P.line([[930, 681 + i * 4], [960, 678 + i * 5]], '#8d93b5', 2); }  // visitor book
  P.line([[1078, 690], [1078, 640]], INK.line, 6, false); P.shape([[1050, 690], [1056, 682], [1100, 682], [1106, 690]], INK.line, { curve: false }); P.shape([[1058, 606], [1098, 606], [1118, 646], [1038, 646]], INK.lamp, { curve: false, shade: INK.amber, k: .4 });
}
function doorman(P, s, t) {
  const m = s.man, c = P.c, b = sin(t * 2.1) * 2, st = m.step ? sin(t * 13) * 7 * m.step : 0, x = m.x, y = 640 + b + abs(st) * -.5, lk = m.look, coat = '#22307a', coat2 = INK.deep;
  // legs only show when he leaves the desk
  if (x > 1120 || x < 740) { P.limb(x - 15, 712, x - 17 + st * 2, 830, 60, 62, 1, 22, coat2); P.limb(x + 15, 712, x + 17 - st * 2, 830, 60, 62, -1, 22, coat2); P.oval(x - 12 + st * 2, 832, 19, 8, INK.line, { w: 0 }); P.oval(x + 22 - st * 2, 832, 19, 8, INK.line, { w: 0 }); }
  P.shape([[x - 40, 730], [x - 44, y + 26], [x - 34, y + 2], [x, y - 8], [x + 34, y + 2], [x + 44, y + 26], [x + 40, 730]], coat, { shade: coat2, k: .4 });
  P.shape([[x - 14, y - 4], [x, y + 26], [x + 14, y - 4]], INK.cream, { curve: false, w: 3.5 }); P.shape([[x - 9, y + 2], [x + 9, y + 10], [x + 9, y + 1], [x - 9, y + 11]], INK.red, { curve: false, w: 3 });
  for (let i = 0; i < 3; i++) P.oval(x - 1, y + 38 + i * 17, 4.2, 4.2, INK.amber, { w: 2.5 });
  const L = m.left || [x - 40, 688], R = m.right || [x + 40, 688];
  P.limb(x - 38, y + 14, L[0], L[1] + b * .4, 50, 50, L[0] < x - 60 ? -1 : 1, 21, coat); P.oval(L[0], L[1] + b * .4, 12, 11, INK.cream, { w: 4 });
  P.limb(x + 38, y + 14, R[0], R[1] + b * .4, 50, 50, R[0] > x + 60 ? 1 : -1, 21, coat); P.oval(R[0], R[1] + b * .4, 12, 11, INK.cream, { w: 4 });
  // head
  c.save(); c.translate(x + lk[0] * 5, y - 44 + lk[1] * 4); c.rotate(lk[0] * .08 + noise(t * .7, 3) * .03);
  P.box(-11, 22, 22, 20, INK.skin, { w: 0 }); P.oval(-37, 2, 8, 11, INK.skin); P.oval(37, 2, 8, 11, INK.skin);
  P.shape([[-36, -10], [-30, -34], [0, -42], [30, -34], [36, -10], [32, 20], [14, 38], [-14, 38], [-32, 20]], INK.skin, { shade: '#e58d62', k: .16 });
  const bl = (t * .37 + .1) % 1 < .035 || (t * .21 + .6) % 1 < .02, ex = lk[0] * 9, ey = lk[1] * 5;
  for (const q of [-14, 14]) { if (bl) P.line([[q + ex * .5 - 6, -4], [q + ex * .5 + 6, -4]], INK.line, 4.5); else { P.oval(q + ex * .5, -4 + ey * .4, 7.6, 8.6, INK.cream, { w: 3 }); c.beginPath(); c.arc(q + ex, -3 + ey, 4.1, 0, 7); P.fill(INK.line); } P.line([[q + ex * .4 - 9, -18 - m.brow * 7], [q + ex * .4 + 9, -18 - m.brow * 7 + (q < 0 ? -1 : 1) * 2]], '#5b3524', 5.5); }
  P.shape([[ex * .8 - 5, 2], [ex * .8 + 6, 3], [ex * .8 + 9, 13], [ex * .8 - 4, 13]], '#eeb287', { w: 3 });
  if (m.talk > .02) P.oval(ex * .5, 28, 8, 2 + abs(sin(t * 15)) * 7 * m.talk, INK.line, { w: 0, a: .4 });
  const mu = m.talk * sin(t * 15) * 2; P.shape([[ex * .6, 15], [ex * .6 + 15, 13 + mu], [ex * .6 + 28, 20 - mu], [ex * .6 + 13, 25], [ex * .6, 20], [ex * .6 - 13, 25], [ex * .6 - 28, 20 - mu], [ex * .6 - 15, 13 + mu]], '#5b3524', { w: 3 });
  // cap
  const lift = m.tip * 26; c.save(); c.translate(0, -lift); c.rotate(-m.tip * .22);
  P.shape([[-36, -27], [-37, -52], [-16, -63], [18, -63], [38, -51], [36, -27]], INK.red, { shade: '#b93426', k: .35 }); P.shape([[-38, -36], [0, -41], [38, -36], [37, -25], [0, -30], [-37, -25]], INK.amber, { w: 4 }); P.shape([[-32, -26], [0, -31], [34, -26], [42, -17], [0, -21], [-38, -17]], INK.line, { w: 3 }); P.oval(0, -46, 7, 7, INK.amber, { w: 3 }); c.restore(); c.restore();
}
function guest(P, s, t) {
  const g = s.guest, c = P.c, x = g.x, b = sin(t * 2.6) * 2, y = 716 + b, coat = INK.teal;
  P.limb(x - 11, 780, x - 15, 846, 34, 36, 1, 20, INK.line); P.limb(x + 11, 780, x + 14, 846, 34, 36, -1, 20, INK.line); P.oval(x - 9, 848, 18, 8, INK.wood2, { w: 3 }); P.oval(x + 20, 848, 18, 8, INK.wood2, { w: 3 });
  P.shape([[x - 36, 796], [x - 34, y + 4], [x - 22, y - 16], [x + 20, y - 16], [x + 34, y + 4], [x + 38, 796]], coat, { shade: '#1f6663', k: .4 });
  const w = g.wave, hx = x + 58 + w * 12, hy = mix(y + 34, y - 44 + sin(t * 9) * 9, w); P.limb(x + 28, y + 6, hx, hy, 34, 34, w > .4 ? -1 : 1, 17, coat); P.oval(hx, hy, 9.5, 9.5, INK.skin, { w: 3.5 }); P.limb(x - 28, y + 6, x - 40, y + 60, 32, 32, 1, 17, coat); P.oval(x - 40, y + 60, 9.5, 9.5, INK.skin, { w: 3.5 });
  c.save(); c.translate(x + 4 + g.look * 3, y - 44); c.rotate(noise(t * .8, 9) * .04);
  P.shape([[-29, -8], [-24, -28], [2, -35], [26, -27], [30, -4], [24, 18], [6, 28], [-14, 24], [-27, 10]], INK.skin, { shade: '#e58d62', k: .14 });
  const bl = (t * .33 + .4) % 1 < .04; for (const q of [-2, 17]) { if (bl) P.line([[q - 4, -3], [q + 4, -3]], INK.line, 4); else { c.beginPath(); c.ellipse(q + g.look * 2, -3, 3.8, 4.8, 0, 0, 7); P.fill(INK.line); } P.line([[q - 6, -13 - g.talk * 3], [q + 6, -14 - g.talk * 3]], INK.wood2, 4); }
  P.line([[24, 3], [31, 8], [24, 11]], INK.wood2, 3.6); if (g.talk > .02) P.oval(9, 15, 6, 2 + abs(sin(t * 14)) * 6 * g.talk, INK.line, { w: 0, a: .4 }); else P.line([[3, 14], [10, 17], [17, 13]], INK.line, 3.6);
  P.shape([[-32, -14], [-34, -34], [-12, -56], [16, -54], [32, -32], [31, -14]], INK.red, { shade: '#b93426', k: .4 }); P.shape([[-36, -20], [0, -26], [34, -20], [35, -8], [0, -13], [-35, -8]], INK.cream); P.oval(3, -58, 11, 10, INK.cream); c.restore();
  P.shape([[x - 26, y - 22], [x + 4, y - 12], [x + 32, y - 22], [x + 34, y - 6], [x + 4, y + 4], [x - 28, y - 6]], INK.amber, { shade: '#d98a14', k: .4 }); const f = sin(t * 2.2) * 6; P.shape([[x - 24, y - 8], [x - 44, y + 12 + f * .4], [x - 60, y + 6 + f], [x - 54, y + 26 + f], [x - 34, y + 30 + f * .5], [x - 12, y + 2]], INK.amber, { shade: '#d98a14', k: .4 });
}
function bubble(P, b, t) {
  const c = P.c, k = back(b.k); if (k <= .02) return; const size = b.size || 30, lines = b.text.split('\n'); c.font = `700 ${size}px "Bricolage Grotesque", system-ui, sans-serif`;
  const w = max(...lines.map(l => c.measureText(l).width)) + 46, h = lines.length * size * 1.18 + 28, [x, y] = b.at, tx = b.tip[0], ty = b.tip[1];
  c.save(); c.translate(tx, ty); c.scale(k, k); c.translate(-tx, -ty); const X = x - w / 2, Y = y - h / 2, side = ty > y;
  const mx = clamp(tx, X + 34, X + w - 34); P.shape([[mx - 15, side ? Y + h - 6 : Y + 6], [tx, ty], [mx + 15, side ? Y + h - 6 : Y + 6]], b.col || INK.cream, { curve: false });
  P.shape([[X + 14, Y], [X + w / 2, Y - 3], [X + w - 14, Y], [X + w + 2, Y + h / 2], [X + w - 14, Y + h], [X + w / 2, Y + h + 3], [X + 14, Y + h], [X - 2, Y + h / 2]], b.col || INK.cream, { a: .9 });
  P.shape([[mx - 13, side ? Y + h - 9 : Y + 9], [mix(mx, tx, .3), mix(side ? Y + h : Y, ty, .3)], [mx + 13, side ? Y + h - 9 : Y + 9]], b.col || INK.cream, { curve: false, w: 0 });
  let n = b.typed == null ? 1e9 : b.typed; lines.forEach((l, i) => { P.text(l.slice(0, max(0, n)), X + 23, Y + 14 + size * .86 + i * size * 1.18, size, b.ink || INK.line); n -= l.length; }); c.restore();
}
