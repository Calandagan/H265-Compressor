'use strict';

const TOKEN = document.querySelector('meta[name="token"]').content;
const ROW = 52;
const $ = (id) => document.getElementById(id);

const state = {
  version: 0,
  generation: 0,
  items: new Map(),
  order: [],
  status: null,
  settings: null,
  history: [],
  folders: [],
  view: 'library',
  filter: 'all',
  search: '',
  sort: 'path',
  picked: new Set(),
  anchor: null,
  shown: [],
  finished: [],
  offline: 0,
  closed: false,
  doneCount: -1,
};

// The words come from i18n.js (t, plural, LANG, LOCALE), loaded before this file.
const FILTERS = [
  ['all', t('All'), () => true],
  ['ready', t('To compress'), (item) => item.state === 'ready'],
  ['queue', t('In queue'), (item) => item.state === 'queued' || item.state === 'working'],
  ['done', t('Done'), (item) => item.state === 'done'],
  ['skip', t('Skipped'), (item) => item.state === 'skip'],
  ['failed', t('Failed'), (item) => item.state === 'failed'],
];
const CODECS = { h264: 'H.264', hevc: 'HEVC', av1: 'AV1', vp9: 'VP9', mpeg2video: 'MPEG-2', mpeg4: 'MPEG-4', vc1: 'VC-1', vvc: 'VVC', wmv3: 'WMV' };
const STAGES = [['measure', t('Measure')], ['encode', t('Encode')], ['check', t('Check')]];

/* Small tools */

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name === 'class') node.className = value;
    else if (name === 'text') node.textContent = value;
    else if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (name in node && name !== 'list') node[name] = value;
    else node.setAttribute(name, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(child));
  }
  return node;
}

function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
}

const number = (value, digits = 0) => value.toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
const percent = (part) => t('{value}%', { value: number(Math.round(part * 100)) });

function bytes(count) {
  if (!count) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let unit = 0;
  let value = count;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${number(value, unit >= 3 ? 2 : unit === 2 ? 0 : 0)} ${units[unit]}`;
}

function rate(bits) {
  if (!bits) return '—';
  return `${number(bits / 1e6, bits < 1e7 ? 2 : 1)} Mb/s`;
}

function clock(seconds) {
  const whole = Math.max(0, Math.round(seconds));
  if (whole < 60) return `${whole} s`;
  if (whole < 3600) return `${Math.floor(whole / 60)} min`;
  return `${Math.floor(whole / 3600)} h ${Math.floor((whole % 3600) / 60)} min`;
}

function shape(item) {
  if (!item.width) return '';
  if (item.width >= 3800 || item.height >= 2000) return '4K';
  if (item.width >= 1900 || item.height >= 1000) return '1080p';
  if (item.width >= 1260 || item.height >= 700) return '720p';
  return `${item.height}p`;
}

function byCard(item) {
  if (item.by) return item.by.startsWith('nvenc');
  return Boolean(state.settings && state.settings.mode === 'gpu' && state.status && state.status.tools.nvenc);
}

const dial = (item, value) => `${byCard(item) ? 'CQ' : 'CRF'} ${number(value, value % 1 ? 1 : 0)}`;

function quality(item) {
  if (item.quality === null || item.quality === undefined) return '';
  return dial(item, item.quality);
}

function shortFolder(folder) {
  for (const root of state.folders) {
    const clean = root.replace(/[\\/]+$/, '');
    if (folder.toLowerCase().startsWith(clean.toLowerCase())) {
      const base = clean.slice(clean.lastIndexOf('\\') + 1) || clean;
      return base + folder.slice(clean.length);
    }
  }
  return folder;
}

let toastTimer = 0;
function toast(text) {
  const box = $('toast');
  box.textContent = text;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, 4200);
}

async function api(path, body) {
  const options = { headers: { 'X-Token': TOKEN } };
  if (body !== undefined) {
    options.method = 'POST';
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const answer = await fetch(path, options);
  const told = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(told.error || `Error ${answer.status}`), { status: answer.status });
  return told;
}

// The key changes every time the program starts: a page left open from the
// last time must be loaded again to get the new one.
function renew() {
  const last = Number(sessionStorage.getItem('renewed') || 0);
  if (Date.now() - last < 10000) return false;
  sessionStorage.setItem('renewed', String(Date.now()));
  window.location.reload();
  return true;
}

async function ask(path, body) {
  try {
    return await api(path, body);
  } catch (error) {
    toast(error.message);
    return null;
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Rebuild a part of the page only when what it shows changed: a button that is
// replaced while it is being pressed loses the click.
const built = new Map();
function once(part, sign, build) {
  if (built.get(part) === sign) return false;
  built.set(part, sign);
  build();
  return true;
}

/* Keeping up with the program */

function apply(told) {
  if (told.generation !== state.generation) {
    state.generation = told.generation;
    state.items.clear();
    state.order = [];
    state.picked.clear();
    state.finished = [];
    rowCache.forEach((held) => held.node.remove());
    rowCache.clear();
  }
  for (const item of told.items) {
    const before = state.items.get(item.id);
    if (!before) state.order.push(item.id);
    else if ((before.state === 'queued' || before.state === 'working')
      && !(item.state === 'queued' || item.state === 'working')
      && !(item.state === 'ready' && (item.saving === null || item.saving === before.saving))) {
      state.finished = [item.id, ...state.finished.filter((id) => id !== item.id)].slice(0, 200);
    }
    state.items.set(item.id, item);
  }
  state.version = told.version;
  state.status = told.status;
}

async function watch() {
  while (!state.closed) {
    try {
      const told = await api(`/api/changes?since=${state.version}&generation=${state.generation}&timeout=20`);
      state.offline = 0;
      apply(told);
      draw();
      await sleep(150);
    } catch (error) {
      if (error.status === 403 && renew()) return;
      state.offline += 1;
      draw();
      await sleep(1500);
    }
  }
}

let drawing = false;
function draw() {
  if (drawing) return;
  drawing = true;
  const run = () => { drawing = false; render(); };
  // A minimized window gets no animation frames, and its title must still show the progress.
  if (document.hidden) setTimeout(run, 0); else requestAnimationFrame(run);
}

/* The whole page */

function render() {
  if (state.closed) return;
  const status = state.status;
  renderBanner();
  renderTop();
  if (!status) return;
  const done = [...state.items.values()].filter((item) => item.state === 'done').length;
  if (done !== state.doneCount) {
    state.doneCount = done;
    loadHistory();
  }
  if (state.view === 'library') renderLibrary();
  if (state.view === 'activity') renderActivity();
}

function renderBanner() {
  const status = state.status;
  let shown = {};
  if (state.offline > 2) shown = { text: t('The connection with the program was lost. Open H265Compressor again.') };
  else if (status && !status.usable) shown = ffmpegBanner(status);
  else if (status && status.note) shown = { text: status.note };
  $('banner').hidden = !shown.text;
  say($('banner-text'), shown.text);
  say($('banner-action'), shown.action);
  say($('banner-hint'), shown.hint);
}

// Text that only changes when it has to, and hides when there is none: the
// button stays the same element while a download goes on.
function say(node, text) {
  node.hidden = !text;
  if (text && node.textContent !== text) node.textContent = text;
}

// Without a usable ffmpeg: what is wrong, the download the program offers and
// how far it has got, and the other way of putting ffmpeg in place.
function ffmpegBanner(status) {
  const fetching = status.fetch;
  if (fetching && fetching.running) {
    if (!fetching.total) return { text: t('Downloading ffmpeg…') };
    if (fetching.done >= fetching.total) return { text: t('Getting ffmpeg ready…') };
    const percent = Math.floor((fetching.done / fetching.total) * 100);
    return { text: t('Downloading ffmpeg · {percent}% of {size}', { percent, size: bytes(fetching.total) }) };
  }
  const offer = status.fetch_size ? t('Download ffmpeg ({size})', { size: bytes(status.fetch_size) }) : '';
  const hint = t('Or put ffmpeg.exe and ffprobe.exe in an “ffmpeg” folder next to this program and press Scan.');
  if (fetching && fetching.error) return { text: fetching.error, action: offer && t('Try again'), hint };
  return { text: ffmpegProblem(status), action: offer, hint };
}

// What is wrong with the ffmpeg found, and where it is.
function ffmpegProblem(status) {
  const tools = status.tools || {};
  const folder = (tools.ffmpeg || '').slice(0, Math.max(0, (tools.ffmpeg || '').lastIndexOf('\\'))) || tools.ffmpeg;
  if (status.problem === 'broken') return t('The ffmpeg found in {folder} does not start.', { folder });
  if (status.problem === 'lacks') {
    if (!tools.x265 && !tools.vmaf) return t('The ffmpeg found in {folder} has neither libx265 nor libvmaf, which this program needs.', { folder });
    return t('The ffmpeg found in {folder} has no {lib}, which this program needs.', { folder, lib: tools.x265 ? 'libvmaf' : 'libx265' });
  }
  return t('This program needs ffmpeg to read and compress videos, and it is not on this computer.');
}

function liveItem() {
  const live = state.status && state.status.live;
  return live ? state.items.get(live.id) : null;
}

function renderTop() {
  const status = state.status;
  const pill = $('now');
  const count = $('queue-count');
  if (!status) return;
  const waiting = status.queue + (status.live ? 1 : 0);
  count.hidden = !waiting;
  count.textContent = waiting;
  const item = liveItem();
  if (status.running && status.live && item) {
    const stage = (STAGES.find(([key]) => key === status.live.stage) || ['', t('Working')])[1];
    const part = percent(status.live.done);
    fill(pill, el('span', { class: `dot busy${status.paused ? '' : ' pulse'}` }),
      `${status.paused ? t('Paused') : stage} ${part} · ${item.name}`);
    pill.hidden = false;
    document.title = `${part} · H265 Compressor`;
  } else if (status.scanning) {
    const left = [...state.items.values()].filter((one) => one.state === 'new').length;
    fill(pill, el('span', { class: 'dot busy pulse' }), left ? t('Reading the library · {count} left', { count: number(left) }) : t('Looking for videos…'));
    pill.hidden = false;
    document.title = 'H265 Compressor';
  } else {
    pill.hidden = true;
    document.title = 'H265 Compressor';
  }
}

/* Library */

function compare(a, b) {
  if (state.sort === 'size') return b.size - a.size;
  if (state.sort === 'bitrate') return b.bitrate - a.bitrate;
  if (state.sort === 'saving') return (b.saving === null ? -1 : b.saving * b.size) - (a.saving === null ? -1 : a.saving * a.size);
  return 0;
}

function renderLibrary() {
  const all = state.order.map((id) => state.items.get(id));
  const words = state.search.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = (item) => {
    const where = item.path.toLowerCase();
    return words.every((word) => where.includes(word));
  };
  const found = words.length ? all.filter(matches) : all;
  const test = FILTERS.find(([key]) => key === state.filter)[2];
  const shown = found.filter(test);
  if (state.sort !== 'path') shown.sort(compare);
  state.shown = shown.map((item) => item.id);
  for (const id of [...state.picked]) {
    const item = state.items.get(id);
    if (!item || item.state !== 'ready') state.picked.delete(id);
  }

  const counts = FILTERS.map(([, , check]) => found.filter(check).length);
  once('filters', `${state.filter}|${counts}`, () => fill($('filters'), FILTERS.map(([key, label], index) => el('button', {
    class: `segment${state.filter === key ? ' is-on' : ''}`,
    onclick: () => { state.filter = key; $('rows').scrollTop = 0; draw(); },
  }, label, el('b', { text: number(counts[index]) })))));

  renderStats(all);
  renderChips();
  renderRows();

  const ready = shown.filter((item) => item.state === 'ready');
  const picked = [...state.picked].map((id) => state.items.get(id));
  const usable = state.status.usable;
  $('selection').textContent = picked.length
    ? plural(picked.length, '{count} file selected · {size}', '{count} files selected · {size}', { size: bytes(picked.reduce((sum, item) => sum + item.size, 0)) })
    : t('File');
  $('selection').classList.toggle('is-on', picked.length > 0);
  $('measure').disabled = !picked.length || !usable;
  $('compress').disabled = !picked.length || !usable;
  $('compress').textContent = picked.length ? t('Compress ({count})', { count: number(picked.length) }) : t('Compress');
  const every = $('check-all');
  every.disabled = !ready.length;
  every.checked = ready.length > 0 && ready.every((item) => state.picked.has(item.id));
  every.indeterminate = !every.checked && ready.some((item) => state.picked.has(item.id));
  $('scan').disabled = state.status.scanning || state.status.running || !state.folders.length;
  $('scan').textContent = state.status.scanning ? t('Scanning…') : t('Scan');

  const empty = $('empty');
  empty.hidden = shown.length > 0;
  if (!shown.length) {
    if (!state.folders.length) fill(empty, el('strong', { text: t('Choose where your videos are') }), t('Add one or more folders and press Scan. No file is touched until you ask.'));
    else if (!all.length && state.status.scanning) fill(empty, el('strong', { text: t('Looking for videos…') }));
    else if (!all.length) fill(empty, el('strong', { text: t('Nothing in the list yet') }), t('Press Scan to look for videos in the chosen folders.'));
    else fill(empty, el('strong', { text: t('Nothing matches') }), t('Try another filter or another search.'));
  }
}

function renderStats(all) {
  const sum = (list, value) => list.reduce((total, item) => total + value(item), 0);
  const open = all.filter((item) => ['ready', 'queued', 'working'].includes(item.state));
  const measured = open.filter((item) => item.saving !== null);
  const done = all.filter((item) => item.state === 'done');
  const tiles = [
    [t('Videos'), number(all.length), bytes(sum(all, (item) => item.size))],
    [t('Can be compressed'), number(open.length), open.length ? bytes(sum(open, (item) => item.size)) : t('Nothing pending')],
    [t('Expected saving'), measured.length ? bytes(sum(measured, (item) => item.size * item.saving)) : '—',
      measured.length ? plural(measured.length, 'in {count} measured file', 'in {count} measured files') : t('Use “Measure saving” to find out')],
    [t('Saved'), done.length ? bytes(sum(done, (item) => item.size - item.after)) : '—',
      done.length ? plural(done.length, 'in {count} file of this list', 'in {count} files of this list') : t('Nothing in this list yet')],
  ];
  fill($('stats'), tiles.map(([label, value, note]) => el('div', { class: 'stat' },
    el('div', { class: 'stat-label', text: label }),
    el('div', { class: 'stat-value', text: value }),
    el('div', { class: 'stat-note', text: note }))));
}

let chipsSign = null;
function renderChips() {
  const sign = JSON.stringify(state.folders);
  if (sign === chipsSign) return;
  chipsSign = sign;
  fill($('folder-chips'), state.folders.length
    ? state.folders.map((folder) => el('span', { class: 'chip', title: folder },
      el('span', { text: folder }),
      el('button', { 'aria-label': t('Remove {folder}', { folder }), text: '✕', onclick: () => { state.folders = state.folders.filter((one) => one !== folder); draw(); } })))
    : el('span', { class: 'chips-empty', text: t('No folder chosen') }));
}

function describe(item) {
  const live = state.status.live;
  switch (item.state) {
    case 'new': return ['off', t('Reading…'), true];
    case 'ready': {
      const note = item.note ? ` · ${item.note}` : '';
      return item.saving === null ? ['', `${t('Not measured')}${note}`, true]
        : ['', `${t('Expected saving {percent}', { percent: percent(item.saving) })} · ${quality(item)}${note}`, false];
    }
    case 'queued': return ['wait', t('In queue'), false];
    case 'working': return [`busy${state.status.paused ? '' : ' pulse'}`, live && live.id === item.id ? live.text : t('Starting…'), false];
    case 'done': return ['ok', `−${percent(item.saving)}${item.vmaf ? ` · VMAF ${number(item.vmaf, 1)}` : ''}${item.quality !== null ? ` · ${quality(item)}` : ''}`, false];
    case 'failed': return ['bad', item.text || t('It failed'), false];
    default: return ['off', item.text || t('Left as it is'), true];
  }
}

const rowCache = new Map();

function buildRow(item, picked) {
  const [dot, text, quiet] = describe(item);
  const live = state.status.live;
  const working = item.state === 'working' && live && live.id === item.id;
  const bar = working ? el('span', { class: 'bar thin' }, el('i')) : null;
  if (bar) bar.firstChild.style.width = `${Math.round(live.done * 100)}%`;
  const tags = [];
  if (item.codec) tags.push(el('span', { class: 'tag', text: CODECS[item.codec] || item.codec }));
  if (shape(item)) tags.push(el('span', { class: 'tag', text: shape(item) }));
  if (item.light) tags.push(el('span', { class: 'tag', text: item.light }));
  else if (item.depth >= 10) tags.push(el('span', { class: 'tag', text: `${item.depth} bit` }));
  const measured = item.tries && item.tries.length && (item.state === 'ready' || item.state === 'skip');
  const box = el('input', { type: 'checkbox', checked: picked, disabled: item.state !== 'ready', 'aria-label': t('Select {name}', { name: item.name }) });
  const row = el('div', { class: `row${picked ? ' is-picked' : ''}${item.state === 'skip' ? ' is-dim' : ''}` },
    el('label', { class: 'cell c-check' }, box),
    el('div', { class: 'cell c-name' },
      el('div', { class: 'name', text: item.name, title: item.path }),
      el('div', { class: 'folder', text: shortFolder(item.folder) })),
    el('div', { class: 'cell c-video' }, tags),
    el('div', { class: 'cell c-size', text: bytes(item.state === 'done' && item.after ? item.after : item.size) }),
    el('div', { class: 'cell c-rate', text: rate(item.bitrate) }),
    el('div', { class: 'cell c-state' },
      el('span', { class: `dot ${dot}` }), bar,
      el('span', { class: `state-text${quiet ? ' is-quiet' : ''}`, text, title: text }),
      measured ? el('button', { class: 'btn small tries-open', text: t('Trials'), title: t('See everything that was tried while measuring'), onclick: (event) => { event.stopPropagation(); openTries(item.id); } }) : null,
      el('button', { class: 'btn small ghost reveal', text: t('Show'), title: t('Show in File Explorer'), onclick: (event) => { event.stopPropagation(); ask('/api/reveal', { id: item.id }); } })));
  row.addEventListener('click', (event) => {
    if (item.state !== 'ready' || event.target.closest('button')) return;
    if (event.target !== box) event.preventDefault();
    pick(item.id, event.shiftKey);
  });
  return row;
}

function pick(id, range) {
  const turnOn = !state.picked.has(id);
  const from = range && state.anchor !== null ? state.shown.indexOf(state.anchor) : -1;
  const to = state.shown.indexOf(id);
  const ids = from >= 0 && to >= 0 ? state.shown.slice(Math.min(from, to), Math.max(from, to) + 1) : [id];
  for (const one of ids) {
    if (state.items.get(one).state !== 'ready') continue;
    if (turnOn) state.picked.add(one); else state.picked.delete(one);
  }
  state.anchor = id;
  draw();
}

function renderRows() {
  const box = $('rows');
  const spacer = $('spacer');
  const shown = state.shown;
  spacer.style.height = `${shown.length * ROW}px`;
  const first = Math.max(0, Math.floor(box.scrollTop / ROW) - 6);
  const last = Math.min(shown.length, Math.ceil((box.scrollTop + box.clientHeight) / ROW) + 6);
  const live = state.status.live;
  const wanted = new Set();
  for (let index = first; index < last; index += 1) {
    const item = state.items.get(shown[index]);
    const picked = state.picked.has(item.id);
    const sign = [item.state, item.text, item.saving, item.after, item.quality, item.path, item.codec, picked, item.tries ? item.tries.length : 0,
      item.state === 'working' && live ? `${live.text}${live.done}${state.status.paused}` : '', state.folders.length].join('|');
    let held = rowCache.get(item.id);
    if (!held || held.sign !== sign) {
      const node = buildRow(item, picked);
      if (held) held.node.replaceWith(node); else spacer.append(node);
      held = { node, sign };
      rowCache.set(item.id, held);
    }
    held.node.style.top = `${index * ROW}px`;
    wanted.add(item.id);
  }
  for (const [id, held] of rowCache) {
    if (!wanted.has(id)) { held.node.remove(); rowCache.delete(id); }
  }
}

async function enqueue(action) {
  const ids = state.shown.filter((id) => state.picked.has(id));
  if (!ids.length) return;
  if (action === 'compress' && state.settings.keep === 'delete'
    && !window.confirm(plural(ids.length, 'The original of {count} file will be deleted for good once it is done, without going through the Recycle Bin. Continue?', 'The originals of {count} files will be deleted for good as each one is done, without going through the Recycle Bin. Continue?'))) return;
  if (await ask('/api/enqueue', { ids, action })) {
    state.picked.clear();
    toast(action === 'measure'
      ? plural(ids.length, 'Measuring {count} file: nothing is changed', 'Measuring {count} files: nothing is changed')
      : plural(ids.length, '{count} file queued', '{count} files queued'));
    draw();
  }
}

/* Activity */

function renderActivity() {
  const status = state.status;
  const live = status.live;
  const item = liveItem();
  const card = $('live');
  if (live && item) {
    const now = STAGES.findIndex(([key]) => key === live.stage);
    once('live', `${item.id}|${now}|${status.paused}|${status.stopping}`, () => fill(card,
      el('div', { class: 'card-title', text: item.name }),
      el('div', { class: 'card-sub', text: `${shortFolder(item.folder)} · ${bytes(item.size)}` }),
      el('div', { class: 'steps' }, STAGES.map(([, label], index) => el('div', {
        class: `step${index === now ? ' is-on' : index < now ? ' is-done' : ''}`,
      }, el('span', { class: `dot ${index < now ? 'ok' : index === now ? `busy${status.paused ? '' : ' pulse'}` : ''}` }), label))),
      el('div', { class: 'bar' }, el('i', { id: 'live-bar' })),
      el('div', { class: 'bar-notes' }, el('span', { id: 'live-text' }), el('span', { id: 'live-left' })),
      el('div', { class: 'card-actions' },
        status.paused
          ? el('button', { class: 'btn primary', text: t('Resume'), onclick: () => control('resume') })
          : el('button', { class: 'btn', text: t('Pause'), onclick: () => control('pause') }),
        el('button', { class: 'btn', text: status.stopping ? t('Will stop after this one') : t('Stop after this one'), disabled: status.stopping, onclick: () => control('stop_after') }),
        el('button', { class: 'btn', text: t('Stop now'), title: t('Throws away the progress on this file; the original stays intact'), onclick: () => control('stop') })),
      el('div', { class: 'card-foot', text: t('You can close this window: the work goes on. Open the program again to see it or stop it.') })));
    const spent = Date.now() / 1000 - live.since;
    const left = live.done > 0.03 && !status.paused ? t('about {time} left in this stage', { time: clock(spent * (1 - live.done) / live.done) }) : '';
    $('live-bar').style.width = `${(live.done * 100).toFixed(1)}%`;
    $('live-text').textContent = status.paused ? t('Paused') : live.text;
    $('live-left').textContent = [percent(live.done), left].filter(Boolean).join(' · ');
  } else if (status.running) {
    once('live', 'starting', () => fill(card, el('div', { class: 'idle' }, el('strong', { text: t('Starting…') }))));
  } else {
    once('live', 'idle', () => fill(card, el('div', { class: 'idle' },
      el('strong', { text: t('Nothing running') }),
      t('Choose files in Library and press Compress or Measure saving.'))));
  }

  const waiting = (status.waiting || []).map((id) => state.items.get(id)).filter(Boolean);
  $('queue-title').textContent = waiting.length ? `· ${number(waiting.length)} · ${bytes(waiting.reduce((sum, one) => sum + one.size, 0))}` : '';
  once('queue', waiting.map((one) => one.id).join(), () => {
    const rows = waiting.slice(0, 150).map((one) => el('div', { class: 'item' },
      el('span', { class: 'dot wait' }),
      el('div', { class: 'item-main' },
        el('div', { class: 'item-name', text: one.name, title: one.path }),
        el('div', { class: 'item-sub', text: `${shortFolder(one.folder)} · ${bytes(one.size)}` })),
      el('button', { class: 'btn small', text: t('Remove'), onclick: () => ask('/api/dequeue', { ids: [one.id] }) })));
    if (waiting.length > 150) rows.push(el('div', { class: 'item' }, el('div', { class: 'item-sub', text: t('…and {count} more', { count: number(waiting.length - 150) }) })));
    if (waiting.length > 1) {
      rows.unshift(el('div', { class: 'item' }, el('div', { class: 'item-main item-sub', text: t('They are worked on in this order.') }),
        el('button', { class: 'btn small', text: t('Empty the queue'), onclick: () => ask('/api/dequeue', { ids: waiting.map((one) => one.id) }) })));
    }
    list($('queue'), rows, t('Nothing is waiting.'));
  });

  const finished = state.finished.map((id) => state.items.get(id)).filter(Boolean);
  once('finished', finished.map((one) => `${one.id}${one.state}${one.saving}${one.text}`).join(), () => list($('finished'), finished.map((one) => {
    const [dot, text] = describe(one);
    return el('div', { class: 'item' },
      el('span', { class: `dot ${dot}` }),
      el('div', { class: 'item-main' },
        el('div', { class: 'item-name', text: one.name, title: one.path }),
        el('div', { class: 'item-sub', text, title: text })),
      one.state === 'done' ? el('div', { class: 'item-side', text: `${bytes(one.size)} → ${bytes(one.after)}` }) : null);
  }), t('What finishes will show up here.')));
}

// A list of the page, or a line saying there is nothing in it.
function list(box, rows, nothing) {
  fill(box, rows);
  box.hidden = !rows.length;
  const next = box.nextElementSibling;
  if (next && next.classList.contains('nothing')) next.remove();
  if (!rows.length) box.after(el('div', { class: 'nothing', text: nothing }));
}

async function control(what) {
  if (what === 'stop' && !window.confirm(t('The progress on this file is thrown away and the queue is emptied. The originals stay intact. Stop?'))) return;
  await ask('/api/control', { do: what });
}

/* History */

async function loadHistory() {
  try {
    state.history = await api('/api/history');
  } catch (error) {
    return;
  }
  if (state.view === 'history') renderHistory();
}

function renderHistory() {
  const kept = state.history.filter((entry) => !entry.undone);
  const before = kept.reduce((sum, entry) => sum + entry.before, 0);
  const after = kept.reduce((sum, entry) => sum + entry.after, 0);
  const tiles = [
    [t('Files compressed'), number(kept.length), kept.length ? t('from {before} to {after}', { before: bytes(before), after: bytes(after) }) : t('None yet')],
    [t('Space saved'), kept.length ? bytes(before - after) : '—', kept.length ? t('in total') : ''],
    [t('Average reduction'), kept.length && before ? percent(1 - after / before) : '—', kept.length ? t('of the original size') : ''],
  ];
  fill($('history-stats'), tiles.map(([label, value, note]) => el('div', { class: 'stat' },
    el('div', { class: 'stat-label', text: label }),
    el('div', { class: 'stat-value', text: value }),
    el('div', { class: 'stat-note', text: note || ' ' }))));

  const list = $('history');
  let none = list.nextElementSibling;
  if (none && none.classList.contains('nothing')) none.remove();
  list.hidden = !state.history.length;
  if (!state.history.length) {
    list.after(el('div', { class: 'nothing', text: t('Every compressed file is noted here, with what was saved and how to undo it.') }));
    return;
  }
  const newest = [...state.history].sort((a, b) => b.id - a.id);
  fill(list, newest.map((entry) => {
    const name = entry.final.slice(entry.final.lastIndexOf('\\') + 1);
    const when = new Date(entry.time * 1000).toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' });
    const facts = [when, `${entry.encoder} · ${entry.encoder.startsWith('nvenc') ? 'CQ' : 'CRF'} ${number(entry.quality, entry.quality % 1 ? 1 : 0)}`];
    if (entry.vmaf) facts.push(`VMAF ${number(entry.vmaf, 1)}${entry.low ? ` ${t('(worst 1%: {score})', { score: number(entry.low, 1) })}` : ''}`);
    if (entry.seconds) facts.push(t('took {time}', { time: clock(entry.seconds) }));
    // Written when the film was done, in the language of that day.
    if (entry.note) facts.push(entry.note);
    return el('div', { class: `item${entry.undone ? ' is-undone' : ''}` },
      el('span', { class: `dot ${entry.undone ? 'off' : 'ok'}` }),
      el('div', { class: 'item-main' },
        el('div', { class: 'item-name', text: name, title: entry.final }),
        el('div', { class: 'item-sub', text: facts.join(' · '), title: facts.join(' · ') })),
      el('div', { class: 'item-side' },
        el('div', { text: `${bytes(entry.before)} → ${bytes(entry.after)}` }),
        el('div', { class: 'muted', text: `−${percent(1 - entry.after / entry.before)}` })),
      entry.undone ? el('span', { class: 'tag', text: t('Undone') })
        : el('button', {
          class: 'btn small', text: t('Undo'), disabled: !entry.can_undo,
          title: entry.can_undo ? t('Puts the original back and removes the compressed file') : t('The original is no longer where it was left (Recycle Bin or deleted)'),
          onclick: () => undo(entry),
        }));
  }));
}

async function undo(entry) {
  if (!window.confirm(t('The original is put back in its place and the compressed file goes to the Recycle Bin. Undo?'))) return;
  const done = await ask('/api/undo', { number: entry.id });
  if (done) {
    toast(done.note || t('Original restored'));
    loadHistory();
  }
}

/* Settings */

function option(name, value, title, help, off) {
  const on = state.settings[name] === value;
  return el('label', { class: `option${on ? ' is-on' : ''}${off ? ' is-off' : ''}` },
    el('input', { type: 'radio', name, checked: on, disabled: off, onchange: () => save({ [name]: value }) }),
    el('div', null, el('div', { class: 'option-title', text: title }), el('div', { class: 'option-help', text: help })));
}

function toggle(name, title, help) {
  return el('label', { class: 'toggle' },
    el('input', { type: 'checkbox', checked: state.settings[name], onchange: (event) => save({ [name]: event.target.checked }) }),
    el('div', null, el('div', { class: 'option-title', text: title }), el('div', { class: 'option-help', text: help })));
}

function choice(name, values) {
  return el('select', { class: 'input', onchange: (event) => save({ [name]: event.target.value }) },
    values.map(([value, label]) => el('option', { value, text: label, selected: state.settings[name] === value })));
}

function field(title, help, ...content) {
  return el('div', { class: 'field' }, el('div', { class: 'field-title', text: title }), el('div', { class: 'field-help', text: help }), ...content);
}

function renderSettings() {
  const settings = state.settings;
  const tools = state.status ? state.status.tools : null;
  if (!settings) return;
  const yes = (works, text) => [el('span', { class: `dot ${works ? 'ok' : 'off'}` }), text];
  const folder = el('input', { class: 'input long mono', type: 'text', value: settings.backup_folder, placeholder: t('Folder for the originals'), spellcheck: false,
    onchange: (event) => save({ backup_folder: event.target.value }) });
  fill($('settings'),
    field(t('How to compress'), t('The processor makes much smaller files at the same quality; the graphics card is several times faster.'),
      el('div', { class: 'options cols-2' },
        option('mode', 'cpu', t('Maximum saving · processor'), t('10-bit x265. In tests, half the size of the graphics card at the same quality. Slow: 15–30 fps at 1080p.')),
        option('mode', 'gpu', t('Fast · graphics card'), tools && !tools.nvenc ? t('Not available: this computer or this ffmpeg has no NVENC.') : t('10-bit NVENC HEVC. About 5 times faster, bigger files at the same quality.'), tools && !tools.nvenc)),
      el('div', { class: 'inline' },
        el('label', { class: 'pair' }, t('Processor effort'),
          choice('cpu_preset', [['fast', t('fast · faster, less saving')], ['medium', 'medium'], ['slow', t('slow · recommended')], ['slower', t('slower · a little more saving, much slower')]])),
        el('label', { class: 'pair' }, t('Graphics card effort'),
          choice('gpu_preset', [['p5', 'p5'], ['p6', 'p6'], ['p7', t('p7 · recommended')]])))),
    field(t('How much quality to keep'), t('Before encoding, pieces of each film are tried to find the smallest setting that still meets this score (VMAF). Then the whole film is checked; if it falls short, it is tried again or discarded.'),
      el('div', { class: 'options cols-3' },
        option('level', 'max', t('Maximum'), t('VMAF 96. For watching on a big screen up close. Saves less.')),
        option('level', 'transparent', t('Transparent'), t('VMAF 95. Cannot be told from the original in normal viewing. Recommended.')),
        option('level', 'saving', t('Saving'), t('VMAF 93. Differences only when comparing frame by frame.')))),
    field(t('Minimum saving'), t('If measuring a film says it would save less than this, it is left as it is: encoding it again is not worth it.'),
      el('div', { class: 'inline' },
        el('input', { class: 'input short', type: 'number', min: 0, max: 90, step: 5, value: settings.min_saving,
          onchange: (event) => save({ min_saving: Number(event.target.value) }) }),
        el('label', { text: t('% of the file size') }))),
    field(t('What to do with the original'), t('The new file only takes the place of the original after its tracks, chapters, frames and quality are checked.'),
      el('div', { class: 'options' },
        option('keep', 'trash', t('Send it to the Recycle Bin'), t('It can be recovered from the Windows Recycle Bin until you empty it.')),
        option('keep', 'keep', t('Leave it alongside'), t('It stays as “name.original.mkv” next to the new one. No space is saved until you delete it, but it can be undone with one click.')),
        option('keep', 'folder', t('Move it to a folder'), settings.backup_folder ? t('To {folder}. It can be undone with one click from History.', { folder: settings.backup_folder }) : t('Choose the folder below first.'), !settings.backup_folder),
        option('keep', 'delete', t('Delete it for good'), t('No Recycle Bin and no way back. Only once you trust the results.'))),
      el('div', { class: 'inline' }, folder,
        el('button', { class: 'btn', text: t('Choose…'), onclick: () => openDialog(settings.backup_folder, (path) => save({ backup_folder: path })) }))),
    field(t('Which files to leave as they are'), t('Never touched: what this program already compressed, what already went through x265 or NVENC, Dolby Vision, HDR10+, interlaced video and AV1.'),
      toggle('skip_source_hevc', t('Skip those that are already HEVC'), t('Recommended. If you turn it off, HEVC files that came that way from the source are measured, and only those that shrink enough are compressed.')),
      toggle('skip_hdr', t('Skip HDR10 and HLG'), t('Recommended: HDR10 metadata is kept and checked, but the quality score (VMAF) is not designed for HDR.')),
      toggle('low_priority', t('Work at low priority'), t('The computer stays responsive and Jellyfin does not suffer while encoding.'))),
    field(t('Language'), t('The language of the program. The page reloads to show it.'),
      el('div', { class: 'inline' },
        // Each language is named in its own words, whichever is chosen.
        choice('language', [['en', 'English'], ['es', 'Español']]))),
    field(t('Tools'), t('ffmpeg and ffprobe are looked for in an “ffmpeg” folder next to the program, then on the Windows PATH.'),
      el('dl', { class: 'facts' },
        el('dt', { text: 'ffmpeg' }), el('dd', null, tools && tools.ffmpeg ? el('span', { class: 'mono', text: `${tools.version} · ${tools.ffmpeg}` }) : t('Not found')),
        el('dt', { text: 'x265' }), el('dd', null, yes(tools && tools.x265, tools && tools.x265 ? t('Available') : t('libx265 is missing'))),
        el('dt', { text: 'NVENC' }), el('dd', null, yes(tools && tools.nvenc, tools && tools.nvenc ? t('Available') : t('Not available'))),
        el('dt', { text: 'VMAF' }), el('dd', null, yes(tools && tools.vmaf, tools && tools.vmaf ? t('Available') : t('libvmaf is missing'))))));
}

async function save(changes) {
  const told = await ask('/api/settings', changes);
  if (told) state.settings = told;
  // Every word of the page changes at once: it is loaded again in the new language.
  if (told && told.language && told.language !== LANG) {
    sessionStorage.setItem('view', state.view);  // come back to the same tab
    window.location.reload();
    return;
  }
  renderSettings();
  draw();
}

/* Choosing a folder */

let dialogDone = null;
let dialogPath = '';

async function openDialog(start, done) {
  dialogDone = done;
  $('overlay').hidden = false;
  await browse(start || '');
  $('dialog-input').focus();
}

function closeDialog() {
  $('overlay').hidden = true;
  dialogDone = null;
}

async function browse(path) {
  let told;
  try {
    told = await api(`/api/browse?path=${encodeURIComponent(path)}`);
  } catch (error) {
    $('dialog-note').textContent = error.message;
    if (path && !$('dialog-list').children.length) await browse('');
    return;
  }
  dialogPath = told.path;
  $('dialog-note').textContent = '';
  $('dialog-input').value = told.path;
  $('dialog-up').disabled = told.parent === null;
  $('dialog-up').onclick = () => browse(told.parent || '');
  $('dialog-choose').disabled = !told.path;
  fill($('dialog-list'), told.folders.length
    ? told.folders.map((folder) => el('button', { class: 'dialog-row', text: folder.name, onclick: () => browse(folder.path) }))
    : el('div', { class: 'nothing', text: t('There are no folders inside this one.') }));
  $('dialog-list').scrollTop = 0;
}

/* What measuring tried */

const LEVELS = { max: t('Maximum'), transparent: t('Transparent'), saving: t('Saving') };

function openTries(id) {
  const item = state.items.get(id);
  if (!item || !item.tries || !item.tries.length) return;
  const [, preset] = (item.by || '').split('/');
  const who = byCard(item) ? `${t('Graphics card')} · NVENC ${preset || ''}` : `CPU · x265 ${preset || ''}`;
  $('tries-title').textContent = item.name;
  $('tries-title').title = item.path;
  $('tries-sub').textContent = t('{who} · level {level} · original of {size}', { who: who.trim(), level: LEVELS[state.settings.level] || state.settings.level, size: bytes(item.size) });
  const rows = item.tries.map((one) => {
    const passes = one.margin >= 0;
    const chosen = one.quality === item.quality;
    const margin = `${passes ? '+' : '−'}${number(Math.abs(one.margin), Math.abs(one.margin) < 0.1 ? 2 : 1)}`;
    return el('tr', { class: `${chosen ? 'is-chosen' : ''}${passes ? '' : ' is-short'}` },
      el('td', null, dial(item, one.quality), chosen ? el('span', { class: 'tag', text: t('Chosen') }) : null),
      el('td', null, el('span', { class: 'tries-mark' }, el('span', { class: `dot ${passes ? 'ok' : 'bad'}` }), `${margin} · ${passes ? t('passes') : t('falls short')}`)),
      el('td', { text: percent(one.saving) }),
      el('td', { text: bytes(item.size * (1 - one.saving)) }));
  });
  const facts = item.quality === null
    ? item.text
    : t('With {setting}, the samples score VMAF {mean} on average and {low} in the worst 1% of frames.', { setting: quality(item), mean: number(item.vmaf, 1), low: number(item.low, 1) });
  fill($('tries-body'),
    el('table', { class: 'tries-table' },
      el('thead', null, el('tr', null,
        el('th', { text: t('Setting') }), el('th', { text: t('Margin') }), el('th', { text: t('Saving') }), el('th', { text: t('Would end up at') }))),
      el('tbody', null, rows)),
    facts ? el('div', { class: 'tries-facts', text: facts }) : null);
  $('tries-overlay').hidden = false;
  $('tries-done').focus();
}

function closeTries() {
  $('tries-overlay').hidden = true;
}

/* Starting */

function show(view) {
  state.view = view;
  document.querySelectorAll('.tab').forEach((tab) => tab.classList.toggle('is-on', tab.dataset.view === view));
  document.querySelectorAll('.view').forEach((section) => section.classList.toggle('is-on', section.id === `view-${view}`));
  if (view === 'history') { renderHistory(); loadHistory(); }
  if (view === 'settings') renderSettings();
  draw();
}

function wire() {
  document.querySelectorAll('.tab').forEach((tab) => tab.addEventListener('click', () => show(tab.dataset.view)));
  $('now').addEventListener('click', () => show(state.status && state.status.running ? 'activity' : 'library'));
  $('banner-action').addEventListener('click', () => ask('/api/fetch-ffmpeg', {}));
  $('search').addEventListener('input', (event) => { state.search = event.target.value; $('rows').scrollTop = 0; draw(); });
  $('sort').addEventListener('change', (event) => { state.sort = event.target.value; $('rows').scrollTop = 0; draw(); });
  $('rows').addEventListener('scroll', () => requestAnimationFrame(() => { if (state.status && state.view === 'library') renderRows(); }));
  window.addEventListener('resize', draw);
  document.addEventListener('visibilitychange', () => { drawing = false; draw(); });
  $('check-all').addEventListener('change', (event) => {
    for (const id of state.shown) {
      if (state.items.get(id).state !== 'ready') continue;
      if (event.target.checked) state.picked.add(id); else state.picked.delete(id);
    }
    draw();
  });
  $('measure').addEventListener('click', () => enqueue('measure'));
  $('compress').addEventListener('click', () => enqueue('compress'));
  $('add-folder').addEventListener('click', () => openDialog(state.folders.length ? state.folders[state.folders.length - 1] : '', (path) => {
    if (!state.folders.some((one) => one.toLowerCase() === path.toLowerCase())) state.folders = [...state.folders, path];
    draw();
  }));
  $('scan').addEventListener('click', () => ask('/api/scan', { folders: state.folders, recursive: $('recursive').checked }));
  $('dialog-close').addEventListener('click', closeDialog);
  $('dialog-cancel').addEventListener('click', closeDialog);
  $('dialog-go').addEventListener('click', () => browse($('dialog-input').value.trim()));
  $('dialog-input').addEventListener('keydown', (event) => { if (event.key === 'Enter') browse($('dialog-input').value.trim()); });
  $('dialog-choose').addEventListener('click', () => {
    const done = dialogDone;
    const path = dialogPath;
    closeDialog();
    if (done && path) done(path);
  });
  $('overlay').addEventListener('mousedown', (event) => { if (event.target === $('overlay')) closeDialog(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !$('overlay').hidden) closeDialog(); });
  $('tries-close').addEventListener('click', closeTries);
  $('tries-done').addEventListener('click', closeTries);
  $('tries-overlay').addEventListener('mousedown', (event) => { if (event.target === $('tries-overlay')) closeTries(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !$('tries-overlay').hidden) closeTries(); });
  $('quit').addEventListener('click', quit);
}

async function quit() {
  const busy = state.status && state.status.running;
  if (busy && !window.confirm(t('Work is in progress. If you quit, it stops and the progress on the current file is thrown away (the original stays intact). Quit?'))) return;
  if (!busy && !window.confirm(t('Close H265 Compressor?'))) return;
  try { await api('/api/quit', {}); } catch (error) { /* it may already be gone */ }
  state.closed = true;
  document.title = 'H265 Compressor';
  fill(document.body, el('div', { class: 'closed' }, el('strong', { text: t('H265 Compressor has closed') }), t('You can close this window now.')));
  window.close();
}

async function start() {
  wire();
  try {
    state.settings = await api('/api/settings');
    state.folders = [...state.settings.folders];
    $('recursive').checked = state.settings.recursive;
    const told = await api('/api/changes');
    const fresh = told.generation === 0 && !told.items.length;
    apply(told);
    render();
    const back = sessionStorage.getItem('view');
    if (back) {
      sessionStorage.removeItem('view');
      show(back);
    }
    if (fresh && state.folders.length && told.status.usable) await ask('/api/scan', { folders: state.folders, recursive: state.settings.recursive });
  } catch (error) {
    if (error.status === 403 && renew()) return;
    state.offline = 3;
    renderBanner();
  }
  watch();
  setInterval(() => { if (state.view === 'activity' && state.status && state.status.live) renderActivity(); }, 1000);
}

start();
