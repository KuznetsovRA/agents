// node score.mjs -> music.wav
import { synth } from './synth.mjs';
import { DUR, FLIP, CUTS, CLICKS, FINALE, TOTAL } from './timeline.mjs';

const DROP = FLIP[1], s = synth(DUR, [DROP, FINALE]);
const CHORDS = [[60, 64, 67, 72], [59, 62, 67, 71], [57, 60, 64, 69], [57, 60, 65, 69]], ROOTS = [36, 31, 33, 29]; // C G Am F

s.pad(0, DROP, [45, 52, 57, 60], .2, .018); // muffled until the drop
for (let t = 0; t < FLIP[0]; t += 1) s.kick(t, .45);
s.riser(DROP - 1.6, DROP - .1);
s.drop(DROP);
for (let i = 0, t = DROP; t + 2 <= FINALE; i++, t += 2) s.bar(t, CHORDS[i % 4], ROOTS[i % 4]);

s.kick(FINALE, 1.1); s.pad(FINALE, DUR - FINALE, [48, 55, 60, 64, 67], .18, .09); s.bass(FINALE, 24, 3, .28); s.ding(FINALE, [72, 76, 79, 84]);

CUTS.forEach(t => s.whoosh(t)); CLICKS.forEach(t => s.tick(t)); TOTAL.forEach(([t]) => s.ding(t, [79, 86], .1));
s.save(new URL('music.wav', import.meta.url));
