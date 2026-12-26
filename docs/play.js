// The director: three short acts. Every act is a pure function of its own time, so a page can play it and a film can render it frame by frame.
import { clamp, mix, ease, out, back, rnd } from './ink.js';
import { rest, HOLES } from './night.js';

const { sin, cos, PI, min, max, round } = Math;
const seg = (t, a, b) => clamp((t - a) / (b - a));
const on = (t, a, b, f = .22) => min(seg(t, a, a + f), 1 - seg(t, b - f * .6, b));          // 0 → 1 → 0
const say = (s, t, a, b, text, tip, at, o = {}) => { const k = on(t, a, b); if (k > 0) s.bubbles.push({ text, tip, at, k, typed: Math.floor((t - a - .1) * 26), ...o }); return k > 0 && t < a + .15 + text.length / 24 ? 1 : 0; };
export const number = n => Math.round(n).toLocaleString('en-US');

const GIANT = [742, 322], GIANT_UP = [842, 246], DOORMAN = [868, 604], GUEST = [336, 662];
const ask = (s, t, q) => {
  const k = on(t, .15, 2.1); s.guest.wave = k * .9; s.guest.look = k;
  s.guest.talk = say(s, t, .3, 2.2, q, GUEST, [196, 574], { size: 32 });
};

// He is back within the hour: one eye opens, two words, and the candle starts again.
export function warm(t, { away = 12, q = 'any news?', answer = 'Nothing new.' } = {}) {
  const s = rest(); ask(s, t, q);
  s.eye = .62 * on(t, 1.5, 4.4, .3); s.minutes = mix(away, 0, ease(seg(t, 2.6, 3.7)));
  s.mouth = say(s, t, 2.1, 4.5, answer, GIANT, [980, 176], { size: 38 }) * (.5 + .5 * sin(t * 16));
  return { s, cam: { x: mix(800, 780, ease(seg(t, 0, 1.4))), y: mix(450, 420, ease(seg(t, 0, 1.4))), z: 1 + .05 * on(t, .6, 4.9, .9) }, mood: 'warm' };
}
export const WARM = 5, COLD = 12.4, DOOR = 11;

// He is late: the candle is out, the giant has to read everything again before he can say the same two words.
export function cold(t, { away = 176, tokens = 524959, q = 'any news?', answer = 'Nothing new, bro.' } = {}) {
  const s = rest(); ask(s, t, q); s.minutes = max(60, away);
  const wake = ease(seg(t, 1.7, 2.7)), lie = ease(seg(t, 10.5, 11.6)), reading = on(t, 2.7, 7.9, .5), done = ease(seg(t, 2.8, 7.7));
  s.up = wake * (1 - lie); s.eye = min(seg(t, 1.55, 1.95), 1 - seg(t, 10.7, 11.1)); s.angry = .55 * on(t, 1.8, 3.4, .3) + .25 * reading;
  s.read = reading; s.sheets = reading; s.flood = done * (1 - ease(seg(t, 10.4, 11.4))); s.stack = mix(mix(1, .16, done), 1, ease(seg(t, 10.4, 11.5)));
  if (t > 2.6 && t < 10.6) s.tag = number(tokens * done);
  s.mouth = say(s, t, 8.2, 10.6, answer, GIANT_UP, [1110, 190], { size: 42 }) * (.5 + .5 * sin(t * 16));
  if (t > 11.5) s.minutes = mix(4, 0, seg(t, 11.5, 12.2));
  const z = ease(seg(t, 1.6, 3.2)) * (1 - ease(seg(t, 10.8, 12.2)));
  return { s, cam: { x: mix(800, 930, z), y: mix(450, 292, z), z: mix(1, 1.42, z) }, count: tokens * done, mood: reading > .2 ? 'read' : 'cold' };
}

// He is late, but there is somebody at the desk.
const PICKS = [1, 5, 2, 6, 9, 10, 0];                                       // pigeonholes he empties
export function door(t, { away = 176, q = 'any news?', news = null, answer = 'Nothing new.\nHe stays asleep.' } = {}) {
  const s = rest(), m = s.man; ask(s, t, q); s.minutes = max(60, away);
  const go = ease(seg(t, 3.0, 3.9)), home = ease(seg(t, 6.9, 7.8)), x = mix(mix(905, 1158, go), 905, home); m.x = x; m.step = max(on(t, 3.0, 3.9, .15), on(t, 6.9, 7.8, .15));
  m.look = t < 1.5 ? [-ease(seg(t, .4, .8)), 0] : t < 2.9 ? [mix(-1, .1, ease(seg(t, 1.5, 1.8))), ease(seg(t, 1.5, 1.8))] : t < 6.9 ? [.95, .1] : [mix(.95, -1, ease(seg(t, 7.2, 7.8))), 0];
  m.brow = on(t, .5, 1.5) + on(t, 7.9, 9.4); if (t > 1.6 && t < 2.95) { const k = on(t, 1.6, 2.95, .25); m.left = [mix(865, 896, k), mix(688, 674, k)]; m.right = [mix(945, 944, k), mix(688, 672, k)]; }
  PICKS.forEach((h, i) => {
    const a = 3.9 + i * .38, k = seg(t, a, a + .62), old = i % 3 != 1 || (!news && i > 4), star = news && i == 4; if (k <= 0) return;
    const [hx, hy] = HOLES[h], q = ease(k);
    if (k < 1 && k < .55) m.right = [mix(x + 44, hx - 8, sin(k * PI)), mix(690, hy, sin(k * PI))];
    if (old && !star) {                                                      // read before: it goes to the floor
      const f = seg(t, a + .3, a + 1.05); s.letters.push({ x: mix(hx, 1150 + rnd(i) * 250, q), y: mix(hy, 822, f * f) - sin(q * PI) * 50, a: (rnd(i + 4) - .5) * 5 * f, k: .78, junk: true });
    } else { const px = mix(hx, 1006 + i * 5, q), py = mix(hy, 668 - i * 5, q) - sin(q * PI) * 92; if (!(star && t > 8.4)) s.letters.push({ x: px, y: py, a: mix(.1, -.06 + i * .03, q), k: .86, seal: star }); }
  });
  if (news) {
    m.talk = say(s, t, 7.9, 10.6, 'One for you.\nHe stays asleep.', DOORMAN, [676, 470], { size: 34 });
    if (t > 8.4) { const k = ease(seg(t, 8.4, 9.3)); s.over.push({ x: mix(1026, 392, k), y: mix(648, 716, k) - sin(k * PI) * 130, a: -k * PI * 2, k: mix(.86, .9, k), seal: true }); }
    s.guest.wave = max(s.guest.wave, .35 * seg(t, 8.9, 9.3)); if (t > 9.3) say(s, t, 9.4, 11, news, [352, 664], [204, 560], { size: 27 });
  } else m.talk = say(s, t, 7.9, 10.4, answer, DOORMAN, [676, 470], { size: 34 });
  m.tip = on(t, 9.1, 10.3, .3); if (m.tip > .02) m.right = [mix(945, m.x + 34, m.tip), mix(688, 560 - m.tip * 26, m.tip)];
  const z = ease(seg(t, 1.4, 2.8)) * (1 - ease(seg(t, 8.2, 9.2)));
  return { s, cam: { x: mix(800, 1010, z), y: mix(450, 640, z), z: mix(1, 1.4, z) }, mood: 'door' };
}

export function idle(t, minutes) { const s = rest(); s.minutes = minutes; s.guest.look = .4 * sin(t * .5); s.man.look = [-.4 + .4 * sin(t * .4), 0]; return { s, cam: { x: 800, y: 450, z: 1 }, mood: 'idle' }; }
