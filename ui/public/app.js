// IndusOpticAI UI: Live, Models & pipelines, History, System. No libraries, works offline.
'use strict';
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

let tab = 'stream', selectedFile = null, uploadedFile = null, state = { status: 'idle' }, signalTimer = null;
let pipes = { pipelines: [], active: null, valid: true, errors: [] };
const STATUS_TEXT = { idle: 'Idle', starting: 'Starting…', running: 'Running', finished: 'Finished', stopped: 'Stopped', error: 'Error', reconnecting: 'Reconnecting…' };
const OUTPUT = { // what happened to a result's RS232 signal
  pending: ['dim', 'sending…', 'Waiting for the RS232 adapter to switch the lamp'],
  sent: ['ok', 'sent', 'The lamp was switched on time'],
  late: ['warn', 'late', 'Sent after the adapter came back (re-sent)'],
  cut: ['warn', 'cut short', 'The adapter dropped while the lamp was on'],
  lost: ['bad', 'LOST', 'The adapter was gone: the line was NOT signalled'],
  expired: ['bad', 'EXPIRED', 'Too late to signal (the unit had already passed): NOT signalled'],
  stopped: ['bad', 'not sent', 'The run was stopped before the signal was sent'],
  unconfirmed: ['warn', 'unconfirmed', 'The counter ended before the adapter confirmed it'],
  off: ['dim', 'off', 'RS232 signals were off for this run'],
};
const MAX_ROWS = 200;
let totals = { bags: 0, ok: 0, reject: 0, packets: 0, outputs: {} };
const activePipe = () => pipes.pipelines.find((p) => p.id === pipes.active) || null;
const runUnit = () => (state.pipeline && state.pipeline.unit) || (activePipe() && activePipe().unit) || 'bag';
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const isActive = (s) => ['running', 'starting', 'reconnecting'].includes(s);

// ================================================================ pages (hash routing)
const PAGES = ['live', 'pipelines', 'history', 'system'];
let page = null, sysTimer = null;
function route() {
  const want = (location.hash.replace(/^#\/?/, '') || 'live').split('/')[0];
  page = PAGES.includes(want) ? want : 'live';
  document.querySelectorAll('main.page').forEach((m) => { m.hidden = m.dataset.page !== page; });
  document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.page === page));
  clearInterval(sysTimer);
  if (page === 'history') loadRuns();
  if (page === 'system') { loadSystem(); sysTimer = setInterval(loadSystem, 5000); }
  if (page === 'pipelines') renderPipelines();
  if (page === 'live') { if (isActive(state.status)) reloadVideo(); } else $('video').removeAttribute('src'); // video only on Live
}
window.addEventListener('hashchange', route);

// ================================================================ LIVE: source tabs
document.querySelectorAll('.tabs button').forEach((b) => b.onclick = () => {
  tab = b.dataset.tab;
  document.querySelectorAll('.tabs button').forEach((x) => x.classList.toggle('active', x === b));
  document.querySelectorAll('.panel').forEach((p) => p.classList.toggle('active', p.dataset.panel === tab));
  if (tab === 'file') loadFiles();
  localStorage.setItem('tab', tab);
});
try { $('streamUrl').value = localStorage.getItem('streamUrl') || ''; } catch (e) {}

const drop = $('drop'), fileInput = $('fileInput');
drop.onclick = () => fileInput.click();
fileInput.onchange = () => fileInput.files[0] && upload(fileInput.files[0]);
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('over'); e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]); };

const mb = (n) => (n / 1048576).toFixed(n < 10485760 ? 1 : 0) + ' MB';
const gb = (n) => (n / 1073741824).toFixed(1) + ' GB';

function upload(file) {
  const bar = $('progress'), info = $('uploadInfo');
  bar.style.display = 'block'; bar.firstElementChild.style.width = '0';
  info.textContent = `Uploading ${file.name} (${mb(file.size)})…`;
  const xhr = new XMLHttpRequest();
  xhr.open('PUT', '/api/upload?name=' + encodeURIComponent(file.name));
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.firstElementChild.style.width = (100 * e.loaded / e.total) + '%'; };
  xhr.onload = () => {
    let res = {};
    try { res = JSON.parse(xhr.responseText || '{}'); } catch (e) {}
    if (xhr.status !== 200) { info.textContent = 'Upload failed: ' + (res.error || xhr.status); return; }
    selectedFile = uploadedFile = res.name;
    info.textContent = `Uploaded ${res.name} (${mb(res.size)}). Press Start to count it.`;
    loadFiles();
  };
  xhr.onerror = () => { info.textContent = 'Upload failed: connection lost'; };
  xhr.send(file);
}

async function loadFiles() {
  const { files, sample, sampleNote } = await (await fetch('/api/files')).json();
  $('sampleNote').textContent = sample ? (sampleNote || 'The pipeline\'s sample video.') : 'This pipeline has no sample video here.';
  const box = $('files');
  if (!files.length) { box.innerHTML = '<div class="hint pad">No uploaded videos yet.</div>'; return; }
  if (!selectedFile || !files.some((f) => f.name === selectedFile)) selectedFile = files[0].name;
  box.innerHTML = '';
  for (const f of files) {
    const l = el('label'), r = el('input');
    r.type = 'radio'; r.name = 'file'; r.checked = f.name === selectedFile;
    r.onchange = () => { selectedFile = f.name; };
    const m = el('span', 'meta', `${mb(f.size)} · ${new Date(f.mtime).toLocaleString()}`);
    l.append(r, el('span', null, f.name), m); box.append(l);
  }
}

// ================================================================ LIVE: start / stop
function sourceFromTab() {
  if (tab === 'upload') return { kind: 'file', value: uploadedFile };
  if (tab === 'file') return { kind: 'file', value: selectedFile };
  if (tab === 'stream') return { kind: 'stream', value: $('streamUrl').value };
  return { kind: 'sample' };
}

function beltArea() { // both empty = whole width; remembered per pipeline in this browser
  const l = $('beltL').value.trim(), r = $('beltR').value.trim();
  if (pipes.active) localStorage.setItem('belt:' + pipes.active, JSON.stringify([l, r]));
  if (!l && !r) return null;
  return [l ? Number(l) : 0, r ? Number(r) : 100];
}

$('start').onclick = async () => {
  $('msg').textContent = '';
  const belt = $('beltOpt').hidden ? null : beltArea();
  if (belt && !(belt[0] >= 0 && belt[1] <= 100 && belt[0] < belt[1])) { $('msg').textContent = 'Belt area: the left edge must be smaller than the right, both 0-100.'; return; }
  const src = sourceFromTab();
  if (src.kind === 'file' && !src.value) { $('msg').textContent = tab === 'upload' ? 'Upload a video first.' : 'Choose a video first.'; return; }
  if (src.kind === 'stream') localStorage.setItem('streamUrl', src.value.trim());
  if (pipes.active) localStorage.setItem('expected:' + pipes.active, $('expected').value);
  $('start').disabled = true;
  const res = await fetch('/api/start', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...src, pipeline: pipes.active, expected: $('expected').value, realtime: $('realtime').checked,
                           pulses: $('pulses').checked, belt }) });
  const body = await res.json();
  if (!res.ok) { $('msg').textContent = body.error || 'Could not start'; $('start').disabled = false; return; }
  reloadVideo();
};
$('stop').onclick = async () => { $('stop').disabled = true; await fetch('/api/stop', { method: 'POST' }); };

// The video is only fetched while the Live page is visible: the counter draws it only while someone watches.
function reloadVideo() { if (!document.hidden && page === 'live') $('video').src = '/stream.mjpg?t=' + Date.now(); }
$('video').onload = () => { $('video').hidden = false; $('empty').style.display = 'none'; };
document.addEventListener('visibilitychange', () => {
  if (document.hidden) $('video').removeAttribute('src');
  else if (isActive(state.status)) reloadVideo();
});

// the Live page's settings follow the active pipeline (unit names, options, defaults)
function applyPipelineToLive() {
  const p = activePipe();
  $('chip').textContent = p ? `${p.model.name} · ${p.name}` : 'No model available';
  $('chip').className = 'chip' + (p && p.available ? '' : ' bad');
  const box = $('pipeBox');
  box.innerHTML = '';
  if (!p) { box.textContent = 'No pipeline can run here. Open Models & pipelines to see why.'; return; }
  const left = el('div');
  left.append(el('b', null, p.model.name), el('div', 'meta', `${p.name} · counts per ${p.unit} · ${p.model.detail || ''}`));
  box.append(left);
  if (!p.available) box.append(el('span', 'pill bad', 'not available'));
  const unit = p.unit;
  $('expectedLabel').textContent = `Packets per ${unit}`;
  const saved = localStorage.getItem('expected:' + p.id);
  if (!isActive(state.status)) $('expected').value = saved || p.expected;
  $('beltOpt').hidden = !p.options.includes('belt');
  try { const [l, r] = JSON.parse(localStorage.getItem('belt:' + p.id) || '["",""]'); $('beltL').value = l; $('beltR').value = r; } catch (e) {}
  $('pulsesOpt').hidden = !p.rs232;
  const sampleBtn = document.querySelector('.tabs button[data-tab=sample]');
  sampleBtn.hidden = !p.sample;
  if (!p.sample && tab === 'sample') document.querySelector('.tabs button[data-tab=stream]').click();
  if (!isActive(state.status)) labelUnits(unit);
  loadFiles();
}

function labelUnits(unit) {
  $('unitsLabel').textContent = unit + 's';
  $('unitCol').textContent = cap(unit);
  $('tableTitle').textContent = cap(unit) + 's';
}

// ================================================================ LIVE: results
function resetResults(t) {
  $('bags').innerHTML = '';
  totals = { bags: 0, ok: 0, reject: 0, packets: 0, outputs: {}, ...(t || {}) };
  totals.outputs = { ...(totals.outputs || {}) };
  showTotals();
  setSignal(null);
}

function showTotals() {
  $('nBags').textContent = totals.bags; $('nOk').textContent = totals.ok; $('nBad').textContent = totals.reject;
  $('nPackets').textContent = (totals.packets || 0).toLocaleString();
  $('bagNote').textContent = totals.bags > MAX_ROWS ? `· newest ${MAX_ROWS}` : '';
  const o = totals.outputs || {}, keys = Object.keys(o).filter((k) => o[k] && k !== 'off');
  const line = $('outLine');
  line.hidden = !keys.length;
  line.innerHTML = '';
  if (keys.length) {
    line.append('RS232 output: ');
    keys.forEach((k, i) => {
      const b = el('b', ['lost', 'expired', 'stopped'].includes(k) ? 'bad' : null, `${(OUTPUT[k] || [0, k])[1]} ${o[k]}`);
      line.append(b, i < keys.length - 1 ? ' · ' : '');
    });
  }
}

const isOk = (b) => b.pulse === 'ok';

function outputBadge(out) {
  const [cls, text, title] = OUTPUT[out] || ['dim', out || '–', ''];
  const s = el('span', 'badge ' + cls, text); s.title = title; return s;
}

function addBag(b, fresh) {
  const tr = el('tr', fresh ? 'row-new' : null);
  tr.dataset.id = b.bag_id;
  const clock = b.datetime ? b.datetime.slice(11) : fmtTime(b.time_s);
  const res = el('span', 'badge ' + (isOk(b) ? 'ok' : 'bad'), b.status);
  if (b.unseen) res.title = 'never fully in view';
  const cells = [b.bag_id, clock, b.packet_count, res, b.frames_counted, isOk(b) ? 'Green' : 'Red', outputBadge(b.output || 'off')];
  cells.forEach((c) => { const td = el('td'); if (c instanceof Node) td.append(c); else td.textContent = c; tr.append(td); });
  const body = $('bags');
  body.prepend(tr);
  while (body.rows.length > MAX_ROWS) body.deleteRow(-1);
  if (fresh) {
    totals.bags++; totals[isOk(b) ? 'ok' : 'reject']++; totals.packets = (totals.packets || 0) + (b.packet_count || 0);
    const o = b.output || 'off'; totals.outputs[o] = (totals.outputs[o] || 0) + 1;
    showTotals();
    setSignal(b);
  }
}

function setOutput(ev) {
  const tr = $('bags').querySelector(`tr[data-id="${ev.bag_id}"]`);
  if (tr) {
    const td = tr.lastElementChild, before = td.textContent;
    const prev = Object.keys(OUTPUT).find((k) => OUTPUT[k][1] === before) || 'pending';
    td.innerHTML = ''; td.append(outputBadge(ev.output));
    if (ev.output_ms != null && ev.output_ms !== '') td.title = `switched ${ev.output_ms} ms after the decision`;
    totals.outputs[prev] = Math.max(0, (totals.outputs[prev] || 0) - 1);
  }
  totals.outputs[ev.output] = (totals.outputs[ev.output] || 0) + 1;
  showTotals();
}

function setSignal(b) {
  const s = $('signal');
  clearTimeout(signalTimer);
  if (!b) { s.className = 'signal'; s.textContent = 'Waiting for a result'; return; }
  s.className = 'signal ' + (isOk(b) ? 'ok' : 'bad');
  s.textContent = `${cap(runUnit())} ${b.bag_id}: ${b.packet_count} · ${isOk(b) ? 'OK' : b.status}`;
  signalTimer = setTimeout(() => { s.className = 'signal'; }, isOk(b) ? 1500 : 3000);
}

function fmtTime(s) { const m = Math.floor(s / 60); return `${m}:${(s % 60).toFixed(1).padStart(4, '0')}`; }

function applyState(st) {
  state = st;
  const status = st.status || 'idle';
  if (st.app) {
    $('testBadge').hidden = !st.app.testMode;
    if (st.app.title) document.title = st.app.title;
    $('subtitle').textContent = st.app.title || `Packet counting · ${st.app.host === 'board' ? 'RK3566' : 'PC'}`;
  }
  $('pill').className = 'pill ' + status;
  $('pill').textContent = STATUS_TEXT[status] || status;
  $('srcLabel').textContent = st.label ? `${st.pipeline ? st.pipeline.name + ' · ' : ''}${st.label}` : '';
  const active = isActive(status);
  $('start').disabled = active || !(activePipe() && activePipe().available);
  $('stop').disabled = !active;
  $('csv').hidden = !st.csv;
  $('runlog').hidden = !st.logFile;
  $('msg').className = 'msg' + (status === 'reconnecting' ? ' warn' : '');
  if ((status === 'error' || status === 'reconnecting') && st.error) $('msg').textContent = st.error;
  if (status === 'running' || (status === 'finished' && st.summary)) $('msg').textContent = '';
  if (status !== 'running') $('lag').textContent = '';
  if (st.pipeline) labelUnits(st.pipeline.unit);
}

// ================================================================ MODELS & PIPELINES
function renderPipelines() {
  const box = $('pipeCards');
  box.innerHTML = '';
  const here = pipes.pipelines.filter((p) => !pipes.host || p.hosts.includes(pipes.host)); // others cannot run here
  const elsewhere = pipes.pipelines.filter((p) => !here.includes(p));
  for (const p of here) {
    const on = p.id === pipes.active;
    const c = el('section', 'card pcard' + (on ? ' active' : '') + (p.available ? '' : ' off'));
    const top = el('div', 'ptop');
    const t = el('div');
    t.append(el('div', 'model', p.model.name), el('div', 'detail', p.model.detail || ''));
    top.append(t, on ? el('span', 'pill ok', 'In use') : p.available ? el('span', 'pill', 'Ready') : el('span', 'pill bad', 'Not available'));
    const flow = el('div', 'flow');
    flow.append(el('span', null, p.model.name), el('span', 'arrow', '→'), el('span', null, p.name));
    const facts = el('dl', 'facts');
    const add = (k, v) => { facts.append(el('dt', null, k), el('dd', null, v)); };
    add('Counts', `packets per ${p.unit} (${p.mode})`);
    add('Default', `${p.expected} packets per ${p.unit}`);
    add('RS232 lamps', p.rs232 ? 'yes, one signal per ' + p.unit : 'no');
    add('Runs on', p.hosts.map((h) => (h === 'board' ? 'RK3566 board (NPU)' : 'PC / laptop')).join(', '));
    if (p.model.file) add('Model file', p.model.file);
    add('Sample video', p.sample ? (p.sampleNote || 'yes') : 'none here');
    c.append(top, flow, el('p', null, p.description), facts);
    if (!p.available) {
      const ul = el('ul', 'problems');
      p.problems.forEach((w) => ul.append(el('li', null, w)));
      c.append(ul);
    }
    const btn = el('button', 'btn' + (on ? '' : ' primary'));
    btn.disabled = on || !p.available;
    btn.textContent = on ? 'In use' : isActive(state.status) ? 'Use this model (restarts the run)' : 'Use this model';
    btn.onclick = () => choosePipeline(p, btn);
    c.append(btn);
    box.append(c);
  }
  const host = pipes.host === 'board' ? 'the RK3566 board' : 'a PC';
  $('hostNote').textContent = `This device is ${host}.` + (pipes.testMode ? ' Test copy: RS232 is never used.' : '')
    + (elsewhere.length ? ` Not shown, they run elsewhere: ${elsewhere.map((p) => `${p.name} (${p.model.name}, ${p.hosts.join('/')} only)`).join(', ')}.` : '');
}

async function choosePipeline(p, btn) {
  if (isActive(state.status) && !confirm(`Switch to the ${p.model.name}? The current run stops and starts again on the ${p.name} with the same source.`)) return;
  btn.disabled = true; btn.textContent = 'Switching…';
  const res = await fetch('/api/pipeline', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: p.id }) });
  const body = await res.json();
  if (!res.ok) { alert(body.error || 'Could not switch'); renderPipelines(); return; }
  setPipes(body);
  if (body.restarted) location.hash = '#/live';
}

$('recheck').onclick = async () => {
  $('recheck').disabled = true;
  setPipes(await (await fetch('/api/pipelines?refresh=1')).json());
  $('recheck').disabled = false;
};

function setPipes(p) {
  const changed = p.active !== pipes.active;
  pipes = p;
  const banner = $('configBanner');
  banner.hidden = p.valid;
  banner.textContent = p.valid ? '' : 'The pipeline configuration (config/pipelines.json) is not valid, nothing can run: ' + p.errors.join('; ');
  if (changed || page === 'live' || true) applyPipelineToLive();
  if (page === 'pipelines') renderPipelines();
  applyState(state);
}

// ================================================================ HISTORY
async function loadRuns() {
  const { runs } = await (await fetch('/api/runs')).json();
  const body = $('runs');
  body.innerHTML = '';
  if (!runs.length) { body.innerHTML = '<tr><td colspan="9" class="hint">No runs yet.</td></tr>'; return; }
  for (const r of runs) {
    const tr = el('tr');
    const s = r.stamp;
    const when = `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)} ${s.slice(9, 11)}:${s.slice(11, 13)}`;
    const files = el('td');
    for (const k of ['csv', 'log']) {
      if (!r[k]) continue;
      const a = el('a', null, k.toUpperCase()); a.href = '/api/runs/file?name=' + encodeURIComponent(r[k]);
      files.append(a, ' ');
    }
    const cells = [when, r.pipelineName, r.source || '–', r.units ?? '–', r.ok ?? '–', r.reject ?? '–',
                   r.packets != null ? r.packets.toLocaleString() : '–', r.notSignalled ?? '–'];
    cells.forEach((c, i) => {
      const td = el('td', i >= 3 ? 'num' : null, c);
      if (i === 0 && r.live) td.append(' ', el('span', 'pill running', 'live'));
      if (i === 7 && r.notSignalled) td.innerHTML = `<b style="color:var(--bad)">${r.notSignalled}</b>`;
      tr.append(td);
    });
    tr.append(files);
    body.append(tr);
  }
}
$('reloadRuns').onclick = loadRuns;

// ================================================================ SYSTEM
function kvCard(title, rows) {
  const c = el('section', 'card');
  c.append(el('h2', null, title));
  const dl = el('dl', 'kv');
  for (const [k, v] of rows) {
    if (v == null) continue;
    const dd = el('dd');
    if (v instanceof Node) dd.append(v); else dd.textContent = v;
    dl.append(el('dt', null, k), dd);
  }
  c.append(dl);
  return c;
}

function meter(used, total, text) {
  const d = el('div');
  d.append(text);
  const b = el('div', 'bar'), f = el('div');
  f.style.width = Math.min(100, 100 * used / total).toFixed(0) + '%';
  b.append(f); d.append(b);
  return d;
}

const dur = (s) => { s = Math.floor(s); const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return (d ? d + ' d ' : '') + (h ? h + ' h ' : '') + m + ' min'; };
const pill = (cls, t) => el('span', 'pill ' + cls, t);

async function loadSystem() {
  let s;
  try { s = await (await fetch('/api/system')).json(); } catch (e) { return; }
  const box = $('sysCards');
  box.innerHTML = '';
  // the device
  box.append(kvCard('Device', [
    ['Type', s.host === 'board' ? 'RK3566 board (NPU)' : 'PC / laptop'],
    ['Name', s.hostname], ['System', s.platform],
    ['Temperature', s.temp == null ? null : pill(s.temp >= 80 ? 'bad' : s.temp >= 70 ? 'warn' : 'ok', s.temp.toFixed(1) + ' °C')],
    ['Load', `${s.load[0].toFixed(2)} (${s.cpus} cores)`],
    ['Memory', meter(s.mem.total - s.mem.free, s.mem.total, `${gb(s.mem.total - s.mem.free)} of ${gb(s.mem.total)} used`)],
    ['Disk (results)', s.disk ? meter(s.disk.total - s.disk.free, s.disk.total, `${gb(s.disk.free)} free of ${gb(s.disk.total)}`) : null],
    ['Up', dur(s.uptime)], ['App up', dur(s.appUptime)],
  ]));
  // the run
  const r = s.run;
  const unit = r && r.pipeline ? r.pipeline.unit : 'unit';
  box.append(kvCard('Counting', r ? [
    ['Status', pill(r.status === 'running' ? 'running' : r.status === 'error' ? 'bad' : r.status === 'reconnecting' ? 'warn' : '', STATUS_TEXT[r.status] || r.status)],
    ['Pipeline', r.pipeline ? `${r.pipeline.name} (${r.pipeline.model.name})` : null],
    ['Source', r.label],
    ['Frame rate', r.fps != null ? `${r.fps} fps` : '–'],
    ['Behind real time', r.lag != null ? `${r.lag.toFixed(2)} s` : '–'],
    ['Reconnects', String(r.restarts)],
    ['Frames skipped', String(r.counters.skipped)],
    [`${cap(unit)}s never fully seen`, String(r.counters.unseen)],
  ] : [['Status', 'No run since the app started']]));
  // RS232
  const io = r && r.rs232;
  const rs = [];
  if (!r) rs.push(['Output', 'No run yet']);
  else if (!r.pulses || (io && io.off)) rs.push(['Output', pill('', 'off for this run')]);
  else {
    rs.push(['Adapter', io ? (io.open ? pill('ok', 'connected') : pill('bad', 'NOT connected')) : '–']);
    if (io && io.port) rs.push(['Port', io.port]);
    if (io && io.error) rs.push(['Problem', io.error]);
    if (io && io.waiting != null) rs.push(['Signals waiting', String(io.waiting)]);
    if (io && io.inputs) for (const [k, v] of Object.entries(io.inputs)) rs.push([`Input ${k}`, pill(v ? 'ok' : '', v ? 'on' : 'off')]);
  }
  if (r) {
    const o = r.outputs || {};
    rs.push(['Signals', Object.entries(o).filter(([, n]) => n).map(([k, n]) => `${(OUTPUT[k] || [0, k])[1]} ${n}`).join(' · ') || '–']);
    rs.push(['Lost / re-sent / cut', `${r.counters.pulseErrors} / ${r.counters.late} / ${r.counters.cut}`]);
    rs.push(['Adapter drops / reopens', `${r.counters.drops} / ${r.counters.reopens}`]);
  }
  box.append(kvCard('RS232 lamps', rs));
  // models
  const mc = el('section', 'card');
  mc.append(el('h2', null, 'Models'));
  const dl = el('dl', 'kv');
  for (const m of s.models) {
    const dd = el('dd');
    dd.append(el('div', null, m.file));
    dd.append(el('div', 'mono hint', m.missing ? 'file missing' : `sha256 ${m.sha256.slice(0, 16)}… · ${mb(m.size)} · ${new Date(m.mtime).toLocaleDateString()}`));
    dl.append(el('dt', null, m.name), dd);
  }
  mc.append(dl);
  box.append(mc);
  box.append(kvCard('Application', [
    ['Configuration', s.config.valid ? pill('ok', 'valid') : pill('bad', 'NOT valid')],
    ['Problems', s.config.errors.length ? s.config.errors.join('; ') : null],
    ['Test copy', s.app.testMode ? 'yes (RS232 never used)' : 'no'],
    ['Turn feeds', s.app.rotate || null],
    ['Port', String(s.app.port)], ['Node', s.node], ['Python', s.python],
  ]));
}

// ================================================================ live events
function connect() {
  const es = new EventSource('/api/events');
  es.addEventListener('pipelines', (e) => setPipes(JSON.parse(e.data)));
  es.addEventListener('state', (e) => {
    const st = JSON.parse(e.data);
    const firstLoad = state.startedAt !== st.startedAt;
    applyState(st);
    if (firstLoad) {
      resetResults(st.totals);
      (st.bags || []).forEach((b) => addBag(b, false));
      if (isActive(st.status)) reloadVideo();
      if (!st.startedAt) { $('video').hidden = true; $('empty').style.display = ''; }
    }
    if (!firstLoad && st.status === 'running' && !$('video').getAttribute('src')) reloadVideo();
    if (page === 'pipelines') renderPipelines();
  });
  es.addEventListener('stats', (e) => {
    const s = JSON.parse(e.data);
    $('fps').textContent = s.fps + ' fps';
    $('visible').textContent = s.packets_visible + ' packets in view';
    $('frame').textContent = 'frame ' + s.frame;
    $('lag').textContent = s.lag_s >= 0.3 ? `${s.lag_s.toFixed(1)} s behind` : '';
  });
  es.addEventListener('bag', (e) => addBag(JSON.parse(e.data), true));
  es.addEventListener('output', (e) => setOutput(JSON.parse(e.data)));
  es.addEventListener('log', (e) => {
    const pre = $('log');
    pre.textContent += JSON.parse(e.data).line + '\n';
    if (pre.textContent.length > 40000) pre.textContent = pre.textContent.slice(-30000);
    pre.scrollTop = pre.scrollHeight;
  });
  es.onerror = () => { $('pill').textContent = 'Connection lost…'; $('pill').className = 'pill reconnecting'; };
}

const savedTab = localStorage.getItem('tab');
if (savedTab) { const b = document.querySelector(`.tabs button[data-tab="${savedTab}"]`); if (b) b.click(); }
route();
connect();
