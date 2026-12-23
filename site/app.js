import { PHOTO, estimate, gate, holds, project, pose, spring } from './model.js';

const $ = id => document.getElementById(id);
const all = (selector, root = document) => [...root.querySelectorAll(selector)];
const library = JSON.parse($('library').textContent);
const setups = new Map(library.setups.map(s => [s.id, s]));
const still = matchMedia('(prefers-reduced-motion: reduce)');
const TICKS = 420;
const SVG = 'http://www.w3.org/2000/svg';

const state = { a: null, b: null, split: 50, tick: 200, target: 90, playing: false };
const flight = $('flight');

function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

/* The pair on show */

const pairOf = (a, b) => library.pairs[`${a.id}:${b.id}`] || library.pairs[`${b.id}:${a.id}`];

// Each stretch with the side that gains there. Pairs are stored one way round only.
function whereNow() {
  const { a, b } = state;
  const sign = library.pairs[`${a.id}:${b.id}`] ? 1 : -1;
  return (pairOf(a, b)?.where || []).map(w => ({ ...w, side: w.lead * sign > 0 ? 'a' : 'b' }));
}
const TICKS_EACH = TICKS / library.stretches.length;
const stretchAt = tick => Math.min(Math.floor(tick / TICKS_EACH), library.stretches.length - 1);
let where = [];

// A control was launched once per shared setup. Show the launch that belongs to this pair.
function launchOf(side) {
  const [own, other] = side === 'a' ? [state.a, state.b] : [state.b, state.a];
  return own.launches.find(run => run.digest.startsWith(other.id)) || own.launches[0];
}

function showPicture(side, setup) {
  const image = document.querySelector(`[data-picture="${side}"]`);
  const scene = image.closest('.scene');
  const source = scene.querySelector('source');
  scene.style.backgroundImage = setup.tiny ? `url(${setup.tiny})` : 'none';
  if (setup.file) {
    const base = `assets/frames/${setup.file}`;
    if (source) source.srcset = `${base}-1280.avif 1280w, ${base}-1920.avif 1920w`;
    image.src = `${base}-1920.webp`;
  } else {
    source?.remove();
    image.src = setup.screenshot;
  }
  image.alt = `${setup.name}. ${setup.look || setup.what}`;
}

function showPair() {
  const { a, b } = state;
  const result = pairOf(a, b);
  $('verdict').textContent = result?.title || `${a.name} and ${b.name} flew on different Macs.`;
  // A photo from another spot has no gates, so say why.
  $('reason').textContent = [
    result?.body || 'Compare the pictures. Their frame rates say more about the machines than the setups.',
    ...[a, b].map(s => s.elsewhere && `${s.name}'s picture was taken nearby, so the route isn't drawn on it.`),
  ].filter(Boolean).join(' ');
  for (const side of ['a', 'b']) {
    const setup = state[side];
    const run = launchOf(side);
    for (const node of all(`[data-${side}]`)) {
      const key = node.dataset[side];
      if (key !== 'now') node.textContent = key === 'fps' || key === 'worst' ? run[key].toFixed(1) : setup[key];
    }
    flight.querySelector(`.side.${side}`).style.setProperty('--sea', setup.sea);
    document.querySelector(`[data-path="${side}.band"]`).setAttribute('d', run.band);
    document.querySelector(`[data-path="${side}.line"]`).setAttribute('d', run.line);
  }
  where = whereNow();
  drawStretches();
  drawGates();
  drawEvents();
  paint();
  tint();
}

function choose(side, id) {
  const setup = setups.get(id);
  const other = side === 'a' ? 'b' : 'a';
  if (state[other] === setup) state[other] = state[side];
  state[side] = setup;
  showPicture('a', state.a);
  showPicture('b', state.b);
  showPair();
  ladder();
  forest();
  const url = new URL(location);
  url.searchParams.set('a', state.a.id);
  url.searchParams.set('b', state.b.id);
  history.replaceState(null, '', url);
}

function tint() {
  const lead = state.split > 50 ? state.a : state.b;
  document.body.style.setProperty('--sky', lead.sky);
  document.body.style.setProperty('--sea', lead.sea);
}

/* The route, drawn in the sky of the photo */

const corners = points => 'M' + points.map(p => p.map(n => n.toFixed(1)).join(' ')).join('L') + 'Z';

function drawGates() {
  $('gates').replaceChildren();
  // The shared camera spot is what makes the projection true. Other photos get no gates.
  if ([state.a, state.b].some(s => s.elsewhere || !s.file)) return;
  const at = tick => gate(library.route, tick);
  const pair = (from, to) => `M${from.map(n => n.toFixed(1)).join(' ')}L${to.map(n => n.toFixed(1)).join(' ')}`;
  for (let second = 20; second > 3; second--) {
    const [near, far] = [at(second * 20), at(second * 20 + 20)];
    if (!near || !far) continue;
    const settled = where[stretchAt(second * 20)];
    const group = document.createElementNS(SVG, 'g');
    group.style.setProperty('--i', second - 4);
    for (const [name, d] of [
      ['rail', near.map((p, i) => pair(p, far[i])).join('')],
      [settled?.sure ? `gate ${settled.side}` : 'gate', corners(near)],
    ]) {
      const path = document.createElementNS(SVG, 'path');
      path.setAttribute('class', name);
      path.setAttribute('d', d);
      group.append(path);
    }
    $('gates').append(group);
  }
}

function drawStretches() {
  $('stretches').replaceChildren(...where.map((w, i) => {
    const name = library.stretches[i];
    const item = element('li', { className: w.side + (w.sure ? ' sure' : '') }, element('i'),
      element('span', {}, name[0].toUpperCase() + name.slice(1)), ' ', element('b', {}, `+${Math.abs(w.lead).toFixed(1)}`));
    item.style.setProperty('--lead', Math.abs(w.lead));
    item.style.setProperty('--half', w.half);
    return item;
  }));
}

/* The playhead */

const slot = tick => Math.min(Math.floor(tick / library.bin_ticks), library.bins - 1);
let spoken = -1;
const camera = { x: null, v: 0 };
let sizes;

function measure() {
  const scene = flight.querySelector('.scene');
  sizes = { view: flight.clientWidth, scene: scene.offsetWidth };
  flight.style.setProperty('--deck', $('deck').offsetHeight + 'px');
}

// Where the photo has to slide so the point being flown stays in view on a narrow screen.
function panFor(tick) {
  const { x, z } = pose(library.route, Math.max(tick, 88));
  const point = project([x, 101.62, z]);
  const spare = sizes.scene - sizes.view;
  const wanted = (point[0] / PHOTO.width) * sizes.scene - sizes.view / 2;
  return -Math.min(Math.max(wanted, 0), spare);
}

function paint() {
  const { tick } = state;
  const at = slot(tick);
  flight.style.setProperty('--tick', tick / TICKS);
  for (const side of ['a', 'b']) {
    const [, middle, high] = launchOf(side).ribbon[at];
    const cell = document.querySelector(`[data-${side}="now"]`);
    cell.textContent = middle.toFixed(1);
    cell.title = `Median ${middle} ms, slowest 5% over ${high} ms`;
  }
  const seconds = (tick / 20).toFixed(1);
  const stretch = stretchAt(tick);
  $('clock').textContent = `${seconds} s, ${library.stretches[stretch]}`;
  if (stretch !== spoken || $('here').dataset.pair !== `${state.a.id}${state.b.id}`) {
    spoken = stretch;
    $('here').dataset.pair = `${state.a.id}${state.b.id}`;
    $('here').textContent = where[stretch]?.say || 'These two flights can\'t be compared stretch by stretch.';
    [...$('stretches').children].forEach((item, i) => item.classList.toggle('now', i === stretch));
  }
  $('playhead').setAttribute('aria-valuenow', seconds);
  $('playhead').setAttribute('aria-valuetext', `${$('clock').textContent}. ${$('here').textContent}`);
  $('playhead').classList.toggle('flip', tick > TICKS * 0.6);
  const [front, back] = $('craft').children;
  const marker = !state.a.elsewhere && !state.b.elsewhere && gate(library.route, tick);
  front.setAttribute('d', marker ? corners(marker) : '');
  back.setAttribute('d', marker ? corners(marker) : '');
}

let last = 0;
let frame = 0;
const divider = { x: 50, v: 0 };

function step(now) {
  const seconds = last ? (now - last) / 1000 : 1 / 60;
  last = now;
  let busy = false;
  if (state.playing) {
    state.tick = Math.min(state.tick + seconds * 20, TICKS);
    if (state.tick >= TICKS) play(false);
    paint();
    busy = true;
  }
  if (divider.x !== state.split) {
    if (still.matches || dragging === 'split') Object.assign(divider, { x: state.split, v: 0 });
    else busy = !spring(divider, state.split, seconds) || busy;
    flight.style.setProperty('--split', divider.x + '%');
  }
  const pan = panFor(state.tick);
  if (camera.x === null || still.matches) Object.assign(camera, { x: pan, v: 0 });
  else if (camera.x !== pan) busy = !spring(camera, pan, seconds, 40, 13) || busy;
  flight.style.setProperty('--pan', camera.x.toFixed(2) + 'px');
  frame = busy ? requestAnimationFrame(step) : 0;
  if (!busy) last = 0;
}
const wake = () => { frame ||= requestAnimationFrame(step); };

function play(on) {
  if (on && state.tick >= TICKS) state.tick = 0;
  state.playing = on;
  $('play').setAttribute('aria-label', on ? 'Pause the flight' : 'Play the flight');
  $('play').querySelector('path').setAttribute('d', on ? 'M6 4h4v16H6zM14 4h4v16h-4z' : 'M7 4v16l13-8z');
  wake();
}

function seek(tick) {
  play(false);
  state.tick = Math.min(Math.max(tick, 0), TICKS);
  $('stutter').hidden = true;
  paint();
  wake();
}

function setSplit(percent) {
  state.split = Math.min(Math.max(percent, 0), 100);
  $('split').setAttribute('aria-valuenow', Math.round(state.split));
  tint();
  wake();
}

let dragging = null;
function drag(target, name, move) {
  target.addEventListener('pointerdown', event => {
    if (event.button || event.target.closest('button')) return;
    dragging = name;
    target.setPointerCapture(event.pointerId);
    move(event);
  });
  target.addEventListener('pointermove', event => dragging === name && move(event));
  for (const end of ['pointerup', 'pointercancel']) target.addEventListener(end, () => { dragging = null; });
}

const splitAt = event => setSplit((event.clientX / sizes.view) * 100);
drag($('split'), 'split', splitAt);
drag($('trace'), 'trace', event => {
  const box = $('trace').getBoundingClientRect();
  seek(((event.clientX - box.left) / box.width) * TICKS);
});
// Anywhere else on the picture, a click sends the divider there.
flight.addEventListener('click', event => {
  if (!event.target.closest('.deck, .top, .split, .stutter')) splitAt(event);
});

function keys(node, move) {
  node.addEventListener('keydown', event => {
    const by = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -5, PageUp: 5 }[event.key];
    const to = { Home: 0, End: 1 }[event.key];
    if (by === undefined && to === undefined) return;
    event.preventDefault();
    move(by, to);
  });
}
keys($('split'), (by, to) => setSplit(to === undefined ? state.split + by * 4 : to * 100));
keys($('playhead'), (by, to) => seek(to === undefined ? state.tick + by * library.bin_ticks : to * TICKS));
$('play').addEventListener('click', () => play(!state.playing));

/* Stutters */

function drawEvents() {
  $('stutter').hidden = true;
  $('events').replaceChildren(...['a', 'b'].flatMap(side => launchOf(side).events.map(event => {
    const kind = event.stutter ? 'Stutter' : 'Longest frame';
    const button = element('button', {
      type: 'button', className: `event ${side}${event.stutter ? ' stutter' : ''}`,
      'aria-label': `${kind}, ${state[side].name}: ${event.ms} ms at ${(event.tick / 20).toFixed(1)} seconds`,
    }, element('span'));
    button.style.setProperty('--at', event.tick / TICKS);
    button.addEventListener('click', () => {
      seek(event.tick);
      inspect(side, event, kind);
    });
    return button;
  })));
}

function inspect(side, event, kind) {
  const other = side === 'a' ? 'b' : 'a';
  const twin = event.stutter && launchOf(other).events.find(e => e.stutter && Math.abs(e.tick - event.tick) < 10);
  const why = event.stutter
    ? twin
      ? 'The other flight stuttered within half a second of the same spot, so blame the place, not the setup.'
      : 'More than twice its neighbours. The other flight was smooth here.'
    : 'The slowest frame of this flight, but too close to its neighbours to call a stutter.';
  const bars = element('div', { className: `bars ${side}`, ariaHidden: 'true' });
  event.around.forEach((ms, i) => {
    const bar = element('i', { className: i === event.at ? 'worst' : '' });
    bar.style.height = `${(ms / Math.max(...event.around)) * 100}%`;
    bars.append(bar);
  });
  const panel = $('stutter');
  panel.style.setProperty('--at', event.tick / TICKS);
  panel.replaceChildren(
    element('p', {}, element('b', {}, `${state[side].name}: ${event.ms} ms`), ` ${kind.toLowerCase()} at ${(event.tick / 20).toFixed(1)} s`),
    bars, element('p', {}, why));
  panel.hidden = false;
}

/* Target frame rate, shared by the flight and the chooser */

function setTarget(target) {
  state.target = target;
  const budget = 1000 / target;
  for (const input of all('[name=target], [name=hold]')) input.checked = Number(input.value) === target;
  $('budget').setAttribute('d', `M0 ${budget.toFixed(2)}H${TICKS}`);
  const label = $('budget-label');
  label.style.setProperty('--ms', Math.min(budget, 13.4));
  label.replaceChildren(`${target} FPS`, element('i', {}, ` needs ${budget.toFixed(1)} ms${budget > 13.6 ? ', above this chart' : ''}`));
  ladder();
}
for (const input of all('[name=target], [name=hold]')) input.addEventListener('change', () => setTarget(Number(input.value)));

/* Changing a setup */

let picking = 'a';
function openPicker(side) {
  picking = side;
  $('picker-title').textContent = side === 'a' ? 'Choose the left picture' : 'Choose the right picture';
  $('choices').replaceChildren(...library.setups.map(setup => {
    const button = element('button', { type: 'button', 'aria-pressed': String(state[side] === setup) },
      element('img', { src: setup.file ? `assets/frames/${setup.file}-480.webp` : setup.screenshot, alt: '', width: 480, height: 270 }),
      element('b', {}, setup.name), element('small', {}, setup.what),
      element('small', {}, `${setup.launches[0].fps.toFixed(1)} FPS average`));
    button.addEventListener('click', () => { choose(side, setup.id); $('picker').close(); });
    return element('li', {}, button);
  }));
  $('picker').showModal();
}
for (const button of all('[data-pick]')) button.addEventListener('click', () => openPicker(button.dataset.pick));
$('picker').addEventListener('click', event => event.target === $('picker') && $('picker').close());

/* For this Mac */

const REFERENCE = library.setups[0].hardware;
const CORES = library.chips;
const SCREENS = [
  ['MacBook Pro 14-inch', [3024, 1898], 120], ['MacBook Pro 16-inch', [3456, 2234], 120],
  ['MacBook Air 13-inch', [2560, 1664], 60], ['MacBook Air 15-inch', [2880, 1864], 60],
  ['iMac 24-inch', [4480, 2520], 60], ['Studio Display 5K', [5120, 2880], 60],
  ['4K monitor', [3840, 2160], null], ['1440p monitor', [2560, 1440], null], ['1080p monitor', [1920, 1080], null],
];
const chipName = chip => `${chip.family}${chip.tier === 'base' ? '' : ' ' + chip.tier[0].toUpperCase() + chip.tier.slice(1)}`;

function fillPickers() {
  $('chip').append(...CORES.map((chip, i) => element('option', { value: i }, chipName(chip))));
  $('screen').append(...SCREENS.map(([name], i) => element('option', { value: i }, name)));
  const params = new URLSearchParams(location.search);
  const family = params.get('family') || REFERENCE.family;
  const tier = params.get('tier') || (params.get('family') ? 'base' : REFERENCE.tier);
  $('chip').value = Math.max(0, CORES.findIndex(c => c.family === family && c.tier === tier));
  $('screen').value = 0;
}

// Chrome names the chip in its WebGL renderer string. Read when the section is near, never sent.
function detect() {
  const screen = SCREENS.findIndex(([, [w, h]]) => Math.abs(w - devicePixelRatio * window.screen.width) < 2 && Math.abs(h - devicePixelRatio * window.screen.height) < 70);
  if (screen >= 0) $('screen').value = screen;
  if (new URLSearchParams(location.search).has('family')) return ladder();
  const gl = document.createElement('canvas').getContext('webgl');
  const info = gl?.getExtension('WEBGL_debug_renderer_info');
  const name = info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : '';
  gl?.getExtension('WEBGL_lose_context')?.loseContext();
  const match = /Apple ([MA]\d+)(?: (Pro|Max|Ultra))?/.exec(name);
  const chip = match ? CORES.findIndex(c => c.family === match[1] && c.tier === (match[2] || 'base').toLowerCase()) : -1;
  if (chip >= 0) $('chip').value = chip;
  ladder();
}

const AXIS = [55, 125];
const along = fps => `${((Math.min(Math.max(fps, AXIS[0]), AXIS[1]) - AXIS[0]) / (AXIS[1] - AXIS[0])) * 100}%`;

function ladder() {
  if (!$('chip').options.length) return;
  const chip = CORES[$('chip').value];
  const [screenName, pixels, refresh] = SCREENS[$('screen').value];
  const sameChip = chip.family === REFERENCE.family && chip.tier === REFERENCE.tier;
  const flown = sameChip && $('screen').value === '0';
  const { target } = state;
  const cores = `${Math.min(...chip.gpu)}${chip.gpu.length > 1 ? ' to ' + Math.max(...chip.gpu) : ''} GPU cores`;

  if (flown) {
    $('basis').textContent = 'Measured on this chip and screen.';
    $('basis-why').textContent = 'My M4 has 10 GPU cores. Some M4 Macs have 8, and I haven\'t flown one of those.';
  } else if (sameChip) {
    $('basis').textContent = 'Worked out, not flown.';
    $('basis-why').textContent = `I flew at 3024 by 1898. The ${screenName} draws ${(pixels[0] * pixels[1] / (3024 * 1898)).toFixed(1)} times as many pixels, and I adjusted each frame by the 1.9 ms per million pixels fitted in the experiment log. Sildur's costs about 1.6 times that, from only three measurements.`;
  } else {
    $('basis').textContent = `Nobody has flown this route on an ${chipName(chip)}.`;
    $('basis-why').textContent = `It has ${cores} against this M4's 10. That doesn't convert to FPS: at 32 chunks about 70% of the frame is terrain, not shading. So these are the M4's results, with how fast your Mac would have to be next to it.`;
  }
  if (refresh && target > refresh) $('basis-why').textContent += ` This screen refreshes ${refresh} times a second, so frames past ${refresh} FPS won't be seen.`;

  const rows = library.setups.map(setup => {
    const run = setup.launches[0];
    const numbers = flown ? run : estimate(setup, run, pixels) || run;
    return { setup, numbers, state: holds(numbers.worst, target) };
  }).sort((x, y) => y.numbers.worst - x.numbers.worst);

  $('ladder').replaceChildren(...rows.map(({ setup, numbers, state: fit }) => {
    const speed = target / numbers.worst;
    const words = sameChip
      ? { yes: `Holds ${target}`, close: `Too close to ${target} to promise`, no: `Drops below ${target}` }[fit]
      : speed <= 0.97 ? `Fine even at ${speed.toFixed(2)} times the M4's speed` : `Needs ${speed.toFixed(2)} times the M4's speed`;
    const bar = element('div', { className: 'span' });
    bar.style.left = along(numbers.worst);
    bar.style.right = `calc(100% - ${along(numbers.fps)})`;
    const axis = element('div', { className: 'axis', role: 'img', 'aria-label': `Slowest five seconds ${numbers.worst.toFixed(0)} FPS, average ${numbers.fps.toFixed(0)} FPS` }, bar,
      element('span', { className: 'low' }, numbers.worst.toFixed(0)), element('span', { className: 'high' }, numbers.fps.toFixed(0)), element('i', { className: 'goal' }));
    axis.style.setProperty('--low', along(numbers.worst));
    axis.style.setProperty('--high', along(numbers.fps));
    axis.style.setProperty('--goal', along(target));
    const compare = element('button', { type: 'button', className: 'act quiet' }, 'Put it in the picture');
    compare.addEventListener('click', () => {
      if (state.a !== setup) choose('b', setup.id);
      setSplit(state.a === setup ? 85 : 15);
      flight.scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth' });
    });
    return element('li', { className: `${sameChip ? fit : 'unknown'}${flown ? '' : ' hollow'}` },
      element('img', { src: setup.file ? `assets/frames/${setup.file}-480.webp` : setup.screenshot, alt: '', width: 480, height: 270, loading: 'lazy' }),
      element('div', { className: 'who' }, element('h3', {}, setup.name), element('p', {}, setup.look || setup.what)),
      element('div', { className: 'fit' }, element('strong', {}, words), axis), compare);
  }));
}
for (const id of ['chip', 'screen']) $(id).addEventListener('change', ladder);

/* Trust */

const REACH = 20;
const place = delta => `${((Math.min(Math.max(delta, -REACH), REACH) + REACH) / (2 * REACH)) * 100}%`;

function forest() {
  const by = document.querySelector('[name=count]:checked').value;
  const control = library.setups.find(s => s.kind === 'control');
  if (!control) return;
  const rows = library.repeats.map(r => ({ ...r, name: `${control.name} against itself`, same: true }));
  for (const setup of library.setups) {
    if (setup === control) continue;
    const key = [`${setup.id}:${control.id}`, `${control.id}:${setup.id}`].find(k => library.pairs[k]);
    if (!key) continue;
    const sign = key.startsWith(setup.id) ? 1 : -1;
    rows.push({ ...library.pairs[key], delta: library.pairs[key].delta * sign, name: `${setup.name} against ${control.name}` });
  }
  const nodes = $('forest').children.length === rows.length ? [...$('forest').children] : rows.map(() => element('div', { className: 'contrast' }, element('span'), element('div', {}, element('i')), element('strong')));
  rows.forEach((row, i) => {
    const [label, lane, call] = nodes[i].children;
    const certain = by === 'flight' ? Math.abs(row.delta) > row.flight : row.verdict === 'real';
    const lo = row.delta - row[by];
    const hi = row.delta + row[by];
    label.textContent = row.name;
    lane.style.setProperty('--at', place(row.delta));
    lane.firstChild.style.left = place(lo);
    lane.firstChild.style.right = `calc(100% - ${place(hi)})`;
    call.textContent = `${row.delta > 0 ? '+' : '−'}${Math.abs(row.delta).toFixed(1)}, ${certain ? (row.same ? 'called real, wrongly' : 'called real') : 'called a tie'}`;
    nodes[i].className = `contrast${certain ? ' certain' : ''}${certain && row.same ? ' wrong' : ''}`;
  });
  if (!nodes[0].parentNode) $('forest').replaceChildren(...nodes);
}
for (const input of all('[name=count]')) input.addEventListener('change', forest);

/* Copy buttons */

for (const button of all('[data-copy]')) button.addEventListener('click', async () => {
  const text = $(button.dataset.copy);
  try {
    await navigator.clipboard.writeText(text.textContent);
    $('copied').textContent = 'Copied.';
  } catch {
    text.hidden = false;
    getSelection().selectAllChildren(text);
    $('copied').textContent = 'Your browser blocked copying. The text is selected instead.';
  }
});

/* Start */

const params = new URLSearchParams(location.search);
const wanted = key => library.setups.find(s => params.get(key) && (s.digest || s.id).startsWith(params.get(key)));
const [first, second] = library.opening.map(id => setups.get(id));
state.a = wanted('a') || first;
state.b = wanted('b') || (state.a === second ? first : second);
if (state.a === state.b) state.b = state.a === first ? second : first;
if (state.a !== first) showPicture('a', state.a);
if (state.b !== second) showPicture('b', state.b);

measure();
new ResizeObserver(() => { measure(); wake(); }).observe($('deck'));
addEventListener('resize', () => { measure(); wake(); });
fillPickers();
showPair();
ladder();
forest();
new IntersectionObserver((entries, observer) => {
  if (entries.some(e => e.isIntersecting)) { observer.disconnect(); detect(); }
}, { rootMargin: '400px' }).observe($('choose'));

if (still.matches) {
  wake();
} else {
  // One opening move: the gates light in order and the flight plays through once.
  flight.classList.add('arriving');
  state.tick = 88;
  play(true);
}
document.addEventListener('visibilitychange', () => { last = 0; });
