#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity SessionStart hook: 自动执行 `python tools/epindex/epindex.py build --auto`，
并将结果按 Antigravity hooks 协议以 systemMessage 注入新会话上下文。

等价于仓库 .claude/settings.json 里的 Claude Code SessionStart hook 与
.dsh-bundles/epindex-hook 的 DSH hook。
"""
import json
import os
import subprocess
import sys
import time

SCRIPT_REL = os.path.join("tools", "epindex", "epindex.py")
ARGS = ["build", "--auto"]
TIMEOUT_SEC = 110
MAX_CHARS = 4000


def clip(text: str, max_chars: int = MAX_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    half = (max_chars - 24) // 2
    return f"{text[:half]}\n…（已截断 {len(text) - max_chars + 24} 字符）…\n{text[-half:]}"


def resolve_root(payload: dict) -> str:
    candidates = []
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        candidates.append(cwd)
    wpaths = payload.get("workspacePaths")
    if isinstance(wpaths, list):
        candidates.extend(p for p in wpaths if isinstance(p, str) and p)
    # 兜底：基于 .agents/hooks/epindex_session_start.py 回溯两级到仓库根
    candidates.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    for root in candidates:
        if os.path.isfile(os.path.join(root, SCRIPT_REL)):
            return root
    return ""


def emit(message: str = "") -> None:
    if message:
        out = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": message,
                    }
                }
            ]
        }
    else:
        out = {}
    # 使用纯 ASCII 转义的合法 JSON，彻底避免 Windows 管道编码差异导致的中文乱码
    sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
    sys.stdout.flush()


def main() -> None:
    payload = {}
    try:
        raw = sys.stdin.read()
        if raw.strip():
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                payload = parsed
    except Exception:
        payload = {}

    root = resolve_root(payload)
    if not root:
        emit()
        return

    cmd_display = "python tools/epindex/epindex.py build --auto"
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    started = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(root, SCRIPT_REL), *ARGS],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired as e:
        duration_ms = int((time.monotonic() - started) * 1000)
        parts = [p for p in (e.stdout, e.stderr) if p]
        output = clip("\n".join(parts).strip())
        emit(
            f"[epindex-hook] `{cmd_display}` 执行超时（>{TIMEOUT_SEC}s，{duration_ms}ms）。\n"
            f"{output or '（无输出）'}\n"
            "请按 AGENTS.md 手动执行 `python tools/epindex/epindex.py card --pending`。"
        )
        return
    except Exception as e:
        emit(
            f"[epindex-hook] `{cmd_display}` 启动失败（{e}）。\n"
            "请按 AGENTS.md 手动执行 `python tools/epindex/epindex.py card --pending`。"
        )
        return

    duration_ms = int((time.monotonic() - started) * 1000)
    output = clip("\n".join(p for p in (proc.stdout, proc.stderr) if p).strip())

    if proc.returncode != 0:
        emit(
            f"[epindex-hook] `{cmd_display}` 执行失败（exit {proc.returncode}，{duration_ms}ms）。\n"
            f"{output or '（无输出）'}\n"
            "请按 AGENTS.md 手动执行 `python tools/epindex/epindex.py card --pending`。"
        )
        return

    if not output:
        emit(
            f"[epindex-hook] 已执行 `{cmd_display}`（{duration_ms}ms）："
            "索引为最新，功能卡与代码一致，无需处理。"
        )
    else:
        emit(f"[epindex-hook] `{cmd_display}` 输出（{duration_ms}ms）：\n{output}")


if __name__ == "__main__":
    main()
