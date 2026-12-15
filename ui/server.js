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
const readline = require('readline');
const { spawn } = require('child_process');

const APP_DIR = path.resolve(__dirname, '..');
const PUBLIC_DIR = path.join(__dirname, 'public');
const UPLOAD_DIR = path.join(APP_DIR, 'uploads');
const RESULTS_DIR = path.join(APP_DIR, 'results');
const SAMPLE = path.join(APP_DIR, 'sample', 'sample_h264.mp4');
const PORT = Number(process.env.PORT || 8080);
const VIDEO_EXT = new Set(['.mp4', '.mov', '.mkv', '.avi', '.m4v', '.ts', '.webm', '.h264', '.h265', '.hevc']);
const MAX_UPLOAD = 4 * 1024 ** 3; // 4 GiB

fs.mkdirSync(UPLOAD_DIR, { recursive: true });
fs.mkdirSync(RESULTS_DIR, { recursive: true });

// ---------------------------------------------------------------- state shared with the page
let run = null;            // the current or last counting run
let lastFrame = null;      // newest annotated JPEG
const logLines = [];
const sseClients = new Set();
const mjpegClients = new Set();

function broadcast(event, data) {
  const msg = `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
  for (const res of sseClients) res.write(msg);
}

function log(line) {
  line = String(line).replace(/\/\/[^\s/@]*@/g, '//***@'); // never show stream passwords
  logLines.push(line);
  if (logLines.length > 300) logLines.shift();
  broadcast('log', { line });
}

function publicState() {
  if (!run) return { status: 'idle' };
  return {
    status: run.status, kind: run.kind, label: run.label, startedAt: run.startedAt, endedAt: run.endedAt,
    info: run.info, stats: run.stats, bags: run.bags, summary: run.summary, error: run.error,
    csv: run.csv ? path.basename(run.csv) : null,
  };
}

function setStatus(status, extra = {}) {
  Object.assign(run, { status }, extra);
  broadcast('state', publicState());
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
    return { source: url, label: url.replace(/\/\/[^\s/@]*@/, '//***@') };
  }
  throw new Error('unknown source');
}

function stopRun() {
  return new Promise((resolve) => {
    if (!run || !run.proc || run.proc.exitCode !== null || run.proc.signalCode) return resolve();
    run.stopRequested = true;
    const proc = run.proc;
    const killer = setTimeout(() => proc.kill('SIGKILL'), 8000);
    proc.once('exit', () => { clearTimeout(killer); resolve(); });
    proc.kill('SIGTERM');
  });
}

async function startRun(opts) {
  const { source, label } = resolveSource(opts);
  const expected = Math.max(1, Math.min(500, parseInt(opts.expected, 10) || 30));
  await stopRun();

  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 15);
  const csv = path.join(RESULTS_DIR, `run_${stamp}.csv`);
  const args = ['rk_count.py', '--source', source, '--events', '--view-fd', '3', '--csv', csv,
                '--expected', String(expected)];
  if (opts.realtime !== false && opts.kind !== 'stream') args.push('--realtime');
  if (opts.pulses === false) args.push('--serial', 'none');

  lastFrame = null;
  logLines.length = 0;
  const proc = spawn(path.join(APP_DIR, 'py.sh'), args, { cwd: APP_DIR, stdio: ['ignore', 'pipe', 'pipe', 'pipe'] });
  run = { proc, kind: opts.kind, label, csv, startedAt: Date.now(), status: 'starting', bags: [], stats: null,
          info: { expected, pulses: opts.pulses !== false }, summary: null, error: null };
  const thisRun = run;
  broadcast('state', publicState());
  log(`started: ${label}`);

  readFrames(proc.stdio[3]);
  readline.createInterface({ input: proc.stdout }).on('line', (line) => {
    if (!line.startsWith('{')) return log(line);
    let ev;
    try { ev = JSON.parse(line); } catch { return log(line); }
    if (thisRun !== run) return;
    if (ev.type === 'start') {
      Object.assign(run.info, { fps: ev.fps, serial: ev.serial, okPin: ev.ok_pin, rejectPin: ev.reject_pin });
      setStatus('running');
    } else if (ev.type === 'stats') {
      run.stats = ev;
      broadcast('stats', ev);
    } else if (ev.type === 'bag') {
      run.bags.push(ev);
      broadcast('bag', ev);
    } else if (ev.type === 'done') {
      run.summary = ev;
    } else if (ev.type === 'error') {
      run.error = ev.message;
      log(ev.message);
    }
  });
  readline.createInterface({ input: proc.stderr }).on('line', log);

  proc.on('exit', (code, signal) => {
    if (thisRun !== run) return;
    run.endedAt = Date.now();
    if (run.stopRequested) setStatus('stopped');
    else if (code === 0) setStatus('finished');
    else setStatus('error', { error: run.error || lastError() || `counter exited (${signal || code})` });
    log(`counter ended: ${run.status}`);
  });
  proc.on('error', (e) => setStatus('error', { error: e.message }));
}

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
        req.on('close', () => mjpegClients.delete(res));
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

async function shutdown() {
  await stopRun();
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);

server.listen(PORT, '0.0.0.0', () => console.log(`IndusOpticAI UI on http://0.0.0.0:${PORT}`));
