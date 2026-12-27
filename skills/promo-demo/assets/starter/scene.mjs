// Example scene: hook, switch, flip, one product step, finale. Replace the drawn panels with real screenshots: img(panel, 'img/x.png', cssWidth).
import { mk, T, sg, out, io, back, path, caption, cursor, counter, confetti, flip, ready as kitReady } from './kit.mjs';
import { SWITCH, FLIP, CUTS, CLICKS, FINALE, TOTAL } from './timeline.mjs';

const $ = q => document.querySelector(q), A = $('#A'), B = $('#B'), rays = $('#rays');
const COLORS = ['var(--accent)', '#ffe57a', '#5a6bff', '#a5f06b', '#ff8fc7', '#4df0ee'];
rays.style.background = `conic-gradient(${[...Array(24)].map((_, i) => `${COLORS[i % 6]} ${i * 15}deg ${i * 15 + 15}deg`)})`;

// A: the world before the feature
mk(A, 'fill', '', 'background:linear-gradient(180deg,#e9e9ec,#c9c9cf)');
const hook = mk(A, 'big', 'The pain, in one line.', 'font-size:140px;top:450px;color:#4b4b52');
const sw = mk(A, 'abs panel', '<div style="padding:60px 70px;font-size:54px;color:#555">New feature</div>', 'width:760px;height:190px');
const knob = mk(A, 'abs', '', 'width:120px;height:64px;border-radius:99px');
const curA = cursor(A, CLICKS);

// B: the world with it
mk(B, 'fill', '', 'background:radial-gradient(circle at 20% 80%,#d9d0ff,transparent 50%),radial-gradient(circle at 90% 85%,#cfe6ff,transparent 45%),#fff');
const wow = mk(B, 'big', 'Everything <span class=gr>just flipped.</span>', 'font-size:150px;top:420px');
const stage = mk(B, 'stage'), panel = mk(stage, 'abs panel', '', 'width:760px;height:420px');
const rows = [['First item', 350], ['Second item', 120]].map(([n, v], i) => mk(panel, 'abs', `<span>${n}</span><span>${v}</span>`, `width:660px;padding:34px 0;margin:${60 + i * 130}px 50px;display:flex;justify-content:space-between;font-size:38px;border-bottom:2px solid #eee`));
const total = mk(B, 'total', '<div style="font-size:27px">Total</div><div></div>');
const cap = caption(B, CUTS[0], FINALE, 'Step', ['One action,', '<span class=gr>one benefit.</span>'], 'What it changes for the business.');
const end = mk(B, 'big', 'The promise, <span class=gr>again.</span>', 'font-size:130px;top:400px');
const cta = mk(B, 'big', '<span class=pill style="padding:22px 64px 27px">Available soon</span>', 'font-size:54px;letter-spacing:0;top:620px');
const curB = cursor(B, CLICKS);

const turn = flip(A, B, rays, FLIP), sum = counter(total.lastChild, TOTAL, v => '$' + v), pop = confetti(B, COLORS, [[FLIP[1], 960, 540]]);

window.seek = t => {
  turn(t);
  T(hook, 0, 0, 1 + t * .02, out(sg(t, .1, .5)) * (1 - sg(t, SWITCH - .2, SWITCH)));
  const s = out(sg(t, SWITCH, SWITCH + .4)), on = t >= CLICKS[0];
  T(sw, 580, 450 + (1 - s) * 80, 1, s);
  T(knob, 1150, 513 + (1 - s) * 80, 1, s);
  knob.style.background = on ? 'radial-gradient(circle at 88px 32px,#fff 24px,var(--accent) 25px)' : 'radial-gradient(circle at 32px 32px,#fff 24px,#aaa 25px)';
  curA(t, ...path(t, [[CLICKS[0] - .8, [1500, 950]], [CLICKS[0] - .1, [1210, 545]]]), s);

  T(wow, 0, 0, 1, out(sg(t, FLIP[1] - .35, FLIP[1] + .2)) * (1 - io(sg(t, CUTS[0] - .3, CUTS[0]))));
  pop(t);
  const c = out(sg(t, CUTS[0] - .1, CUTS[0] + .5)), x = io(sg(t, FINALE - .3, FINALE));
  T(stage, 0, (1 - c) * 1050 + x * 1050, 1, c > 0 && x < 1 ? 1 : 0);
  T(panel, 140, 250, 1, c);
  rows.forEach((r, i) => T(r, 0, 0, 1, sg(t, CLICKS[i + 1], CLICKS[i + 1] + .15)));
  cap(t); sum(t);
  T(total, 0, 0, 1, c * (1 - x));
  curB(t, ...path(t, [[CLICKS[1] - .7, [1500, 950]], [CLICKS[1] - .1, [1100, 420]], [CLICKS[1] + .3, [1100, 420]], [CLICKS[2] - .1, [1100, 550]]]), c * (1 - x));
  T(end, 0, 0, 1, out(sg(t, FINALE, FINALE + .5)));
  T(cta, 0, 0, back(sg(t, FINALE + 1, FINALE + 1.45)), sg(t, FINALE + 1, FINALE + 1.2));
};
window.ready = () => kitReady('Brand', []);
