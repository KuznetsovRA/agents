// Small offline synth: own music, so no licence to clear. Notes are MIDI numbers, times are seconds.
import { writeFileSync } from 'fs';

const SR = 44100, TP = 2 * Math.PI;
const hz = m => 440 * 2 ** ((m - 69) / 12), saw = p => 2 * (p - Math.floor(p + .5));

// groove = [from, to]: pads duck under the kick only inside it
export const synth = (D, groove = [0, 0]) => {
  const N = Math.round(SR * D), [L, R, SL, SRr] = [0, 0, 0, 0].map(() => new Float32Array(N));
  let seed = 7;
  const rnd = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 2147483648 - 1; };
  const add = (t0, len, fn, g = 1, pan = 0, send = 0) => {
    const a = Math.round(t0 * SR), n = Math.min(Math.round(len * SR), N - a);
    const l = Math.cos((pan + 1) * Math.PI / 4), r = Math.sin((pan + 1) * Math.PI / 4);
    for (let i = Math.max(0, -a); i < n; i++) {
      const v = fn(i / SR) * g;
      L[a + i] += v * l; R[a + i] += v * r; SL[a + i] += v * l * send; SRr[a + i] += v * r * send;
    }
  };
  const duck = t => t < groove[0] || t >= groove[1] ? 1 : .45 + .55 * Math.min(1, (t % .5) / .5 * 1.8);

  // cut: .02 is muffled, .1 is bright
  const pad = (t0, len, notes, g = .13, cut = .08) => {
    for (const n of notes) for (const d of [-.07, .06]) {
      let y = 0, y2 = 0; const f = hz(n + d);
      add(t0, len, t => {
        const e = Math.min(1, t / .25) * Math.max(0, Math.min(1, (len - t) / .25));
        y += cut * (saw(f * t) - y); y2 += cut * (y - y2);
        return y2 * e * duck(t0 + t);
      }, g, d * 9, .35);
    }
  };
  const pluck = (t, n, g = .13, pan = 0) => {
    const f = hz(n);
    add(t, .6, x => (Math.sin(TP * f * x) + .35 * Math.sin(TP * 2 * f * x) * Math.exp(-x * 14)) * Math.exp(-x * 8) * Math.min(1, x / .003), g, pan, .5);
  };
  const bass = (t, n, len = .17, g = .3) => {
    const f = hz(n);
    add(t, len, x => Math.tanh(1.6 * (Math.sin(TP * f * x) + .3 * Math.sin(TP * 2 * f * x))) * Math.min(1, x / .006) * Math.max(0, Math.min(1, (len - x) / .03)), g);
  };
  const kick = (t, g = .85) => { let p = 0; add(t, .3, x => { p += (46 + 130 * Math.exp(-x * 38)) / SR; return Math.sin(TP * p) * Math.exp(-x * 13); }, g); };
  const noise = (t, len, decay, g, pan = 0, send = 0) => { let pr = 0; add(t, len, x => { const n = rnd(), v = n - pr; pr = n; return v * .5 * Math.exp(-x * decay); }, g, pan, send); };
  const clap = t => { for (const d of [0, .012, .024]) noise(t + d, .2, d < .02 ? 90 : 22, .3, 0, .4); };

  // Effects: whoosh for a cut, tick for a click or tap, ding for a result, riser into a drop
  const whoosh = (t, g = .5) => {
    let a = 0, b = 0;
    add(t - .4, .6, x => { const e = x < .4 ? (x / .4) ** 2 : Math.exp(-(x - .4) * 16); a += (.03 + .3 * e) * (rnd() - a); b += .02 * (a - b); return (a - b) * e; }, g, 0, .3);
  };
  const tick = (t, g = .3) => add(t, .05, x => Math.sin(TP * 1900 * x) * Math.exp(-x * 110) + rnd() * .4 * Math.exp(-x * 300), g);
  const ding = (t, notes, g = .12) => notes.forEach((n, i) => {
    const f = hz(n);
    add(t + i * .07, 1.3, x => (Math.sin(TP * f * x) + .3 * Math.sin(TP * 2.76 * f * x) * Math.exp(-x * 9)) * Math.exp(-x * 4) * Math.min(1, x / .002), g, i % 2 ? .3 : -.3, .5);
  });
  const riser = (from, to, g = .75) => {
    let a = 0, p = 0; const len = to - from;
    add(from, len, x => { const k = x / len; a += (.02 + .35 * k * k) * (rnd() - a); return a * k * k; }, g, 0, .3);
    add(from + len / 2, len / 2, x => { p += 180 * 2 ** (x / len * 6) / SR; return (Math.sin(TP * p) + .4 * saw(p)) * x; }, g * .2, 0, .4);
  };
  const drop = t => { kick(t, 1.15); bass(t, 24, 1.2); noise(t, 2.4, 2.4, .34, 0, .5); ding(t, [72, 76, 79, 84, 88], .13); };

  // One 2-second bar of the 120 BPM beat; calm bars let a dense scene breathe
  const bar = (t0, chord, root, { calm = false } = {}) => {
    pad(t0, 2.05, chord, .13, calm ? .04 : .1);
    for (let s = 0; s < 16; s++) {
      const t = t0 + s / 8;
      if (s % 4 === 0 && (!calm || s < 8)) kick(t);
      if (s % 8 === 4) clap(t);
      if (s % 4 === 2) noise(t, .12, 28, .2, .15); else if (!calm) noise(t, .05, 85, .08, -.2);
      if ((s % 4 !== 0 && s % 2 === 0) || s % 8 === 3) bass(t, root + (s % 8 === 6 ? 12 : 0));
      if ([0, 3, 6, 8, 11, 14].includes(s)) pluck(t, chord[(s * 3 + root) % chord.length] + 12, .13, s % 2 ? .45 : -.45);
    }
  };

  const save = (url, fade = 1.25) => {
    for (const [s, o, ds] of [[SL, L, [.0297, .0371, .0411, .0437]], [SRr, R, [.0307, .0361, .0419, .0449]]]) for (const d of ds) {
      const n = Math.round(d * SR), b = new Float32Array(n); let lp = 0;
      for (let i = 0; i < N; i++) { const k = i % n, y = b[k]; lp += .35 * (y - lp); b[k] = s[i] + lp * .78; o[i] += y * .16; }
    }
    let pk = 0;
    for (let i = 0; i < N; i++) {
      const t = i / SR, f = Math.min(1, t / .03) * Math.min(1, Math.max(0, (D - .05 - t) / fade));
      L[i] = Math.tanh(L[i] * 1.1) * f; R[i] = Math.tanh(R[i] * 1.1) * f;
      pk = Math.max(pk, Math.abs(L[i]), Math.abs(R[i]));
    }
    const o = Buffer.alloc(44 + N * 4), g = .85 / pk * 32767;
    o.write('RIFF', 0); o.writeUInt32LE(36 + N * 4, 4); o.write('WAVEfmt ', 8); o.writeUInt32LE(16, 16); o.writeUInt16LE(1, 20); o.writeUInt16LE(2, 22);
    o.writeUInt32LE(SR, 24); o.writeUInt32LE(SR * 4, 28); o.writeUInt16LE(4, 32); o.writeUInt16LE(16, 34); o.write('data', 36); o.writeUInt32LE(N * 4, 40);
    for (let i = 0; i < N; i++) { o.writeInt16LE(L[i] * g | 0, 44 + i * 4); o.writeInt16LE(R[i] * g | 0, 46 + i * 4); }
    writeFileSync(url, o);
  };
  return { pad, pluck, bass, kick, noise, clap, whoosh, tick, ding, riser, drop, bar, save };
};
