#!/usr/bin/env node
// IndusOpticAI by Panache IoT: packet counter web UI for the RK3566 board. Node.js built-in modules only (no npm install needed).
//
//   node ui/server.js            then open http://<board-ip>:8080
//   PORT=9000 node ui/server.js
//
// It runs rk_count.py on an uploaded video, the sample video or a stream link (RTSP / HTTP), shows the
// annotated video (MJPEG) and pushes every bag result to the page as it is decided (server-sent events).
'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const readline = require('readline');
const { spawn } = require('child_process');

const APP_DIR = path.resolve(__dirname, '..');
const PUBLIC_DIR = path.join(__dirname, 'public');
const UPLOAD_DIR = path.join(APP_DIR, 'uploads');
const RESULTS_DIR = path.join(APP_DIR, 'results');
const STATE_DIR = path.join(APP_DIR, 'state');
const SAMPLE = path.join(APP_DIR, 'sample', 'sample_h264.mp4');
const PORT = Number(process.env.PORT || 8080);
const VIDEO_EXT = new Set(['.mp4', '.mov', '.mkv', '.avi', '.m4v', '.ts', '.webm', '.h264', '.h265', '.hevc']);
const MAX_UPLOAD = 4 * 1024 ** 3; // 4 GiB

fs.mkdirSync(UPLOAD_DIR, { recursive: true });
fs.mkdirSync(RESULTS_DIR, { recursive: true });

// ---------------------------------------------------------------- state shared with the page
// A "run" is what the operator started (a file, the sample or a stream). A stream run survives the counter
// process: when the stream drops, lags too far behind or stops sending frames, the counter is started again
// (2 s, 4 s ... 30 s apart, for as long as it takes), adding to the same CSV and run log with continuing bag
// numbers. A stream run that was active when the service stopped (power cut, reboot) starts again by itself.
let run = null;            // the current or last counting run
let lastFrame = null;      // newest annotated JPEG
const logLines = [];
const sseClients = new Set();
const mjpegClients = new Set();
const KEEP_BAGS = 200;     // bags kept in memory for the page (all of them are in the CSV)
const STALL_MS = 30000;    // a stream run with no frames for this long is restarted
const RETRY_MAX_S = 30;

function broadcast(event, data) {
  const msg = `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
  for (const res of sseClients) res.write(msg);
}

const mask = (s) => String(s).replace(/\/\/[^\s/@]*@/g, '//***@'); // never show stream passwords

function log(line) {
  line = mask(line);
  logLines.push(line);
  if (logLines.length > 300) logLines.shift();
  broadcast('log', { line });
  if (run) runLog(run, line);
}

function publicState() {
  if (!run) return { status: 'idle' };
  return {
    status: run.status, kind: run.kind, label: run.label, startedAt: run.startedAt, endedAt: run.endedAt,
    info: run.info, stats: run.stats, bags: run.bags, totals: run.totals, summary: run.summary, error: run.error,
    restarts: run.restarts, retryAt: run.retryAt || null, csv: run.csv ? path.basename(run.csv) : null,
    logFile: run.logFile ? path.basename(run.logFile) : null,
  };
}

function setStatus(status, extra = {}) {
  Object.assign(run, { status }, extra);
  broadcast('state', publicState());
}

// ---------------------------------------------------------------- run log (results/run_<time>.log)
// Every log line with the time, plus a health line every minute, so a problem in a long run can be traced
// afterwards (the page's log is lost when the service restarts).
function localTime(d = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function runLog(r, line, sync = false) {
  if (!r || !r.logFile || r.logClosed) return;
  try {
    if (r.logFd == null) r.logFd = fs.openSync(r.logFile, 'a');
    fs.writeSync(r.logFd, `${localTime()} ${line}\n`);
    if (sync) fs.fsyncSync(r.logFd);
  } catch { /* disk full / read-only: counting goes on */ }
}

function closeRunLog(r) {
  if (!r) return;
  if (r.logFd != null) { try { fs.fsyncSync(r.logFd); fs.closeSync(r.logFd); } catch {} r.logFd = null; }
  r.logClosed = true;
}

function readTemp() {
  try { return Number(fs.readFileSync('/sys/class/thermal/thermal_zone0/temp', 'utf8')) / 1000; } catch { return null; }
}

function healthLine(r) {
  const h = r.health;
  const fps = h.n ? (h.fpsSum / h.n).toFixed(1) : '-';
  const t = readTemp();
  const c = r.counters();
  const line = `health: fps ${fps} (min ${h.n ? h.fpsMin.toFixed(1) : '-'}) | lag max ${h.lagMax.toFixed(2)} s | `
    + `frames skipped ${c.skipped} | bags ${r.totals.bags} (OK ${r.totals.ok}, reject ${r.totals.reject}) | `
    + `pulses lost ${c.pulseErrors} | pulses re-sent ${c.late} | pulses cut short ${c.cut} | adapter drops ${c.drops} | `
    + `serial reopens ${c.reopens} | fragments ignored ${c.ignored} | bags never fully seen ${c.unseen} | `
    + `restarts ${r.restarts} | SoC ${t == null ? '-' : t.toFixed(1) + ' C'} | load ${os.loadavg()[0].toFixed(2)} | `
    + `free mem ${Math.round(os.freemem() / 1048576)} MB | server rss ${Math.round(process.memoryUsage().rss / 1048576)} MB`;
  r.health = { n: 0, fpsSum: 0, fpsMin: Infinity, lagMax: 0 };
  return line;
}

// ---------------------------------------------------------------- last run (state/last_run.json)
function saveLastRun(opts, active) {
  try {
    fs.mkdirSync(STATE_DIR, { recursive: true });
    const file = path.join(STATE_DIR, 'last_run.json'), tmp = file + '.tmp';
    const fd = fs.openSync(tmp, 'w');
    fs.writeSync(fd, JSON.stringify({ opts, active, savedAt: localTime() }, null, 1));
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fs.renameSync(tmp, file); // atomic: a power cut leaves the old or the new file, never half of one
  } catch (e) { console.error('cannot save the last run:', e.message); }
}

function loadLastRun() {
  try { return JSON.parse(fs.readFileSync(path.join(STATE_DIR, 'last_run.json'), 'utf8')); } catch { return null; }
}

// ---------------------------------------------------------------- MJPEG video
function sendFrame(buf) {
  lastFrame = buf;
  const head = `--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ${buf.length}\r\n\r\n`;
  for (const res of mjpegClients) {
    if (res.writableLength > 4 * buf.length) continue; // slow viewer: skip this frame
    res.write(head);
    res.write(buf);
    res.write('\r\n');
  }
}

function readFrames(stream) { // 4-byte big-endian length + JPEG, repeated
  let buf = Buffer.alloc(0);
  stream.on('data', (chunk) => {
    buf = buf.length ? Buffer.concat([buf, chunk]) : chunk;
    while (buf.length >= 4) {
      const n = buf.readUInt32BE(0);
      if (buf.length < 4 + n) break;
      sendFrame(Buffer.from(buf.subarray(4, 4 + n)));
      buf = buf.subarray(4 + n);
    }
  });
  stream.on('error', () => {});
}

// The counter only draws the annotated video while someone watches it (drawing costs CPU on every frame).
function tellViewers() {
  if (!run || !run.proc || !run.ready || run.proc.exitCode !== null || run.proc.signalCode) return;
  const watching = mjpegClients.size > 0;
  if (watching === run.viewing) return;
  run.viewing = watching;
  if (!watching) lastFrame = null;
  try { run.proc.kill(watching ? 'SIGUSR1' : 'SIGUSR2'); } catch {}
}

// ---------------------------------------------------------------- counting runs
function resolveSource({ kind, value }) {
  if (kind === 'sample') {
    if (!fs.existsSync(SAMPLE)) throw new Error('the sample video is missing');
    return { source: SAMPLE, label: 'Sample video' };
  }
  if (kind === 'file') {
    const name = path.basename(String(value || ''));
    const file = path.join(UPLOAD_DIR, name);
    if (!name || !fs.existsSync(file)) throw new Error('choose an uploaded video first');
    return { source: file, label: name };
  }
  if (kind === 'stream') {
    const url = String(value || '').trim();
    if (!/^(rtsps?|rtmp|https?):\/\/\S+$/i.test(url)) {
      throw new Error('enter a stream link starting with rtsp://, rtsps://, rtmp://, http:// or https://');
    }
    return { source: url, label: mask(url) };
  }
  throw new Error('unknown source');
}

function procAlive(r) { return r && r.proc && r.proc.exitCode === null && !r.proc.signalCode; }

function stopRun() {
  return new Promise((resolve) => {
    if (!run) return resolve();
    run.stopRequested = true;
    if (run.retryTimer) {
      clearTimeout(run.retryTimer);
      run.retryTimer = null;
      if (!procAlive(run)) { finishRun(run, 'stopped'); return resolve(); }
    }
    if (!procAlive(run)) return resolve();
    const proc = run.proc;
    const killer = setTimeout(() => proc.kill('SIGKILL'), 8000);
    proc.once('exit', () => { clearTimeout(killer); resolve(); });
    proc.kill('SIGTERM');
  });
}

function finishRun(r, status, extra = {}) {
  r.endedAt = Date.now();
  if (run === r) setStatus(status, extra); else Object.assign(r, { status }, extra);
  log(`counter ended: ${status}`);
  runLog(r, healthLine(r));
  closeRunLog(r);
  saveLastRun(r.opts, false);
}

async function startRun(opts, { resumed = false } = {}) {
  const { source, label } = resolveSource(opts);
  const expected = Math.max(1, Math.min(500, parseInt(opts.expected, 10) || 30));
  opts = { kind: opts.kind, value: opts.value, expected, realtime: opts.realtime !== false, pulses: opts.pulses !== false };
  await stopRun();
  closeRunLog(run);

  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 15);
  lastFrame = null;
  logLines.length = 0;
  run = {
    opts, source, kind: opts.kind, label, csv: path.join(RESULTS_DIR, `run_${stamp}.csv`),
    logFile: path.join(RESULTS_DIR, `run_${stamp}.log`), logFd: null, startedAt: Date.now(), status: 'starting',
    bags: [], totals: { bags: 0, ok: 0, reject: 0, OK: 0, SHORT: 0, OVER: 0, CHECK: 0 }, stats: null,
    info: { expected, pulses: opts.pulses }, summary: null, error: null, restarts: 0, failures: 0,
    lastBagId: 0, base: { pulseErrors: 0, reopens: 0, drops: 0, late: 0, cut: 0, skipped: 0, ignored: 0, unseen: 0 },
    health: { n: 0, fpsSum: 0, fpsMin: Infinity, lagMax: 0 },
  };
  run.counters = function () { // totals over all counter processes of this run
    const s = this.stats || {};
    return { pulseErrors: this.base.pulseErrors + (s.pulse_errors || 0), reopens: this.base.reopens + (s.port_reopens || 0),
             drops: this.base.drops + (s.port_drops || 0), late: this.base.late + (s.pulses_late || 0),
             cut: this.base.cut + (s.pulses_cut || 0), skipped: this.base.skipped + (s.skipped || 0),
             ignored: this.base.ignored + (s.ignored || 0), unseen: this.base.unseen + (s.unseen || 0) };
  };
  saveLastRun(opts, true);
  broadcast('state', publicState());
  log(`started: ${label}${resumed ? ' (resumed after the service restarted)' : ''} | ${opts.expected} per bag | `
      + `RS232 ${opts.pulses ? 'on' : 'off'} | csv ${path.basename(run.csv)}`);
  launch(run);
}

// NPU runtime start-up messages and blank lines: not worth a log line
const noise = (line) => !line.trim() || /^(W|I) RKNN:|^W Query dynamic range|rknn-toolkit-lite2/.test(line);

function launch(r) {
  const args = ['rk_count.py', '--source', r.source, '--events', '--view-fd', '3', '--csv', r.csv,
                '--expected', String(r.info.expected)];
  if (r.opts.realtime && r.kind !== 'stream') args.push('--realtime');
  if (!r.opts.pulses) args.push('--serial', 'none');
  if (r.restarts > 0) args.push('--append', '--first-bag-id', String(r.lastBagId + 1));

  // detached: its own process group, so everything it started can be cleaned up when it ends
  const proc = spawn(path.join(APP_DIR, 'py.sh'), args, { cwd: APP_DIR, stdio: ['ignore', 'pipe', 'pipe', 'pipe'], detached: true });
  Object.assign(r, { proc, ready: false, viewing: false, launchedAt: Date.now(), lastFrameAt: Date.now(), stats: null,
                     retryAt: null, error: null });
  readFrames(proc.stdio[3]);
  readline.createInterface({ input: proc.stdout }).on('line', (line) => {
    if (r !== run || noise(line)) return;
    if (!line.startsWith('{')) return log(line);
    let ev;
    try { ev = JSON.parse(line); } catch { return log(line); }
    if (ev.type === 'start') {
      Object.assign(r.info, { fps: ev.fps, serial: ev.serial, okPin: ev.ok_pin, rejectPin: ev.reject_pin });
      r.ready = true;
      tellViewers();
      setStatus('running');
    } else if (ev.type === 'stats') {
      r.stats = ev;
      r.lastFrameAt = Date.now();
      r.health.n++; r.health.fpsSum += ev.fps; r.health.fpsMin = Math.min(r.health.fpsMin, ev.fps);
      r.health.lagMax = Math.max(r.health.lagMax, ev.lag_s || 0);
      if (r.failures && Date.now() - r.launchedAt > 60000) r.failures = 0; // healthy again: next retry is quick
      broadcast('stats', ev);
    } else if (ev.type === 'bag') {
      r.lastBagId = Math.max(r.lastBagId, ev.bag_id);
      r.totals.bags++;
      r.totals[ev.pulse === 'ok' ? 'ok' : 'reject']++;
      r.totals[ev.status] = (r.totals[ev.status] || 0) + 1;
      r.bags.push(ev);
      if (r.bags.length > KEEP_BAGS) r.bags.splice(0, r.bags.length - KEEP_BAGS);
      if (ev.status !== 'OK') runLog(r, `bag ${ev.bag_id}: ${ev.packet_count} packets ${ev.status} (agreement ${ev.agreement}, ${ev.frames_counted} frames${ev.unseen ? ', never fully in view' : ''})`);
      broadcast('bag', ev);
    } else if (ev.type === 'done') {
      r.summary = ev;
    } else if (ev.type === 'error') {
      r.error = ev.message;
      log(ev.message);
    }
  });
  readline.createInterface({ input: proc.stderr }).on('line', (line) => { if (r === run && !noise(line)) log(line); });

  proc.on('exit', (code, signal) => {
    try { process.kill(-proc.pid, 'SIGKILL'); } catch {} // left-over child processes (none after a clean exit)
    if (r !== run) return;
    const s = r.stats || {};
    r.base.pulseErrors += s.pulse_errors || 0; r.base.reopens += s.port_reopens || 0;
    r.base.drops += s.port_drops || 0; r.base.late += s.pulses_late || 0; r.base.cut += s.pulses_cut || 0;
    r.base.skipped += s.skipped || 0; r.base.ignored += s.ignored || 0; r.base.unseen += s.unseen || 0;
    r.stats = null; r.ready = false;
    const how = signal || `exit code ${code}`;
    if (r.stopRequested) return finishRun(r, 'stopped');
    if (r.kind === 'stream') return retry(r, code === 4 ? 'the stream fell too far behind real time'
      : code === 2 ? 'the stream could not be opened' : code === 3 ? 'the stream gave no frames'
      : code === 6 ? 'the video decoder stopped with an error'
      : r.stalled ? `no frames for ${STALL_MS / 1000} s` : `the counter stopped (${how})`);
    if (code === 0) return finishRun(r, 'finished');
    finishRun(r, 'error', { error: r.error || lastError() || `counter exited (${how})` });
  });
  proc.on('error', (e) => { if (r === run) finishRun(r, 'error', { error: e.message }); });
}

function retry(r, why) {
  r.failures++;
  const wait = Math.min(RETRY_MAX_S, 2 ** Math.min(r.failures, 5));
  r.retryAt = Date.now() + wait * 1000;
  setStatus('reconnecting', { error: `${why}; reconnecting in ${wait} s` });
  log(`${why}; reconnecting in ${wait} s (attempt ${r.failures})`);
  runLog(r, healthLine(r), true);
  r.retryTimer = setTimeout(() => {
    r.retryTimer = null;
    if (r !== run || r.stopRequested) return;
    r.restarts++;
    r.stalled = false;
    log(`reconnecting to ${r.label}`);
    setStatus('starting');
    launch(r);
  }, wait * 1000);
}

// Stream watchdog: a stream that is open but sends nothing (camera frozen, network half-down) is restarted.
setInterval(() => {
  const r = run;
  if (!r || r.kind !== 'stream' || !procAlive(r) || r.stopRequested) return;
  const quiet = Date.now() - r.lastFrameAt;
  if (quiet > STALL_MS && !r.stalled) {
    r.stalled = true;
    log(`no frames for ${Math.round(quiet / 1000)} s; restarting the counter`);
    r.proc.kill('SIGTERM');
    setTimeout(() => { if (procAlive(r)) r.proc.kill('SIGKILL'); }, 8000);
  }
}, 5000);

// Health line in the run log every minute.
setInterval(() => { if (run && procAlive(run)) runLog(run, healthLine(run), true); }, 60000);

function lastError() {
  const hit = [...logLines].reverse().find((l) => /error|cannot|exception|SystemExit|No such file/i.test(l));
  return hit || null;
}

// ---------------------------------------------------------------- HTTP helpers
function json(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
  res.end(body);
}

function readJson(req, limit = 64 * 1024) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (c) => {
      size += c.length;
      if (size > limit) { reject(new Error('request too large')); req.destroy(); } else chunks.push(c);
    });
    req.on('end', () => {
      try { resolve(chunks.length ? JSON.parse(Buffer.concat(chunks).toString('utf8')) : {}); } catch (e) { reject(e); }
    });
    req.on('error', reject);
  });
}

function listUploads() {
  return fs.readdirSync(UPLOAD_DIR)
    .filter((n) => VIDEO_EXT.has(path.extname(n).toLowerCase()))
    .map((n) => { const s = fs.statSync(path.join(UPLOAD_DIR, n)); return { name: n, size: s.size, mtime: s.mtimeMs }; })
    .sort((a, b) => b.mtime - a.mtime);
}

function safeName(name) {
  const base = path.basename(String(name || 'video.mp4')).replace(/[^A-Za-z0-9._-]+/g, '_').replace(/^\.+/, '');
  const ext = path.extname(base).toLowerCase();
  if (!VIDEO_EXT.has(ext)) throw new Error(`unsupported file type "${ext || 'none'}"; use ${[...VIDEO_EXT].join(' ')}`);
  let out = base;
  for (let i = 1; fs.existsSync(path.join(UPLOAD_DIR, out)); i++) out = `${path.basename(base, ext)}-${i}${ext}`;
  return out;
}

function handleUpload(req, res, query) {
  let name;
  try { name = safeName(query.get('name')); } catch (e) { return json(res, 400, { error: e.message }); }
  const declared = Number(req.headers['content-length'] || 0);
  if (declared > MAX_UPLOAD) return json(res, 413, { error: 'file too large (max 4 GB)' });
  const tmp = path.join(UPLOAD_DIR, `.${name}.part`);
  const out = fs.createWriteStream(tmp);
  let size = 0, failed = false;
  const fail = (code, msg) => {
    if (failed) return;
    failed = true;
    out.destroy();
    fs.rm(tmp, { force: true }, () => {});
    json(res, code, { error: msg });
  };
  req.on('data', (c) => { size += c.length; if (size > MAX_UPLOAD) { fail(413, 'file too large (max 4 GB)'); req.destroy(); } });
  req.on('aborted', () => fail(400, 'upload interrupted'));
  out.on('error', (e) => fail(500, e.message));
  req.pipe(out);
  out.on('finish', () => {
    if (failed) return;
    if (size === 0) return fail(400, 'empty file');
    fs.renameSync(tmp, path.join(UPLOAD_DIR, name));
    log(`uploaded ${name} (${(size / 1048576).toFixed(1)} MB)`);
    json(res, 200, { name, size });
  });
}

function serveStatic(res, file, type) {
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); return res.end('not found'); }
    res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-cache' });
    res.end(data);
  });
}

// ---------------------------------------------------------------- routes
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const route = `${req.method} ${url.pathname}`;
  try {
    switch (route) {
      case 'GET /':
      case 'GET /index.html':
        return serveStatic(res, path.join(PUBLIC_DIR, 'index.html'), 'text/html; charset=utf-8');

      case 'GET /logo.png':
      case 'GET /logo.svg': { // optional company logo, dropped into ui/public/
        const file = path.join(PUBLIC_DIR, url.pathname.slice(1));
        return serveStatic(res, file, file.endsWith('.svg') ? 'image/svg+xml' : 'image/png');
      }

      case 'GET /api/state':
        return json(res, 200, publicState());

      case 'GET /api/files':
        return json(res, 200, { files: listUploads(), sample: fs.existsSync(SAMPLE) });

      case 'PUT /api/upload':
        return handleUpload(req, res, url.searchParams);

      case 'POST /api/start': {
        const body = await readJson(req);
        await startRun(body);
        return json(res, 200, publicState());
      }

      case 'POST /api/stop':
        await stopRun();
        return json(res, 200, publicState());

      case 'GET /api/csv': {
        if (!run || !run.csv || !fs.existsSync(run.csv)) return json(res, 404, { error: 'no results yet' });
        res.writeHead(200, { 'Content-Type': 'text/csv',
                             'Content-Disposition': `attachment; filename="${path.basename(run.csv)}"` });
        return fs.createReadStream(run.csv).pipe(res);
      }

      case 'GET /api/log': { // this run's log file (health every minute, reconnects, rejects)
        if (!run || !run.logFile || !fs.existsSync(run.logFile)) return json(res, 404, { error: 'no run log yet' });
        res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8',
                             'Content-Disposition': `attachment; filename="${path.basename(run.logFile)}"` });
        return fs.createReadStream(run.logFile).pipe(res);
      }

      case 'GET /api/events': {
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
        res.write(`event: state\ndata: ${JSON.stringify(publicState())}\n\n`);
        for (const line of logLines) res.write(`event: log\ndata: ${JSON.stringify({ line })}\n\n`);
        sseClients.add(res);
        req.on('close', () => sseClients.delete(res));
        return;
      }

      case 'GET /stream.mjpg': {
        res.writeHead(200, { 'Content-Type': 'multipart/x-mixed-replace; boundary=frame',
                             'Cache-Control': 'no-cache, no-store', Pragma: 'no-cache', Connection: 'close' });
        mjpegClients.add(res);
        tellViewers();
        req.on('close', () => { mjpegClients.delete(res); tellViewers(); });
        if (lastFrame) {
          res.write(`--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ${lastFrame.length}\r\n\r\n`);
          res.write(lastFrame);
          res.write('\r\n');
        }
        return;
      }

      default:
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        return res.end('not found');
    }
  } catch (e) {
    if (!res.headersSent) json(res, 400, { error: e.message });
  }
});

setInterval(() => { for (const res of sseClients) res.write(': keep-alive\n\n'); }, 15000);

// Service stop (systemctl stop / reboot): end the counter but remember that the run was active, so it
// starts again when the service comes back.
async function shutdown() {
  if (run) {
    const { opts } = run, active = procAlive(run) || !!run.retryTimer;
    run.stopRequested = true;
    log('service stopping');
    await stopRun();
    closeRunLog(run);
    saveLastRun(opts, active && opts.kind === 'stream');
  }
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);

server.listen(PORT, '0.0.0.0', () => {
  console.log(`IndusOpticAI UI on http://0.0.0.0:${PORT}`);
  const last = loadLastRun();
  if (process.env.NO_RESUME !== '1' && last && last.active && last.opts && last.opts.kind === 'stream') {
    console.log('resuming the stream run that was active when the service stopped');
    startRun(last.opts, { resumed: true }).catch((e) => console.error('cannot resume:', e.message));
  }
});
