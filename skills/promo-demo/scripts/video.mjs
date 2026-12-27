#!/usr/bin/env node
// Renders a promo-demo work folder. Usage: node video.mjs <stills|frames|encode> ... (run without arguments for help)
import { createRequire } from 'module';
import { execFileSync, spawnSync } from 'child_process';
import { pathToFileURL } from 'url';
import fs from 'fs';
import http from 'http';
import path from 'path';

const HELP = `node video.mjs stills <dir> <t1,t2,...>    frames at these seconds -> out/stills/*.jpg + contact sheets out/stills-N.png
node video.mjs frames <dir> [<from> <to>]  all frames, or only the seconds from..to over an existing render -> out/frames
node video.mjs encode <dir> <file.mp4>     frames + music.wav -> mp4, then checks and contact sheets out/video-N.png
Playwright is resolved from <dir>, the current folder, then $PLAYWRIGHT_FROM (a folder whose node_modules has it).`;
const die = m => { console.error('error: ' + m); process.exit(1); };

const [mode, dirArg, ...rest] = process.argv.slice(2);
if (!mode || !dirArg) { console.log(HELP); process.exit(mode ? 1 : 0); }
const dir = path.resolve(dirArg), outDir = path.join(dir, 'out'), frames = path.join(outDir, 'frames');
if (!fs.existsSync(path.join(dir, 'timeline.mjs'))) die(`${dir} has no timeline.mjs; copy assets/starter there first`);
const { DUR, FPS } = await import(pathToFileURL(path.join(dir, 'timeline.mjs')));
const TOTAL = Math.round(DUR * FPS), name = i => String(i).padStart(5, '0') + '.jpg';
const ff = args => execFileSync('ffmpeg', ['-v', 'error', '-y', ...args], { stdio: ['ignore', 'inherit', 'inherit'] });
const sheets = (prefix, input, vf) => {
  const re = new RegExp(`^${prefix}-\\d+\\.png$`);
  const list = () => fs.readdirSync(outDir).filter(f => re.test(f)).map(f => path.join(outDir, f));
  list().forEach(f => fs.rmSync(f));
  ff([...input, '-vf', vf, path.join(outDir, prefix + '-%d.png')]);
  return list().join('\n');
};

const playwright = () => {
  for (const from of [dir, process.cwd(), process.env.PLAYWRIGHT_FROM].filter(Boolean)) for (const pkg of ['playwright', 'playwright-core', '@playwright/test']) {
    try { const m = createRequire(path.join(path.resolve(from), 'noop.js'))(pkg); if (m.chromium) return m.chromium; } catch { /* next candidate */ }
  }
  die('playwright not found; set PLAYWRIGHT_FROM to a project that has it');
};

const TYPES = { '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.woff2': 'font/woff2' };
const withPages = async (count, quality, work) => {
  const server = http.createServer((q, r) => {
    const f = path.join(dir, path.normalize(decodeURIComponent(q.url.split('?')[0])));
    fs.readFile(f, (e, d) => { r.writeHead(e ? 404 : 200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); r.end(d); });
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await playwright().launch(), errors = new Set();
  try {
    await Promise.all([...Array(count)].map(async () => {
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
      page.on('pageerror', e => errors.add(e.message));
      page.on('console', m => { if (m.type() === 'warning') console.warn('page: ' + m.text()); });
      await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
      if (!await page.evaluate(() => !!(window.seek && window.ready))) die('the page sets no window.seek / window.ready: ' + [...errors].join('; '));
      await page.evaluate(() => window.ready());
      await work(async (t, file) => {
        await page.evaluate(t => new Promise(r => { window.seek(t); requestAnimationFrame(() => r()); }), t);
        await page.screenshot({ path: file, type: 'jpeg', quality });
      });
    }));
  } finally { await browser.close(); server.close(); }
  if (errors.size) die([...errors].join('\n'));
};

if (mode === 'stills') {
  const times = (rest[0] || '').split(',').map(Number);
  if (!rest[0] || times.some(Number.isNaN)) die('give the seconds: 0.5,2,3.75');
  const st = path.join(outDir, 'stills');
  fs.rmSync(st, { recursive: true, force: true }); fs.mkdirSync(st, { recursive: true });
  await withPages(1, 85, async shot => { for (const [i, t] of times.entries()) await shot(t, path.join(st, name(i))); });
  console.log(sheets('stills', ['-framerate', '1', '-i', path.join(st, '%05d.jpg')], 'scale=960:-1,tile=3x4:padding=6'));
} else if (mode === 'frames') {
  const [from, to] = rest.length ? rest.map(Number) : [0, DUR];
  if (!(to > from)) die('give both seconds: <from> <to>');
  if (!rest.length) fs.rmSync(frames, { recursive: true, force: true });
  fs.mkdirSync(frames, { recursive: true });
  const start = Math.round(from * FPS), end = Math.min(TOTAL, Math.round(to * FPS));
  let n = start;
  await withPages(5, 96, async shot => { while (n < end) { const i = n++; await shot(i / FPS, path.join(frames, name(i))); } });
  console.log(`rendered ${end - start} frames, folder has ${fs.readdirSync(frames).length} of ${TOTAL}`);
} else if (mode === 'encode') {
  const file = rest[0] && path.resolve(rest[0]), wav = path.join(dir, 'music.wav');
  if (!file) die('give the output file');
  if (!fs.existsSync(wav)) die('no music.wav; run node score.mjs in the work folder');
  const have = fs.existsSync(frames) ? fs.readdirSync(frames).length : 0;
  if (have !== TOTAL) die(`out/frames has ${have} frames, the timeline needs ${TOTAL}; run "frames" without a range`);
  ff(['-framerate', String(FPS), '-i', path.join(frames, '%05d.jpg'), '-i', wav, '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
    '-c:a', 'aac', '-b:a', '192k', '-t', String(DUR), '-movflags', '+faststart', file]);
  const info = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-count_packets', '-show_entries', 'stream=codec_type,width,height,nb_read_packets:format=duration,size', '-of', 'json', file]));
  const v = info.streams.find(s => s.codec_type === 'video'), loud = spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', file, '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'], { encoding: 'utf8' }).stderr.split('Summary:').at(-1);
  const lufs = +loud.match(/I:\s+(-?[\d.]+)/)[1], peak = +loud.match(/Peak:\s+(-?[\d.]+)/)[1];
  console.log(`${file}\n${v.width}x${v.height}, ${(+info.format.duration).toFixed(2)} s, ${v.nb_read_packets} frames, ${(info.format.size / 1e6).toFixed(1)} MB, ${lufs} LUFS, peak ${peak} dB`);
  console.log(sheets('video', ['-i', file], 'fps=2,scale=480:-1,tile=6x8:padding=4'));
  if (+v.nb_read_packets !== TOTAL || !info.streams.some(s => s.codec_type === 'audio')) die('the file does not match the timeline');
  if (lufs < -17 || lufs > -12 || peak > -1) console.warn('warning: loudness is outside -17..-12 LUFS or the peak is above -1 dB');
} else die(`unknown mode ${mode}\n${HELP}`);
