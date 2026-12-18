#!/usr/bin/env node
// IndusOpticAI by Panache IoT: counting web UI for the RK3566 board and for a PC. Node.js built-in modules only.
//
//   node ui/server.js            then open http://<board-ip>:8080
//   PORT=9000 node ui/server.js
//
// The pipelines it can run are in config/pipelines.json, checked by packet_counter/pipelines.py before anything
// starts (audit F-014). Choosing a model in the UI chooses its pipeline; switching while a run is active
// restarts the run on the new pipeline with the same source.
//
// Optional settings (environment), all off by default:
//   PYTHON=<python>         the Python that runs the pipelines (default: py.sh on the board, python on a PC)
//   INDUSOPTIC_HOST=board|pc  host type, if detection is wrong
//   MODEL=<path to .rknn>   a different board model for rk_count.py pipelines (the test copy in /root/Test)
//   TEST_MODE=1             a test copy: RS232 is never used (the production line owns the lamps)
//   APP_TITLE=<text>        shown in the page header and the browser tab
//   ROTATE=auto|cw|ccw      rk_count.py pipelines: turn frames 90 degrees before counting (auto: landscape only)
//   NO_RESUME=1             do not restart the stream run that was active when the service stopped
//
// It runs the active pipeline on an uploaded video, the pipeline's sample video or a stream link (RTSP / HTTP),
// shows the annotated video (MJPEG) and pushes every result to the page as it is decided (server-sent events).
'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');
const readline = require('readline');
const { spawn } = require('child_process');

const APP_DIR = path.resolve(__dirname, '..');
const PUBLIC_DIR = path.join(__dirname, 'public');
const UPLOAD_DIR = path.join(APP_DIR, 'uploads');
const RESULTS_DIR = path.join(APP_DIR, 'results');
const STATE_DIR = path.join(APP_DIR, 'state');
const PORT = Number(process.env.PORT || 8080);
const VIDEO_EXT = new Set(['.mp4', '.mov', '.mkv', '.avi', '.m4v', '.ts', '.webm', '.h264', '.h265', '.hevc']);
const MAX_UPLOAD = 4 * 1024 ** 3; // 4 GiB
const TEST_MODE = process.env.TEST_MODE === '1';
const APP_TITLE = process.env.APP_TITLE || '';
const ROTATE = ['auto', 'cw', 'ccw'].includes(process.env.ROTATE) ? process.env.ROTATE : ''; // turn feeds upright
const WIN = process.platform === 'win32';
const PY_SH = path.join(APP_DIR, 'py.sh');
const STATIC = { '/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/app.css': 'app.css',
                 '/logo.png': 'logo.png', '/logo.svg': 'logo.svg' };
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
                '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml' };

fs.mkdirSync(UPLOAD_DIR, { recursive: true });
fs.mkdirSync(RESULTS_DIR, { recursive: true });

function pythonCmd() {
  if (process.env.PYTHON) return process.env.PYTHON;
  if (!WIN && fs.existsSync(PY_SH)) return PY_SH; // the board: python3 with the unpacked packages (site/)
  return WIN ? 'python' : 'python3';
}

// ---------------------------------------------------------------- state shared with the page
// A "run" is what the operator started (a file, the sample or a stream) on one pipeline. A stream run survives
// the counter process: when the stream drops, lags too far behind or stops sending frames, the counter is
// started again (2 s, 4 s ... 30 s apart, for as long as it takes), adding to the same CSV and run log with
// continuing numbers. A stream run that was active when the service stopped (power cut, reboot) starts again.
let run = null;            // the current or last counting run
let lastFrame = null;      // newest annotated JPEG
const logLines = [];
const sseClients = new Set();
const mjpegClients = new Set();
const KEEP_BAGS = 200;     // results kept in memory for the page (all of them are in the CSV; audit F-018)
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

// ---------------------------------------------------------------- pipelines (config/pipelines.json)
let pipes = { host: null, valid: false, errors: ['not checked yet'], pipelines: [], default: null };
let settings = loadJson(path.join(STATE_DIR, 'settings.json')) || {};

function loadJson(file) { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; } }

function saveJson(file, obj) {
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const tmp = file + '.tmp';
    const fd = fs.openSync(tmp, 'w');
    fs.writeSync(fd, JSON.stringify(obj, null, 1));
    fs.fsyncSync(fd);
    fs.closeSync(fd);
    fs.renameSync(tmp, file); // atomic: a power cut leaves the old or the new file, never half of one
  } catch (e) { console.error(`cannot save ${path.basename(file)}:`, e.message); }
}

function checkPipelines() {
  return new Promise((resolve) => {
    let out = '', err = '';
    const p = spawn(pythonCmd(), ['-m', 'packet_counter.pipelines', '--json'], { cwd: APP_DIR, windowsHide: true });
    const timer = setTimeout(() => p.kill(), 60000);
    p.stdout.on('data', (d) => { out += d; });
    p.stderr.on('data', (d) => { err += d; });
    const done = (e) => {
      clearTimeout(timer);
      try {
        pipes = JSON.parse(out.trim().split('\n').pop());
      } catch {
        pipes = { host: null, valid: false, pipelines: [], default: null,
                  errors: [`cannot check the pipelines (${pythonCmd()}): ${e || err.trim().split('\n').pop() || 'no answer'}`] };
      }
      pipes.checkedAt = Date.now();
      if (!pipes.valid) console.error('pipelines:', pipes.errors.join('; '));
      for (const q of pipes.pipelines) if (!q.available) console.error(`pipeline ${q.id} not available: ${q.problems.join('; ')}`);
      resolve(pipes);
    };
    p.on('error', (e) => done(e.message));
    p.on('close', () => done());
  });
}

function pipeline(id) { return pipes.pipelines.find((p) => p.id === id) || null; }

function activeId() {
  const want = settings.pipeline;
  if (pipeline(want)) return want;
  const def = pipeline(pipes.default);
  if (def && def.available) return def.id;
  const any = pipes.pipelines.find((p) => p.available);
  return any ? any.id : (def ? def.id : null);
}

function pipeSummary(p) {
  return p && { id: p.id, name: p.name, unit: p.unit, mode: p.mode, rs232: p.rs232 && !TEST_MODE, options: p.options,
                expected: p.expected, model: { name: p.model.name, detail: p.model.detail, file: p.model_file } };
}

function publicPipelines() {
  return {
    host: pipes.host, valid: pipes.valid, errors: pipes.errors, active: activeId(), testMode: TEST_MODE,
    pipelines: pipes.pipelines.map((p) => ({ ...pipeSummary(p), description: p.description, available: p.available,
                                             problems: p.problems, sample: p.sample_available, sampleNote: p.sample_note,
                                             hosts: p.hosts })),
  };
}

// ---------------------------------------------------------------- page state
function publicState() {
  const app = { testMode: TEST_MODE, title: APP_TITLE, host: pipes.host, active: pipeSummary(pipeline(activeId())) };
  if (!run) return { status: 'idle', app };
  return {
    app, pipeline: run.pipeline,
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

// ---------------------------------------------------------------- run log (results/run_<time>_<pipeline>.log)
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

function outputsText(o) {
  return Object.entries(o || {}).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join(', ') || '-';
}

function healthLine(r) {
  const h = r.health;
  const fps = h.n ? (h.fpsSum / h.n).toFixed(1) : '-';
  const t = readTemp();
  const c = r.counters();
  const u = r.pipeline.unit;
  const line = `health: fps ${fps} (min ${h.n ? h.fpsMin.toFixed(1) : '-'}) | lag max ${h.lagMax.toFixed(2)} s | `
    + `frames skipped ${c.skipped} | ${u}s ${r.totals.bags} (OK ${r.totals.ok}, reject ${r.totals.reject}) | `
    + `outputs ${outputsText(r.totals.outputs)} | pulses lost ${c.pulseErrors} | pulses re-sent ${c.late} | `
    + `pulses cut short ${c.cut} | adapter drops ${c.drops} | serial reopens ${c.reopens} | `
    + `fragments ignored ${c.ignored} | ${u}s never fully seen ${c.unseen} | restarts ${r.restarts} | `
    + `SoC ${t == null ? '-' : t.toFixed(1) + ' C'} | load ${os.loadavg()[0].toFixed(2)} | `
    + `free mem ${Math.round(os.freemem() / 1048576)} MB | server rss ${Math.round(process.memoryUsage().rss / 1048576)} MB`;
  r.health = { n: 0, fpsSum: 0, fpsMin: Infinity, lagMax: 0 };
  return line;
}

// ---------------------------------------------------------------- last run (state/last_run.json)
function saveLastRun(opts, active) { saveJson(path.join(STATE_DIR, 'last_run.json'), { opts, active, savedAt: localTime() }); }
function loadLastRun() { return loadJson(path.join(STATE_DIR, 'last_run.json')); }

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
  if (WIN || !run || !run.proc || !run.ready || run.proc.exitCode !== null || run.proc.signalCode) return;
  const watching = mjpegClients.size > 0;
  if (watching === run.viewing) return;
  run.viewing = watching;
  if (!watching) lastFrame = null;
  try { run.proc.kill(watching ? 'SIGUSR1' : 'SIGUSR2'); } catch {}
}

// ---------------------------------------------------------------- counting runs
function resolveSource({ kind, value }, p) {
  if (kind === 'sample') {
    const file = p.sample && path.join(APP_DIR, p.sample);
    if (!file || !fs.existsSync(file)) throw new Error(`the ${p.name} has no sample video here`);
    return { source: file, label: `Sample video (${p.name})` };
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
function runActive() { return run && (procAlive(run) || !!run.retryTimer) && !run.stopRequested; }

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
  const p = pipeline(opts.pipeline || activeId());
  if (!pipes.valid) throw new Error(`the pipeline configuration is not valid: ${pipes.errors.join('; ')}`);
  if (!p) throw new Error('unknown pipeline');
  if (!p.available) throw new Error(`the ${p.name} cannot run here: ${p.problems.join('; ')}`);
  const { source, label } = resolveSource(opts, p);
  const expected = Math.max(1, Math.min(500, parseInt(opts.expected, 10) || p.expected));
  // belt area: [left, right] in percent of the width; only packets inside it are counted (null = whole width)
  const bl = Number(opts.belt && opts.belt[0]), br = Number(opts.belt && opts.belt[1]);
  const belt = p.options.includes('belt') && opts.belt && Number.isFinite(bl) && Number.isFinite(br) && bl >= 0
    && br <= 100 && bl < br && (bl > 0 || br < 100) ? [bl, br] : null;
  opts = { pipeline: p.id, kind: opts.kind, value: opts.value, expected, realtime: opts.realtime !== false,
           pulses: p.rs232 && !TEST_MODE && opts.pulses !== false, belt };
  await stopRun();
  closeRunLog(run);

  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 15);
  lastFrame = null;
  logLines.length = 0;
  run = {
    opts, source, kind: opts.kind, label, pipeline: pipeSummary(p), runner: p.runner, modelFile: p.model_file,
    exp: p.model.exp || null, extraArgs: p.args, rotate: p.options.includes('rotate') ? ROTATE : '',
    csv: path.join(RESULTS_DIR, `run_${stamp}_${p.id}.csv`), logFile: path.join(RESULTS_DIR, `run_${stamp}_${p.id}.log`),
    logFd: null, startedAt: Date.now(), status: 'starting', bags: [],
    totals: { bags: 0, ok: 0, reject: 0, packets: 0, OK: 0, SHORT: 0, OVER: 0, CHECK: 0, outputs: {} }, stats: null,
    info: { expected, pulses: opts.pulses, belt }, summary: null, error: null, restarts: 0, failures: 0,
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
  log(`started: ${label}${resumed ? ' (resumed after the service restarted)' : ''} | pipeline ${p.id} (${p.name}, `
      + `${p.model.name}) | ${opts.expected} per ${p.unit} | ` + (belt ? `belt ${belt[0]}-${belt[1]} % of width | ` : '')
      + `RS232 ${opts.pulses ? 'on' : 'off'} | csv ${path.basename(run.csv)}`);
  launch(run);
}

// NPU runtime start-up messages, library warnings and blank lines: not worth a log line
const noise = (line) => !line.trim() || /^(W|I) RKNN:|^W Query dynamic range|rknn-toolkit-lite2|UserWarning|warnings\.warn/.test(line);

function counterArgs(r) {
  const args = ['--source', r.source, '--events', '--view-fd', '3', '--csv', r.csv, '--expected', String(r.info.expected)];
  if (r.opts.realtime && r.kind !== 'stream') args.push('--realtime');
  if (!r.opts.pulses) args.push('--serial', 'none');
  if (r.runner === 'rk_count.py') {
    args.push('--model', r.modelFile);
    if (r.rotate) args.push('--rotate', r.rotate);
  } else if (r.runner === 'tray_count.py') {
    args.push('--exp', r.exp, '--ckpt', r.modelFile);
  }
  if (r.opts.belt) args.push('--belt', r.opts.belt.join(','));
  args.push(...r.extraArgs);
  if (r.restarts > 0) args.push('--append', '--first-bag-id', String(r.lastBagId + 1));
  return args;
}

function spawnCounter(r) {
  const args = counterArgs(r);
  const stdio = ['ignore', 'pipe', 'pipe', 'pipe'];
  // the board: rk_count.py in its own process group (detached), so everything it started can be cleaned up;
  // a PC: rk_count.py through pc/pc_counter.py (ONNX Runtime instead of the NPU)
  let script = r.runner;
  if (r.runner === 'rk_count.py' && pipes.host === 'pc') script = path.join('pc', 'pc_counter.py');
  return spawn(pythonCmd(), [script, ...args], { cwd: APP_DIR, stdio, detached: !WIN, windowsHide: true });
}

function countOutput(r, outcome, delta) {
  r.totals.outputs[outcome] = Math.max(0, (r.totals.outputs[outcome] || 0) + delta);
}

function launch(r) {
  const proc = spawnCounter(r);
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
      r.totals.packets += ev.packet_count || 0;
      r.totals[ev.pulse === 'ok' ? 'ok' : 'reject']++;
      r.totals[ev.status] = (r.totals[ev.status] || 0) + 1;
      countOutput(r, ev.output || 'off', 1);
      r.bags.push(ev);
      if (r.bags.length > KEEP_BAGS) r.bags.splice(0, r.bags.length - KEEP_BAGS);
      if (ev.status !== 'OK') runLog(r, `${r.pipeline.unit} ${ev.bag_id}: ${ev.packet_count} packets ${ev.status} (agreement ${ev.agreement}, ${ev.frames_counted} frames${ev.unseen ? ', never fully in view' : ''})`);
      broadcast('bag', ev);
    } else if (ev.type === 'output') { // what really happened to a result's RS232 signal (audit F-011)
      const b = r.bags.find((x) => x.bag_id === ev.bag_id);
      if (b) { countOutput(r, b.output || 'pending', -1); Object.assign(b, { output: ev.output, output_ms: ev.output_ms }); }
      countOutput(r, ev.output, 1);
      broadcast('output', ev);
    } else if (ev.type === 'done') {
      r.summary = ev;
    } else if (ev.type === 'error') {
      r.error = ev.message;
      log(ev.message);
    }
  });
  readline.createInterface({ input: proc.stderr }).on('line', (line) => { if (r === run && !noise(line)) log(line); });

  proc.on('exit', (code, signal) => {
    if (!WIN) { try { process.kill(-proc.pid, 'SIGKILL'); } catch {} } // left-over child processes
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

// Choosing a model chooses its pipeline. A run that is active continues on the new pipeline (same source).
async function selectPipeline(id) {
  const p = pipeline(id);
  if (!p) throw new Error('unknown pipeline');
  if (!p.available) throw new Error(`the ${p.name} cannot run here: ${p.problems.join('; ')}`);
  const was = activeId();
  settings = { ...settings, pipeline: id };
  saveJson(path.join(STATE_DIR, 'settings.json'), settings);
  if (was !== id) log(`pipeline switched to ${p.name} (${p.model.name})`);
  let restarted = false;
  if (runActive() && run.pipeline.id !== id) {
    const opts = { ...run.opts, pipeline: id };
    if (opts.kind === 'sample' && !p.sample_available) throw new Error(`the ${p.name} has no sample video here`);
    await startRun(opts);
    restarted = true;
  }
  broadcast('pipelines', publicPipelines());
  broadcast('state', publicState());
  return { ...publicPipelines(), restarted };
}

// ---------------------------------------------------------------- run history (results/)
const RUN_FILE = /^run_(\d{8}_\d{6})(?:_([a-z][a-z0-9-]*))?\.(csv|log)$/;
const summaryCache = new Map();

function summarizeCsv(file) {
  const st = fs.statSync(file);
  const key = `${file}:${st.size}:${st.mtimeMs}`;
  if (summaryCache.has(key)) return summaryCache.get(key);
  const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean);
  const head = (lines.shift() || '').split(',');
  const ix = (k) => head.indexOf(k);
  const s = { units: 0, ok: 0, reject: 0, packets: 0, notSignalled: 0 };
  for (const l of lines) {
    const c = l.split(',');
    s.units++;
    s.packets += Number(c[ix('packet_count')]) || 0;
    if (c[ix('pulse')] === 'ok') s.ok++; else s.reject++;
    if (ix('output') >= 0 && ['lost', 'expired', 'stopped'].includes(c[ix('output')])) s.notSignalled++;
  }
  if (summaryCache.size > 500) summaryCache.clear();
  summaryCache.set(key, s);
  return s;
}

function firstLogLine(file) {
  try {
    const fd = fs.openSync(file, 'r');
    const buf = Buffer.alloc(1024);
    const n = fs.readSync(fd, buf, 0, 1024, 0);
    fs.closeSync(fd);
    const line = buf.subarray(0, n).toString('utf8').split('\n')[0];
    const m = /started: (.*?) \|/.exec(line);
    return m ? m[1] : null;
  } catch { return null; }
}

function listRuns(limit = 200) {
  const runs = new Map();
  for (const n of fs.readdirSync(RESULTS_DIR)) {
    const m = RUN_FILE.exec(n);
    if (!m) continue;
    const id = `${m[1]}_${m[2] || ''}`;
    const e = runs.get(id) || { id, stamp: m[1], pipeline: m[2] || null };
    e[m[3]] = n;
    runs.set(id, e);
  }
  return [...runs.values()].sort((a, b) => (a.stamp < b.stamp ? 1 : -1)).slice(0, limit).map((e) => {
    const p = e.pipeline && pipeline(e.pipeline);
    const out = { ...e, pipelineName: p ? p.name : (e.pipeline || 'Bag line (older run)'), unit: p ? p.unit : 'bag',
                  live: !!(run && run.csv && path.basename(run.csv) === e.csv && runActive()) };
    try { if (e.csv) Object.assign(out, summarizeCsv(path.join(RESULTS_DIR, e.csv)), { size: fs.statSync(path.join(RESULTS_DIR, e.csv)).size }); } catch {}
    if (e.log) out.source = firstLogLine(path.join(RESULTS_DIR, e.log));
    return out;
  });
}

// ---------------------------------------------------------------- system health
const hashCache = new Map();
function sha256(file) {
  return new Promise((resolve) => {
    let st;
    try { st = fs.statSync(file); } catch { return resolve(null); }
    const key = `${file}:${st.size}:${st.mtimeMs}`;
    if (hashCache.has(key)) return resolve(hashCache.get(key));
    const h = crypto.createHash('sha256');
    fs.createReadStream(file).on('data', (d) => h.update(d)).on('error', () => resolve(null)).on('end', () => {
      const v = { sha256: h.digest('hex'), size: st.size, mtime: st.mtimeMs };
      hashCache.set(key, v);
      resolve(v);
    });
  });
}

async function systemInfo() {
  let disk = null;
  try { const s = fs.statfsSync(RESULTS_DIR); disk = { free: s.bavail * s.bsize, total: s.blocks * s.bsize }; } catch {}
  const models = [];
  for (const p of pipes.pipelines) {
    if (!p.model_file) continue;
    models.push({ pipeline: p.id, name: p.model.name, file: p.model_file, ...(await sha256(path.join(APP_DIR, p.model_file)) || { missing: true }) });
  }
  const s = run && run.stats;
  return {
    host: pipes.host, hostname: os.hostname(), platform: `${os.type()} ${os.release()} ${os.arch()}`, node: process.version,
    python: pythonCmd(), uptime: os.uptime(), appUptime: process.uptime(), load: os.loadavg(), cpus: os.cpus().length,
    mem: { total: os.totalmem(), free: os.freemem(), rss: process.memoryUsage().rss }, temp: readTemp(), disk,
    app: { title: APP_TITLE, testMode: TEST_MODE, rotate: ROTATE || null, port: PORT },
    config: { valid: pipes.valid, errors: pipes.errors, checkedAt: pipes.checkedAt || null }, models,
    run: run ? { status: run.status, pipeline: run.pipeline, label: run.label, restarts: run.restarts,
                 fps: s ? s.fps : null, lag: s ? s.lag_s : null, rs232: s ? s.rs232 || null : null,
                 counters: run.counters(), outputs: run.totals.outputs, pulses: run.info.pulses, serial: run.info.serial || null }
      : null,
  };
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

function serveStatic(res, file) {
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); return res.end('not found'); }
    res.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-cache' });
    res.end(data);
  });
}

function sendFile(res, file, type) {
  if (!fs.existsSync(file)) return json(res, 404, { error: 'not found' });
  res.writeHead(200, { 'Content-Type': type, 'Content-Disposition': `attachment; filename="${path.basename(file)}"` });
  return fs.createReadStream(file).pipe(res);
}

// ---------------------------------------------------------------- routes
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const route = `${req.method} ${url.pathname}`;
  try {
    if (req.method === 'GET' && STATIC[url.pathname]) return serveStatic(res, path.join(PUBLIC_DIR, STATIC[url.pathname]));
    switch (route) {
      case 'GET /api/state':
        return json(res, 200, publicState());

      case 'GET /api/pipelines':
        if (url.searchParams.get('refresh') === '1') await checkPipelines();
        return json(res, 200, publicPipelines());

      case 'POST /api/pipeline': {
        const body = await readJson(req);
        return json(res, 200, await selectPipeline(String(body.id || '')));
      }

      case 'GET /api/files': {
        const p = pipeline(activeId());
        return json(res, 200, { files: listUploads(), sample: !!(p && p.sample_available), sampleNote: p ? p.sample_note : null });
      }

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

      case 'GET /api/csv':
        if (!run || !run.csv) return json(res, 404, { error: 'no results yet' });
        return sendFile(res, run.csv, 'text/csv');

      case 'GET /api/log': // this run's log file (health every minute, reconnects, rejects)
        if (!run || !run.logFile) return json(res, 404, { error: 'no run log yet' });
        return sendFile(res, run.logFile, 'text/plain; charset=utf-8');

      case 'GET /api/runs':
        return json(res, 200, { runs: listRuns() });

      case 'GET /api/runs/file': { // one run's CSV or log, by name only (no paths)
        const name = path.basename(String(url.searchParams.get('name') || ''));
        if (!RUN_FILE.test(name)) return json(res, 400, { error: 'not a run file' });
        return sendFile(res, path.join(RESULTS_DIR, name), name.endsWith('.csv') ? 'text/csv' : 'text/plain; charset=utf-8');
      }

      case 'GET /api/system':
        return json(res, 200, await systemInfo());

      case 'GET /api/events': {
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
        res.write(`event: state\ndata: ${JSON.stringify(publicState())}\n\n`);
        res.write(`event: pipelines\ndata: ${JSON.stringify(publicPipelines())}\n\n`);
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

checkPipelines().then(() => {
  server.listen(PORT, '0.0.0.0', () => {
    const a = pipeline(activeId());
    console.log(`IndusOpticAI UI on http://0.0.0.0:${PORT} | host ${pipes.host} | active pipeline ${a ? a.id : 'none'}`);
    const last = loadLastRun();
    if (process.env.NO_RESUME !== '1' && last && last.active && last.opts && last.opts.kind === 'stream') {
      console.log('resuming the stream run that was active when the service stopped');
      startRun(last.opts, { resumed: true }).catch((e) => console.error('cannot resume:', e.message));
    }
  });
});
