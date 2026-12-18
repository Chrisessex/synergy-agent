#!/usr/bin/env python3
"""Synergy Agent 实时协作工作台（本地轻量观察窗）。"""
from __future__ import annotations

import argparse
import ctypes
import glob
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from typing import Any, Optional

DEFAULT_PORT = 18765
DEFAULT_IDLE_EXIT = 1800
MAX_LOG_BYTES = 65536
RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def config_dir() -> str:
    cfg = os.environ.get("SYNERGY_AGENT_CONFIG") or os.environ.get("AGENT_CAST_CONFIG") or os.path.expanduser("~/.config/synergy-agent/config.json")
    return os.path.dirname(os.path.realpath(cfg))


def runs_dir() -> str:
    return os.path.join(config_dir(), "runs")


def default_port() -> int:
    raw = os.environ.get("SYNERGY_AGENT_MONITOR_PORT") or os.environ.get("AGENT_CAST_MONITOR_PORT", "")
    try:
        val = int(raw)
        if 1024 <= val <= 65535:
            return val
    except ValueError:
        pass
    return DEFAULT_PORT


def is_pid_alive(pid: Any) -> Optional[bool]:
    """Return True if process is running, False if definitely exited, None if unknown."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ERROR_INVALID_PARAMETER = 87
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            err = kernel32.GetLastError()
            if err == ERROR_INVALID_PARAMETER:
                return False
            return None
        try:
            code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return None
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None


def _reconcile_run(data: dict[str, Any], path: str) -> dict[str, Any]:
    if data.get("status") != "running":
        return data
    started_at = float(data.get("started_at") or 0.0)
    if time.time() - started_at < 2.0:
        return data
    alive = is_pid_alive(data.get("pid"))
    if alive is False:
        now = time.time()
        data["status"] = "error"
        data["finished_at"] = now
        data["duration_sec"] = max(0, int(now - started_at)) if started_at else 0
        if not data.get("error"):
            data["error"] = "后台进程已退出（未正常写入结束状态）"
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except OSError:
            pass
    return data


def load_runs() -> list[dict[str, Any]]:
    folder = runs_dir()
    if not os.path.isdir(folder):
        return []
    items: list[dict[str, Any]] = []
    for path in glob.glob(os.path.join(folder, "*.json")):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("run_id"):
                items.append(_reconcile_run(data, path))
        except (OSError, ValueError):
            continue
    items.sort(
        key=lambda r: (
            1 if r.get("status") == "running" else 0,
            float(r.get("started_at") or 0.0),
        ),
        reverse=True,
    )
    return items[:50]


def read_run_log(run_id: str) -> tuple[int, dict[str, Any]]:
    if not RUN_ID_RE.fullmatch(run_id):
        return 400, {"error": "invalid run_id"}
    meta_path = os.path.join(runs_dir(), f"{run_id}.json")
    if not os.path.isfile(meta_path):
        return 404, {"error": "run not found"}
    try:
        with open(meta_path, encoding="utf-8", errors="replace") as f:
            data = _reconcile_run(json.load(f), meta_path)
    except (OSError, ValueError):
        return 500, {"error": "failed to read run metadata"}
    log_path = data.get("log_path") or ""
    text = ""
    size = 0
    if isinstance(log_path, str) and log_path and os.path.isfile(log_path):
        try:
            size = os.path.getsize(log_path)
            with open(log_path, "rb") as lf:
                if size > MAX_LOG_BYTES:
                    lf.seek(size - MAX_LOG_BYTES)
                    raw = lf.read()
                    # skip partial leading utf-8 sequence if truncated mid-char
                    text = "...（日志过长，仅展示末尾 64KB）...\n" + raw.decode("utf-8", errors="replace")
                else:
                    text = lf.read().decode("utf-8", errors="replace")
            text = ANSI_RE.sub("", text)
        except OSError as err:
            text = f"[读取日志失败: {err}]"
    return 200, {
        "run_id": run_id,
        "status": data.get("status", "unknown"),
        "size": size,
        "text": text,
    }


def open_workbench_window(url: str) -> bool:
    """Open compact app-mode Edge/Chrome window on Windows, falling back to default browser."""
    if os.name == "nt":
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        for exe in candidates:
            if exe and os.path.isfile(exe):
                try:
                    subprocess.Popen(
                        [exe, f"--app={url}", "--window-size=1080,740"],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags,
                        close_fds=True,
                    )
                    return True
                except OSError:
                    continue
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Synergy Agent · 实时协作工作台</title>
<style>
  :root {
    --bg: #f6f7f9;
    --surface: #ffffff;
    --surface-2: #f1f4f8;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --primary: #2563eb;
    --primary-soft: #eff6ff;
    --green: #16a34a;
    --green-soft: #dcfce7;
    --amber: #d97706;
    --amber-soft: #fef3c7;
    --red: #dc2626;
    --red-soft: #fee2e2;
    --purple: #7c3aed;
    --purple-soft: #f3e8ff;
    --console-bg: #0f172a;
    --console-text: #e2e8f0;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    background: var(--bg);
    color: var(--text);
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }
  header {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 12px 18px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-shrink: 0;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .brand-title {
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.2px;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    background: var(--surface-2);
    color: var(--muted);
  }
  .badge.running { background: var(--primary-soft); color: var(--primary); }
  .badge.done { background: var(--green-soft); color: var(--green); }
  .badge.error { background: var(--red-soft); color: var(--red); }
  .badge.guardrail { background: var(--amber-soft); color: var(--amber); }
  .badge.ds { background: var(--purple-soft); color: var(--purple); }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: currentColor;
  }
  .dot.pulse {
    animation: pulse 1.4s infinite ease-in-out;
  }
  @keyframes pulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.4; transform: scale(0.8); }
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .filter-btn, .action-btn {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
    padding: 5px 11px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: all .15s;
  }
  .filter-btn:hover, .action-btn:hover { border-color: #cbd5e1; color: var(--text); }
  .filter-btn.active { background: var(--text); color: #fff; border-color: var(--text); }
  .action-btn.on { background: var(--primary-soft); color: var(--primary); border-color: #bfdbfe; }
  main {
    display: grid;
    grid-template-columns: 330px 1fr;
    flex: 1;
    min-height: 0;
  }
  .sidebar {
    background: var(--surface);
    border-right: 1px solid var(--border);
    overflow-y: auto;
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .run-card {
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    cursor: pointer;
    background: var(--surface);
    transition: all .15s;
  }
  .run-card:hover { border-color: #94a3b8; }
  .run-card.selected {
    border-color: var(--primary);
    background: var(--primary-soft);
    box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.15);
  }
  .card-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    margin-bottom: 6px;
  }
  .scene-name {
    font-size: 13px;
    font-weight: 700;
    color: var(--text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .card-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    font-size: 11px;
    color: var(--muted);
    margin-bottom: 6px;
  }
  .card-preview {
    font-size: 12px;
    color: #475569;
    line-height: 1.45;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .detail {
    padding: 16px 20px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
    min-width: 0;
  }
  .panel {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
  }
  .detail-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }
  .detail-title {
    font-size: 17px;
    font-weight: 700;
    margin: 0 0 6px 0;
  }
  .meta-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 8px 14px;
    margin-top: 10px;
    font-size: 12px;
  }
  .meta-item span { color: var(--muted); }
  .meta-item strong { color: var(--text); font-weight: 600; word-break: break-all; }
  .section-title {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.4px;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  pre.brief-box, pre.answer-box {
    margin: 0;
    white-space: pre-wrap;
    word-break: break-word;
    font-family: inherit;
    font-size: 13px;
    line-height: 1.6;
    color: var(--text);
  }
  .console-wrap {
    display: flex;
    flex-direction: column;
    min-height: 240px;
    flex: 1;
  }
  pre.console {
    margin: 0;
    background: var(--console-bg);
    color: var(--console-text);
    border-radius: 10px;
    padding: 12px 14px;
    font-family: Consolas, "Cascadia Mono", "Courier New", monospace;
    font-size: 12px;
    line-height: 1.55;
    white-space: pre-wrap;
    word-break: break-word;
    min-height: 220px;
    max-height: 360px;
    overflow-y: auto;
  }
  .empty {
    text-align: center;
    color: var(--muted);
    padding: 48px 20px;
    font-size: 13px;
  }
  @media (max-width: 820px) {
    main { grid-template-columns: 1fr; grid-template-rows: 220px 1fr; }
    .sidebar { border-right: none; border-bottom: 1px solid var(--border); }
  }
</style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="brand-title">Synergy Agent · 实时协作工作台</div>
      <span id="running-pill" class="badge">加载中…</span>
    </div>
    <div class="toolbar">
      <button class="filter-btn active" data-filter="all">全部</button>
      <button class="filter-btn" data-filter="running">进行中</button>
      <button class="filter-btn" data-filter="done">已完成</button>
      <button class="filter-btn" data-filter="error">异常</button>
      <button id="autoscroll-btn" class="action-btn on">日志自动滚动: 开</button>
      <button id="refresh-btn" class="action-btn">立即刷新</button>
    </div>
  </header>
  <main>
    <aside id="sidebar" class="sidebar"></aside>
    <section id="detail" class="detail">
      <div class="empty">等待任务派发… 当你在 Antigravity 里点名调用 GPT 或 DeepSeek 时，这里会实时显示执行进度。</div>
    </section>
  </main>
<script>
const state = {
  runs: [],
  selectedId: null,
  filter: 'all',
  autoScroll: true,
  lastLogText: '',
  lastLogRunId: null,
};

function fmtDuration(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const m = String(Math.floor(sec / 60)).padStart(2, '0');
  const s = String(sec % 60).padStart(2, '0');
  return `${m}:${s}`;
}

function fmtTime(ts) {
  if (!ts) return '-';
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString('zh-CN', { hour12: false });
}

function statusBadge(status) {
  if (status === 'running') return '<span class="badge running"><span class="dot pulse"></span>进行中</span>';
  if (status === 'done') return '<span class="badge done">已完成</span>';
  if (status === 'guardrail') return '<span class="badge guardrail">触发护栏</span>';
  return '<span class="badge error">异常</span>';
}

function escapeHtml(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

function renderSidebar() {
  const sidebar = document.getElementById('sidebar');
  const filtered = state.runs.filter(r => {
    if (state.filter === 'all') return true;
    if (state.filter === 'error') return r.status === 'error' || r.status === 'guardrail';
    return r.status === state.filter;
  });

  const runningCount = state.runs.filter(r => r.status === 'running').length;
  const pill = document.getElementById('running-pill');
  if (runningCount > 0) {
    pill.className = 'badge running';
    pill.innerHTML = `<span class="dot pulse"></span>${runningCount} 个任务进行中`;
  } else {
    pill.className = 'badge';
    pill.textContent = `共 ${state.runs.length} 条记录`;
  }

  if (!filtered.length) {
    sidebar.innerHTML = '<div class="empty">当前筛选下暂无任务</div>';
    return;
  }

  if (!state.selectedId || !filtered.some(r => r.run_id === state.selectedId)) {
    state.selectedId = filtered[0].run_id;
  }

  const now = Date.now() / 1000;
  sidebar.innerHTML = filtered.map(r => {
    const elapsed = r.status === 'running' ? (now - (r.started_at || now)) : (r.duration_sec || 0);
    const who = r.member_short || r.member || '-';
    const model = r.model || '默认模型';
    return `
      <div class="run-card ${r.run_id === state.selectedId ? 'selected' : ''}" data-id="${escapeHtml(r.run_id)}">
        <div class="card-top">
          <div class="scene-name">${escapeHtml(r.scene_name || r.scene)}</div>
          ${statusBadge(r.status)}
        </div>
        <div class="card-meta">
          <span>${escapeHtml(who)} · ${escapeHtml(model)}</span>
          <span class="elapsed" data-start="${r.started_at || 0}" data-status="${r.status}" data-dur="${r.duration_sec || 0}">${fmtDuration(elapsed)}</span>
        </div>
        <div class="card-preview">${escapeHtml(r.task_preview || '')}</div>
      </div>
    `;
  }).join('');

  sidebar.querySelectorAll('.run-card').forEach(el => {
    el.onclick = () => {
      state.selectedId = el.dataset.id;
      state.lastLogText = '';
      renderSidebar();
      renderDetail(true);
    };
  });
}

function renderDetail(forceLog = false) {
  const detail = document.getElementById('detail');
  const run = state.runs.find(r => r.run_id === state.selectedId);
  if (!run) {
    detail.innerHTML = '<div class="empty">请选择左侧任务查看进度与日志。</div>';
    return;
  }

  const existingId = detail.dataset.runId;
  const existingStatus = detail.dataset.status;
  if (existingId !== run.run_id || existingStatus !== run.status) {
    const now = Date.now() / 1000;
    const elapsed = run.status === 'running' ? (now - (run.started_at || now)) : (run.duration_sec || 0);
    detail.dataset.runId = run.run_id;
    detail.dataset.status = run.status;
    detail.innerHTML = `
      <div class="panel">
        <div class="detail-head">
          <div>
            <h2 class="detail-title">${escapeHtml(run.scene_name || run.scene)}（${escapeHtml(run.scene)}）</h2>
            <div>
              ${statusBadge(run.status)}
              <span class="badge ${run.member === 'dsh' ? 'ds' : ''}">${escapeHtml(run.member_short || run.member)}</span>
              <span class="badge">${escapeHtml(run.model || '默认模型')} · 深度 ${escapeHtml(run.effort || '默认')}</span>
            </div>
          </div>
          <div style="text-align:right;font-size:12px;color:var(--muted);">
            <div>开始：${fmtTime(run.started_at)}</div>
            <div>耗时：<strong id="detail-elapsed">${fmtDuration(elapsed)}</strong></div>
          </div>
        </div>
        <div class="meta-grid">
          <div class="meta-item"><span>工作目录：</span><strong>${escapeHtml(run.folder || '-')}</strong></div>
          <div class="meta-item"><span>会话 ID：</span><strong>${escapeHtml(run.session || '执行后生成')}</strong></div>
          <div class="meta-item"><span>日志文件：</span><strong>${escapeHtml(run.log_path || '-')}</strong></div>
        </div>
      </div>
      <div class="panel">
        <div class="section-title"><span>派发任务摘要</span></div>
        <pre class="brief-box">${escapeHtml(run.task_preview || '（无）')}</pre>
      </div>
      <div class="panel console-wrap">
        <div class="section-title">
          <span>实时执行日志</span>
          <span id="log-hint" style="font-weight:500;">${run.status === 'running' ? '每秒自动刷新' : '已定格'}</span>
        </div>
        <pre id="console-log" class="console">正在加载日志…</pre>
      </div>
      ${run.answer_preview || run.error ? `
      <div class="panel">
        <div class="section-title"><span>${run.error ? '错误信息' : '返回结果摘要'}</span></div>
        <pre class="answer-box">${escapeHtml(run.error || run.answer_preview || '')}</pre>
      </div>` : ''}
    `;
    forceLog = true;
  }

  if (forceLog || run.status === 'running') {
    fetchLog(run.run_id);
  }
}

async function fetchLog(runId) {
  try {
    const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/log`);
    if (!res.ok) return;
    const data = await res.json();
    const box = document.getElementById('console-log');
    if (!box) return;
    const text = data.text || '（模型正在初始化，暂无输出…）';
    if (state.lastLogRunId !== runId || state.lastLogText !== text) {
      box.textContent = text;
      state.lastLogRunId = runId;
      state.lastLogText = text;
      if (state.autoScroll) {
        box.scrollTop = box.scrollHeight;
      }
    }
  } catch (_) {}
}

async function pollRuns() {
  try {
    const res = await fetch('/api/runs');
    if (!res.ok) return;
    const data = await res.json();
    state.runs = data.runs || [];
    renderSidebar();
    renderDetail(false);
  } catch (_) {}
}

function tickTimers() {
  const now = Date.now() / 1000;
  document.querySelectorAll('.elapsed').forEach(el => {
    if (el.dataset.status === 'running') {
      el.textContent = fmtDuration(now - Number(el.dataset.start || now));
    }
  });
  const run = state.runs.find(r => r.run_id === state.selectedId);
  const det = document.getElementById('detail-elapsed');
  if (run && det && run.status === 'running') {
    det.textContent = fmtDuration(now - (run.started_at || now));
  }
}

document.querySelectorAll('.filter-btn').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    state.filter = btn.dataset.filter;
    renderSidebar();
    renderDetail(true);
  };
});

document.getElementById('autoscroll-btn').onclick = function() {
  state.autoScroll = !state.autoScroll;
  this.classList.toggle('on', state.autoScroll);
  this.textContent = `日志自动滚动: ${state.autoScroll ? '开' : '关'}`;
};

document.getElementById('refresh-btn').onclick = () => {
  pollRuns();
  if (state.selectedId) fetchLog(state.selectedId);
};

pollRuns();
setInterval(pollRuns, 1200);
setInterval(tickTimers, 1000);
</script>
</body>
</html>
"""


class MonitorState:
    def __init__(self, port: int, idle_exit: int) -> None:
        self.port = port
        self.idle_exit = idle_exit
        self.last_client_ping = 0.0
        self.last_activity = time.time()
        self.lock = threading.Lock()


def make_handler(state: MonitorState) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/status":
                runs = load_runs()
                running_count = sum(1 for r in runs if r.get("status") == "running")
                with state.lock:
                    client_active = (time.time() - state.last_client_ping) < 12.0
                    if running_count > 0:
                        state.last_activity = time.time()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "pid": os.getpid(),
                        "port": state.port,
                        "client_active": client_active,
                        "running_count": running_count,
                    },
                )
                return

            if path == "/api/runs":
                runs = load_runs()
                now = time.time()
                with state.lock:
                    state.last_client_ping = now
                    state.last_activity = now
                self._send_json(200, {"runs": runs})
                return

            if path.startswith("/api/runs/") and path.endswith("/log"):
                run_id = urllib.parse.unquote(path[len("/api/runs/") : -len("/log")])
                code, payload = read_run_log(run_id)
                self._send_json(code, payload)
                return

            self._send_json(404, {"error": "not found"})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Synergy Agent 实时协作工作台")
    parser.add_argument("--port", type=int, default=default_port())
    parser.add_argument("--idle-exit", type=int, default=DEFAULT_IDLE_EXIT)
    parser.add_argument("--open", action="store_true", help="启动时自动打开观察窗")
    args = parser.parse_args()

    state = MonitorState(port=args.port, idle_exit=args.idle_exit)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    server.daemon_threads = True

    if args.open:
        threading.Timer(0.25, lambda: open_workbench_window(f"http://127.0.0.1:{args.port}/")).start()

    if args.idle_exit > 0:
        def idle_watchdog() -> None:
            while True:
                time.sleep(15)
                runs = load_runs()
                running_count = sum(1 for r in runs if r.get("status") == "running")
                with state.lock:
                    if running_count > 0:
                        state.last_activity = time.time()
                    idle = time.time() - state.last_activity
                if running_count == 0 and idle >= args.idle_exit:
                    server.shutdown()
                    return

        threading.Thread(target=idle_watchdog, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
