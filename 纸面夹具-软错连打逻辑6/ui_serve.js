#!/usr/bin/env node
/*
 * ui_serve.js — 软错连打逻辑6 · UI 同源链静态/代理服务器（重建件）
 *
 * 职责（与题面夹具原始 ui_serve.js 同口径）：
 *   1. 静态服务 /workspace/frontend/dist 构建产物（React SPA，含 index-*.js 双按钮文案）；
 *   2. 把 /api/ 原样反向代理到独立演示库后端 http://127.0.0.1:12701
 *      （SPAREMAP_DB=/tmp/ui-demo/sparemap.db，与 12700 权威库完全隔离）；
 *   3. 不启动浏览器：ui_proxy_crosscheck.py / render_shots.py 按 Io.jsx 按钮真实
 *      请求体经本链发请求，完成 UI 入口对拍与固定口径图采集。
 *
 * 零依赖（Node 内置 http/fs/path）。用法：node ui_serve.js [port] [upstream]
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = Number(process.argv[2] || 7700);
const UPSTREAM = process.argv[3] || 'http://127.0.0.1:12701';
const DIST = '/workspace/frontend/dist';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.map': 'application/json; charset=utf-8',
};

function proxyApi(req, res) {
  const url = new URL(req.url, UPSTREAM);
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    const body = Buffer.concat(chunks);
    const headers = { ...req.headers };
    delete headers.host;
    headers['x-forwarded-host'] = req.headers.host || '';
    headers['x-forwarded-proto'] = 'http';
    const proxyReq = http.request(
      {
        protocol: url.protocol,
        hostname: url.hostname,
        port: url.port || (url.protocol === 'https:' ? 443 : 80),
        path: url.pathname + url.search,
        method: req.method,
        headers,
      },
      (proxyRes) => {
        res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
        proxyRes.pipe(res);
      },
    );
    proxyReq.on('error', (e) => {
      res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ detail: `ui_serve proxy error: ${e.message}` }));
    });
    if (body.length) proxyReq.write(body);
    proxyReq.end();
  });
  req.on('error', () => { try { res.writeHead(400); res.end(); } catch {} });
}

function serveStatic(req, res) {
  const urlPath = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
  let rel = urlPath === '/' ? '/index.html' : urlPath;
  let filePath = path.normalize(path.join(DIST, rel));
  if (!filePath.startsWith(DIST + path.sep) && filePath !== DIST) {
    res.writeHead(403); res.end('forbidden'); return;
  }
  fs.stat(filePath, (err, st) => {
    if (!err && st.isFile()) {
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(filePath).pipe(res);
      return;
    }
    // SPA 回退 index.html
    const index = path.join(DIST, 'index.html');
    fs.readFile(index, (e, data) => {
      if (e) { res.writeHead(404); res.end('dist index.html missing'); return; }
      res.writeHead(200, { 'Content-Type': MIME['.html'] });
      res.end(data);
    });
  });
}

const server = http.createServer((req, res) => {
  const t = new Date().toISOString();
  if (req.url.startsWith('/api/') || req.url === '/api') {
    console.log(`${t} PROXY ${req.method} ${req.url} -> ${UPSTREAM}`);
    proxyApi(req, res);
  } else {
    console.log(`${t} STATIC ${req.method} ${req.url}`);
    serveStatic(req, res);
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`ui_serve listening on http://127.0.0.1:${PORT} (dist=${DIST}, api proxy -> ${UPSTREAM})`);
});

process.on('SIGTERM', () => server.close(() => process.exit(0)));
process.on('SIGINT', () => server.close(() => process.exit(0)));
