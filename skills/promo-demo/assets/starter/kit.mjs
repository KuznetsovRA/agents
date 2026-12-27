// Building blocks of the compositor. Every update(t) is a pure function of t: frames render out of order in parallel pages.
export const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const sg = (t, a, b) => cl((t - a) / (b - a));
export const mix = (a, b, k) => a + (b - a) * k;
export const out = k => 1 - (1 - k) ** 4;
export const io = k => k < .5 ? 8 * k ** 4 : 1 - (-2 * k + 2) ** 4 / 2;
export const back = k => 1 + 2.4 * (k - 1) ** 3 + 1.4 * (k - 1) ** 2;

export const mk = (parent, cls = '', html = '', css = '') => {
  const e = document.createElement('div');
  e.className = cls; e.innerHTML = html; e.style.cssText = css;
  parent.appendChild(e);
  return e;
};

// Without decoding=sync a screenshot can catch a frame before a large image is painted.
export const img = (parent, src, width) => {
  const i = new Image();
  i.decoding = 'sync'; i.src = src; i.style.width = width + 'px';
  parent.appendChild(i);
  return i;
};

export const T = (e, x, y, scale = 1, opacity = 1, rot = '') => {
  e.style.transform = `translate(${x}px,${y}px) ${rot} scale(${scale})`;
  e.style.opacity = opacity;
  e.style.visibility = opacity <= .002 ? 'hidden' : ''; // not 'visible': it would show through a hidden parent
};

// Keyframes [[time, value], ...]
export const kf = (t, K, ease = io) => {
  if (t <= K[0][0]) return K[0][1];
  for (let i = 1; i < K.length; i++) if (t < K[i][0]) return mix(K[i - 1][1], K[i][1], ease(sg(t, K[i - 1][0], K[i][0])));
  return K.at(-1)[1];
};
// Keyframes of a point [[time, [x, y]], ...]
export const path = (t, K) => [0, 1].map(i => kf(t, K.map(([a, p]) => [a, p[i]])));

// Screens of one device: seq = [[time, name, 'push' | 'up' | undefined], ...]; undefined is a cross-fade.
export const screens = (els, seq, width) => t => {
  for (const e of Object.values(els)) e.style.cssText += ';opacity:0;z-index:0;transform:none';
  let i = 0;
  while (i + 1 < seq.length && t >= seq[i + 1][0]) i++;
  const [a, name, mode] = seq[i], k = out(sg(t, a, a + .38)), cur = els[name].style;
  cur.opacity = 1; cur.zIndex = 2;
  if (!i || k >= 1) return;
  const prev = els[seq[i - 1][1]].style;
  prev.opacity = 1; prev.zIndex = 1;
  if (mode === 'push') { cur.transform = `translateX(${(1 - k) * width}px)`; prev.transform = `translateX(${-k * width * .35}px)`; }
  else if (mode === 'up') cur.transform = `translateY(${(1 - k) * 500}px)`;
  else cur.opacity = sg(t, a, a + .12);
};

// Left-column caption that lives from a to b
export const caption = (parent, a, b, eyebrow, lines, sub) => {
  const e = mk(parent, 'cap', `<div class=eye>${eyebrow}</div><div style="height:28px"></div>${lines.map(l => `<span class=line><span>${l}</span></span>`).join('')}<div class=sub>${sub}</div>`);
  const L = [...e.querySelectorAll('.line>span')], eye = e.querySelector('.eye'), s = e.querySelector('.sub');
  return t => {
    const live = t >= a && t < b, x = io(sg(t, b - .25, b)), rise = (el, k, d) => { el.style.opacity = k; el.style.transform = `translateY(${d * (1 - k)}px)`; };
    e.style.display = live ? 'block' : 'none';
    if (!live) return;
    e.style.opacity = 1 - x; e.style.transform = `translateY(${-40 * x}px)`;
    rise(eye, out(sg(t, a, a + .4)), 20); rise(s, out(sg(t, a + .35, a + .85)), 24);
    L.forEach((l, i) => { l.style.transform = `translateY(${(1 - out(sg(t, a + .06 + i * .1, a + .55 + i * .1))) * 115}%)`; });
  };
};

const ARROW = '<svg width=54 height=60 viewBox="0 0 27 30"><path d="M3 2v21l5.6-5 3.6 8.4 4.2-1.8-3.6-8.2H20z" fill="var(--ink)" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/></svg>';
export const cursor = (parent, clicks) => {
  const e = mk(parent, 'abs', ARROW), r = mk(parent, 'ripple');
  return (t, x, y, opacity = 1) => {
    let s = 1, ro = 0;
    for (const c of clicks) {
      const d = t - c;
      if (d > -.08 && d < .1) s = .84;
      if (d > 0 && d < .4) { ro = 1 - d / .4; r.style.transform = `translate(${x}px,${y}px) scale(${.4 + d * 3})`; }
    }
    T(e, x - 6, y - 4, s, opacity);
    r.style.opacity = ro * opacity;
  };
};

// Running total: steps = [[time, from, to], ...]
export const counter = (e, steps, format) => t => {
  let v = steps[0][1], hot = 0;
  for (const [a, p, q] of steps) if (t >= a) { v = mix(p, q, out(sg(t, a, a + .5))); hot = 1 - sg(t, a, a + .5); }
  e.textContent = format(Math.round(v));
  e.style.color = hot > 0 ? 'var(--accent)' : 'var(--ink)';
  e.style.transform = `scale(${1 + hot * .08})`;
};

// Confetti: shots = [[time, x, y, radius], ...], the last shot fired by t is on screen. A radius under 900 leaves it over the text.
export const confetti = (parent, colors, shots) => {
  const P = [...Array(44)].map((_, i) => mk(parent, 'abs', '', `width:${12 + i % 4 * 5}px;height:${12 + i % 4 * 5}px;border-radius:${i % 2 ? 50 : 22}%;background:${colors[i % colors.length]}`));
  return t => {
    const [a, x, y, R = 900] = shots.filter(s => t >= s[0]).at(-1) || shots[0];
    P.forEach((p, i) => {
      const k = sg(t, a, a + 1.3), w = i * 2.4, r = out(k) * R * (.45 + i % 6 * .12);
      T(p, x + Math.cos(w) * r * 1.15, y + Math.sin(w) * r * .8 + k * k * 260, 1.3, k > 0 && k < 1 ? 1 - k * k : 0, `rotate(${k * 400 + i * 40}deg)`);
    });
  };
};

// The world turns over: front is replaced by back over spinning rays.
export const flip = (front, backside, rays, [a, b]) => t => {
  const k = io(sg(t, a, b)), ang = k * 180, live = t > a && t < b + 1;
  const wobble = t > b ? Math.exp(-(t - b) * 7) * Math.sin((t - b) * 22) * 9 : 0, z = 1 - .38 * Math.sin(Math.PI * k);
  front.style.display = ang < 90 ? 'block' : 'none';
  backside.style.display = ang >= 90 ? 'block' : 'none';
  front.style.transform = `scale(${z}) rotateX(${ang}deg)`;
  backside.style.transform = live ? `scale(${z}) rotateX(${ang - 180 + wobble}deg)` : 'none';
  front.style.borderRadius = backside.style.borderRadius = live && z < .995 ? '60px' : '0';
  rays.style.display = live ? 'block' : 'none';
  rays.style.transform = `rotate(${(t - a) * 120}deg) scale(1.2)`;
};

// Resolves when the page can be shot. A missing image rejects instead of rendering an empty panel.
export const ready = async (font, weights = [400, 500, 700], capWidth = 640) => {
  const loaded = await Promise.all(weights.map(w => document.fonts.load(`${w} 40px ${font}`)));
  if (loaded.some(f => !f.length)) console.warn(`font ${font}: no @font-face, the fallback is used`);
  // No img.decode(): on dozens of large PNGs at once Chromium throws EncodingError for valid files.
  await Promise.all([...document.images].map(i => new Promise((ok, no) => {
    const done = () => i.naturalWidth ? ok() : no(new Error('image not loaded: ' + i.src));
    if (i.complete) done(); else { i.onload = done; i.onerror = done; }
  })));
  for (const e of document.querySelectorAll('.cap')) {
    e.style.display = 'block';
    const w = Math.max(...[...e.querySelectorAll('.line>span')].map(l => l.offsetWidth));
    if (w > capWidth) e.style.fontSize = Math.floor(parseFloat(getComputedStyle(e).fontSize) * capWidth / w) + 'px';
  }
};
