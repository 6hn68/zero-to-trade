#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ai_agent.py — A thin AI layer over the 15 original business scripts.
ai_agent.py — 给原有 15 个业务脚本加一层薄薄的 AI。

What it does / 它是干什么的：
  1. Planning: ask DeepSeek for a short step plan (a JSON list of steps),
     print the plan so you can see it before anything runs.
     先让模型出一个简短步骤计划（JSON 步骤列表），执行前把计划打印出来给你看。
  2. Tool use: run each step by calling the existing scripts as tools
     (python3 scripts/<tool>.py ...) through subprocess, capture stdout,
     and pass a tool's error back verbatim instead of swallowing it.
     按计划把现有脚本当工具调（subprocess 跑 python3 scripts/<工具>.py），
     抓 stdout，工具报错原样带回，不静默吞掉。
  3. Memory: remember progress per client in a local JSON file
     (default private/ai_memory.json, gitignored, never committed).
     按客户记往来进度，存在本地 JSON（默认 private/ai_memory.json，
     已被 .gitignore 挡住，绝不进仓库）。

Off by default / 默认关闭：
  Without --ai the script prints one short note and exits 0. It never
  goes online, never needs a key, and changes nothing.
  不加 --ai 时只打印一句简短说明就正常退出（exit 0），不联网、不要密钥、
  什么也不改。

When enabled / 开启后：
  Model: deepseek-flash, called with stdlib urllib only (no dependencies).
  The API key is read ONLY from the environment variable
  ZERO_TO_TRADE_DEEPSEEK_API_KEY and is never printed to logs or output.
  模型 deepseek-flash，只用标准库 urllib 直连；密钥只从环境变量
  ZERO_TO_TRADE_DEEPSEEK_API_KEY 读，绝不打进日志或输出。

  Set the key like this / 密钥这样设（shell 里设，别写进文件）：
      export ZERO_TO_TRADE_DEEPSEEK_API_KEY="your-key-here"

Safety / 安全：
  * This script only drafts and runs the local tools. It never sends
    any external message by itself — every draft still needs a human
    to approve before it goes out.
    本脚本只起草和跑本地工具，绝不自己对外发任何消息——草稿发出前
    仍需人工逐条批准。
  * Example data in this file is fictional. Never put real company
    names, prices, contacts, or personal data in it.
    本文件里的示例数据全部虚构，绝不放真实公司名、价格、联系方式
    或个人信息。

Usage / 用法：
  python3 scripts/ai_agent.py --goal "Score today's leads" --ai
  python3 scripts/ai_agent.py --goal "Draft outreach for the top lead" --ai --client "Sample Trading Co"
  python3 scripts/ai_agent.py --memory-list --client "Sample Trading Co"
  python3 scripts/ai_agent.py --memory-add "Sent first email" --client "Sample Trading Co"
  python3 scripts/ai_agent.py --memory-list
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# ---------------------------------------------------------------------------
# Constants / 常量
# ---------------------------------------------------------------------------

MODEL = "deepseek-flash"
API_URL = "https://api.deepseek.com/chat/completions"
API_KEY_ENV = "ZERO_TO_TRADE_DEEPSEEK_API_KEY"
DEFAULT_MODEL_TIMEOUT = 120  # seconds / 秒：模型请求超时（推理模型先想再答，30 秒常不够）
# deepseek-flash thinks before it answers, and the thinking tokens come
# out of max_tokens. Measured 2026-12-01: one short eval question used
# 752-2351 reasoning tokens; with max_tokens=300 the whole budget went
# to thinking and the visible reply was empty (finish_reason=length).
# deepseek-flash 先想后答，思考 token 也算在 max_tokens 里。2026-12-01 实测：
# 一道短题思考用了 752–2351 token；max_tokens=300 时预算全花在思考上，
# 可见回复为空（finish_reason=length）。所以给足 8000。
DEFAULT_MAX_TOKENS = 8000
DEFAULT_TOOL_TIMEOUT = 60  # seconds / 秒：单个工具超时
DEFAULT_MEMORY_NAME = "ai_memory.json"

# The 15 original business scripts, exposed to the model as tools.
# 原有 15 个业务脚本，作为工具暴露给模型（名字就是 scripts/ 下的文件名去掉 .py）。
TOOLS = {
    "lead_score": "Score leads from a CSV into T0-T3 tiers. / 线索 CSV 分级 T0-T3。",
    "market_rules": "Look up the market rule for one country. / 查一个国家的市场规则。",
    "outreach_gen": "Draft outreach messages (EN+ZH) for leads. / 给线索写建联文案（中英对照）。",
    "followup_plan": "Build a dated follow-up schedule for one tier. / 给某一级排带日期的跟进表。",
    "quote_engine": "Compute FOB/CIF quote ranges and concession steps. / 算 FOB/CIF 报价区间与让步阶梯。",
    "due_diligence": "Run an L1/L2/L3 background check on one company. / 给一家公司做 L1/L2/L3 背调。",
    "tire_pack": "Tyre specs + market -> GCC points and customs docs. / 轮胎规格+市场出 GCC 要点与清关单证。",
    "landed_cost": "FOB + freight + insurance -> CIF, then + duty -> DDP. / 到岸成本：FOB+运费+保险算 CIF，再加关税算 DDP。",
    "trade_show": "Turn trade-show business cards into a 24h follow-up plan. / 展会名片转 24 小时跟进计划。",
    "nudge": "Pick a nudge script (D3/D7/D14/D30 x 3 scenarios). / 取催单话术（D3/D7/D14/D30 × 三种场景）。",
    "anchor_price": "Competitor anchor prices + own cost -> three CIF anchors. / 竞品锚价+自家成本出三档 CIF 锚价。",
    "fast_path": "Seven-day fast path: show today's task or tick one off. / 七天快路径：看当天任务或打卡。",
    "daily_video_list": "Print today's 5-video shooting list. / 打今日 5 条视频拍摄清单。",
    "fulfillment_checklist": "Order-fulfilment checklist (PI -> deposit -> ... -> repeat order). / 订单交付核对清单。",
    "check_private_data": "Pre-submit self-check: scan for real customer data. / 提交前自查：扫真实客户数据。",
}


class AgentError(Exception):
    """A clear, user-facing failure: print the message, exit non-zero.
    一个说得清的失败：打印这条消息，非零退出，不崩、不静默。"""


def repo_root():
    # type: () -> Path
    """Repo root = parent of scripts/. / 仓库根目录 = scripts/ 的上一级。"""
    return Path(__file__).resolve().parent.parent


def default_memory_path():
    # type: () -> Path
    """Default memory file. private/ is gitignored (see .gitignore),
    so this file never shows up in git status.
    默认记忆文件。private/ 已被 .gitignore 挡住（见 .gitignore），
    所以这个文件永远不会出现在 git status 里。"""
    return repo_root() / "private" / DEFAULT_MEMORY_NAME


# ---------------------------------------------------------------------------
# Planning / 计划
# ---------------------------------------------------------------------------

def build_plan_prompt(goal, tools):
    # type: (str, Dict[str, str]) -> str
    """Ask the model for a JSON step plan, nothing else.
    让模型只回一个 JSON 步骤计划，别的不回。"""
    lines = [
        "You are a trade assistant. The user goal is:",
        goal,
        "",
        "You have these tools (each is a local script, run as "
        "`python3 scripts/<tool>.py <args>`):",
    ]
    for name in sorted(tools):
        lines.append("- %s: %s" % (name, tools[name]))
    lines.extend([
        "",
        "Reply with JSON ONLY, no other text, in exactly this shape:",
        '{"steps": [{"tool": "<tool name>", "args": ["<arg>", "..."], '
        '"why": "<one short sentence>"}, ...]}',
        "Rules: use only the tools listed above; args must be plain "
        "strings (flags like --format are separate args); keep it to "
        "at most 5 steps; if the goal cannot be done with these tools, "
        'reply {"steps": []}.',
    ])
    return "\n".join(lines)


def call_deepseek_full(messages, api_key, model=MODEL,
                       timeout=DEFAULT_MODEL_TIMEOUT,
                       max_tokens=DEFAULT_MAX_TOKENS, temperature=0.2):
    # type: (List[Dict[str, str]], str, str, int, int, float) -> Dict[str, Any]
    """One chat-completions call that also returns metered usage and the
    finish reason: {"content", "usage", "finish_reason"}. Same error
    rules as call_deepseek. An empty reply cut off by max_tokens
    (finish_reason "length", the budget spent on thinking) gets its own
    message, so it is never mistaken for a model that had nothing to say.
    调一次 chat completions，同时带回计量用量和结束原因。报错规则同
    call_deepseek。回复为空且是被 max_tokens 截断的（预算花在思考上）
    单独报一句，不会被当成「模型没话说」。
    """
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        API_URL, data=data,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + api_key},
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        # Never print the key; the body may carry the provider's reason.
        # 绝不打印密钥；body 里可能有服务商给的原因，原样带一句。
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            detail = ""
        raise AgentError(
            "DeepSeek request failed: HTTP %s. %s"
            % (exc.code, detail.strip()))
    except urllib.error.URLError as exc:
        # A real socket timeout arrives wrapped: urlopen turns the
        # socket TimeoutError into URLError(TimeoutError). Call it a
        # timeout, not a network failure, so the message tells the truth.
        # 真正的超时是包着来的：urlopen 把 socket 的 TimeoutError 包成
        # URLError(TimeoutError)。这时要报"超时"而不是"连不上"，
        # 否则报错信息会误导人。
        if isinstance(exc.reason, TimeoutError):
            raise AgentError(
                "DeepSeek request timed out after %s seconds. Try again."
                % timeout)
        raise AgentError(
            "DeepSeek request failed: cannot reach %s (%s). "
            "Check the network and try again." % (API_URL, exc.reason))
    except TimeoutError:
        raise AgentError(
            "DeepSeek request timed out after %s seconds. Try again."
            % timeout)
    try:
        envelope = json.loads(raw)
        choice = envelope["choices"][0]
        content = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise AgentError(
            "DeepSeek returned a response I cannot read "
            "(not valid chat-completions JSON). First 200 chars: %r"
            % raw[:200])
    finish = choice.get("finish_reason") if isinstance(choice, dict) else None
    usage = envelope.get("usage") if isinstance(envelope, dict) else None
    if not isinstance(content, str) or not content.strip():
        if finish == "length":
            raise AgentError(
                "DeepSeek used the whole max_tokens budget (%s) before "
                "writing a reply (it spends tokens thinking first). Raise "
                "max_tokens and try again." % max_tokens)
        raise AgentError("DeepSeek returned an empty reply. Try again.")
    return {"content": content,
            "usage": usage if isinstance(usage, dict) else None,
            "finish_reason": finish}


def call_deepseek(prompt, api_key, model=MODEL, timeout=DEFAULT_MODEL_TIMEOUT,
                  max_tokens=DEFAULT_MAX_TOKENS):
    # type: (str, str, str, int, int) -> str
    """One chat-completions call, stdlib urllib only; returns the reply
    text. Raises AgentError with a plain message on timeout, HTTP error,
    an unusable response, or an empty reply.
    调一次 chat completions，只用标准库 urllib，返回回复文本。超时、HTTP
    报错、返回不可用、回复为空时都抛 AgentError，带一句说得清的话。
    """
    messages = [
        {"role": "system",
         "content": "You are a trade assistant. Reply with JSON only."},
        {"role": "user", "content": prompt},
    ]
    return call_deepseek_full(messages, api_key, model=model,
                              timeout=timeout,
                              max_tokens=max_tokens)["content"]


def _extract_json_object(text):
    # type: (str) -> Dict[str, Any]
    """Parse the plan JSON out of the model reply.
    从模型回复里抠出计划 JSON。
    First try the whole reply, then the first {...} block inside it.
    先整段试，再试里面第一个 {...} 块。"""
    if not isinstance(text, str):
        raise AgentError(
            "The model reply was not text (got %s), so there is no "
            "JSON plan to read." % type(text).__name__)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    raise AgentError(
        "The model reply was not a JSON plan. I need "
        '{"steps": [{"tool": ..., "args": [...], "why": ...}]}. '
        "First 200 chars of the reply: %r" % text[:200])


def parse_plan(text, tools=TOOLS):
    # type: (str, Dict[str, str]) -> List[Dict[str, Any]]
    """Validate a plan reply into a list of runnable steps.
    把计划回复校验成可执行的步骤列表。

    A step with an unknown tool or non-string args is skipped with a
    warning on stderr (the rest still runs); if nothing is left, fail.
    工具名不在表里、或参数不是字符串的步骤跳过并在 stderr 警告一句
    （其余步骤照常跑）；一个能跑的都没有就报错退出。
    """
    parsed = _extract_json_object(text)
    steps = parsed.get("steps")
    if not isinstance(steps, list):
        raise AgentError(
            "The model reply has no \"steps\" list. I need "
            '{"steps": [{"tool": ..., "args": [...], "why": ...}]}.')
    runnable = []  # type: List[Dict[str, Any]]
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            print("Warning: step %d is not an object, skipped."
                  % (i + 1), file=sys.stderr)
            continue
        tool = step.get("tool")
        args = step.get("args", [])
        if tool not in tools:
            print("Warning: step %d uses unknown tool %r, skipped. "
                  "Known tools: %s"
                  % (i + 1, tool, ", ".join(sorted(tools))),
                  file=sys.stderr)
            continue
        if not isinstance(args, list) or not all(
                isinstance(a, str) for a in args):
            print("Warning: step %d args must be a list of strings, "
                  "skipped." % (i + 1), file=sys.stderr)
            continue
        runnable.append({"tool": tool, "args": list(args),
                         "why": str(step.get("why", ""))})
    if not runnable:
        raise AgentError(
            "The plan has no runnable steps (unknown tools or bad args). "
            "Known tools: %s" % ", ".join(sorted(tools)))
    return runnable


def print_plan(steps):
    # type: (List[Dict[str, Any]]) -> None
    """Print the plan so the user sees it before anything runs.
    把计划打印出来，执行前让用户看得见。"""
    print("Plan / 计划 (%d step%s):" % (len(steps), "s" if len(steps) != 1 else ""))
    for i, step in enumerate(steps):
        why = (" -- " + step["why"]) if step["why"] else ""
        print("  %d. %s %s%s"
              % (i + 1, step["tool"], " ".join(step["args"]), why))


# ---------------------------------------------------------------------------
# Tool use / 调工具
# ---------------------------------------------------------------------------

def run_tool(tool, args, scripts_dir=None, cwd=None,
             timeout=DEFAULT_TOOL_TIMEOUT):
    # type: (str, List[str], Optional[Path], Optional[Path], int) -> Dict[str, Any]
    """Run one existing script as a tool, capture its output.
    把一个现有脚本当工具跑，抓它的输出。

    Returns {"returncode", "stdout", "stderr"}. A failed tool is NOT
    hidden: its stderr comes back verbatim in the result (and the
    caller prints it), so the next step — and the user — can see it.
    返回 {"returncode", "stdout", "stderr"}。失败的工具不会被藏起来：
    它的 stderr 原样回到结果里（调用方会打印），下一步和用户都能看见。
    """
    if scripts_dir is None:
        scripts_dir = repo_root() / "scripts"
    cmd = [sys.executable, str(scripts_dir / (tool + ".py"))] + list(args)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, cwd=str(cwd) if cwd else None)
        return {"returncode": proc.returncode,
                "stdout": proc.stdout, "stderr": proc.stderr}
    except subprocess.TimeoutExpired:
        return {"returncode": -1, "stdout": "",
                "stderr": "Tool %s timed out after %s seconds."
                         % (tool, timeout)}
    except OSError as exc:
        return {"returncode": -1, "stdout": "",
                "stderr": "Could not start tool %s: %s" % (tool, exc)}


# ---------------------------------------------------------------------------
# Memory / 记忆（本地 JSON，按客户记进度）
# ---------------------------------------------------------------------------

class Memory(object):
    """Per-client progress notes in one local JSON file.
    按客户记进展，一份本地 JSON 文件。

    File shape / 文件结构：
        {"version": 1, "clients": {"<name>": [{"ts": ..., "text": ...}]}}
    """

    def __init__(self, path=None):
        # type: (Optional[Path]) -> None
        self.path = Path(path) if path else default_memory_path()
        self.data = {"version": 1, "clients": {}}  # type: Dict[str, Any]

    def load(self):
        # type: () -> None
        """Read the file if it exists; a corrupt file fails loudly
        instead of silently dropping notes.
        文件在就读；文件坏了就大声报错，不静默丢记录。"""
        if not self.path.is_file():
            self.data = {"version": 1, "clients": {}}
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except ValueError as exc:
            raise AgentError(
                "Memory file %s is not valid JSON (%s). Fix it or move "
                "it aside — I will not overwrite your notes."
                % (self.path, exc))
        if not isinstance(loaded, dict) or not isinstance(
                loaded.get("clients"), dict):
            raise AgentError(
                "Memory file %s has the wrong shape (need "
                '{"clients": {...}}). Fix it or move it aside.'
                % self.path)
        self.data = loaded

    def save(self):
        # type: () -> None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)

    def add(self, client, text):
        # type: (str, str) -> None
        """Append one progress note for a client (creates it if new).
        给一个客户追加一条进展（没有这个客户就新建）。"""
        self.load()
        clients = self.data["clients"]
        entries = clients.setdefault(client, [])
        entries.append({
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "text": text,
        })
        self.save()

    def entries(self, client):
        # type: (str) -> List[Dict[str, str]]
        """All notes for one client, oldest first.
        某客户的全部进展，最早的在前。"""
        self.load()
        return list(self.data["clients"].get(client, []))

    def clients(self):
        # type: () -> List[str]
        """All client names that have notes, sorted.
        所有有记录的客户名，排好序。"""
        self.load()
        return sorted(self.data["clients"])


# ---------------------------------------------------------------------------
# Agent run / 跑一次 agent
# ---------------------------------------------------------------------------

def run_agent(goal, api_key, model_fn=None, memory_path=None,
              client=None, model=MODEL, timeout=DEFAULT_MODEL_TIMEOUT,
              cwd=None):
    # type: (str, str, Optional[Callable[[str], str]], Optional[Path], Optional[str], str, int, Optional[Path]) -> int
    """Plan with the model, run the tools, report. Returns exit code.
    用模型出计划、跑工具、汇报结果。返回退出码。

    Tools run with cwd = the repo root (plans refer to repo-relative
    paths such as examples/leads_example.csv).
    工具在仓库根目录下跑（计划里的路径如 examples/leads_example.csv
    是相对仓库根目录的）。

    model_fn(prompt) -> reply text is the seam tests use to inject a
    fake model (no network, no money). Pass None for the real call.
    model_fn(prompt) 是给测试注入假模型的口子（不联网、不花钱），
    传 None 就调真的 DeepSeek。
    """
    if cwd is None:
        cwd = repo_root()
    if model_fn is None:
        def model_fn(prompt):
            return call_deepseek(prompt, api_key, model=model,
                                 timeout=timeout)
    try:
        reply = model_fn(build_plan_prompt(goal, TOOLS))
        steps = parse_plan(reply)
    except AgentError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:
        # A model call that fails in an unexpected way (not one of the
        # AgentError cases above) must still end cleanly: one clear
        # line on stderr, exit 1, no traceback, nothing half-run.
        # 模型调用以预料之外的方式失败时也要干净收尾：一行说清的
        # stderr、exit 1、不抛 traceback、什么都没跑起来。
        print("Error: the model call failed unexpectedly (%s: %s). "
              "Nothing ran." % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print_plan(steps)
    ok = 0
    failed = 0
    for i, step in enumerate(steps):
        print("")
        print("Step %d/%d: %s %s"
              % (i + 1, len(steps), step["tool"], " ".join(step["args"])))
        result = run_tool(step["tool"], step["args"], cwd=cwd)
        if result["stdout"]:
            print(result["stdout"], end="")
        if result["returncode"] != 0:
            failed += 1
            # The tool's own error, verbatim, fed back for the next step.
            # 工具自己的报错原样带回，给下一步和用户看。
            print("Step %d failed (exit %s). Tool error, verbatim:"
                  % (i + 1, result["returncode"]), file=sys.stderr)
            print(result["stderr"], end="", file=sys.stderr)
        else:
            ok += 1
    print("")
    print("Done / 完成：%d ok, %d failed, %d total."
          % (ok, failed, len(steps)))
    if client:
        try:
            memory = Memory(memory_path)
            memory.add(client, "AI run: %s — %d/%d steps ok."
                         % (goal, ok, len(steps)))
            print("Saved to memory for %s (%s)."
                  % (client, memory.path))
        except AgentError as exc:
            print("Warning: memory not saved: %s" % exc, file=sys.stderr)
    return 0 if failed == 0 else 1


# ---------------------------------------------------------------------------
# CLI / 命令行
# ---------------------------------------------------------------------------

def build_parser():
    # type: () -> argparse.ArgumentParser
    parser = argparse.ArgumentParser(
        description="AI agent over the zero-to-trade scripts "
                    "(off by default; add --ai to enable). / "
                    "zero-to-trade 脚本的 AI 层（默认关闭，加 --ai 开启）。",
        epilog="Examples / 例子:\n"
               "  python3 scripts/ai_agent.py --goal \"Score today's leads\" --ai\n"
               "  python3 scripts/ai_agent.py --goal \"Draft outreach\" --ai "
               "--client \"Sample Trading Co\"\n"
               "  python3 scripts/ai_agent.py --memory-list --client \"Sample Trading Co\"\n"
               "  python3 scripts/ai_agent.py --memory-add \"Sent first email\" "
               "--client \"Sample Trading Co\"\n"
               "API key: export ZERO_TO_TRADE_DEEPSEEK_API_KEY=\"your-key\" "
               "(never put the key in a file). / 密钥走环境变量，别写进文件。")
    parser.add_argument("--ai", action="store_true",
                        help="Enable the AI layer (off by default). / "
                             "开启 AI 层（默认关闭）。")
    parser.add_argument("--goal", default=None,
                        help="What to do, in one sentence. / 一句话说要干什么。")
    parser.add_argument("--client", default=None,
                        help="Client name: record this run in memory, "
                             "or pick whose notes to read. / 客户名："
                             "把这次运行记进记忆，或指定看谁的记录。")
    parser.add_argument("--model", default=MODEL,
                        help="Model name (default: %(default)s). / 模型名。")
    parser.add_argument("--timeout", type=int, default=DEFAULT_MODEL_TIMEOUT,
                        help="Model request timeout in seconds "
                             "(default: %(default)s). / 模型请求超时秒数。")
    parser.add_argument("--memory-path", default=None,
                        help="Memory file path (default: private/ai_memory.json "
                             "under the repo root). / 记忆文件路径。")
    parser.add_argument("--memory-list", action="store_true",
                        help="Offline: list memory notes (one client with "
                             "--client, else all clients). / 离线：列记忆记录。")
    parser.add_argument("--memory-add", default=None, metavar="TEXT",
                        help="Offline: append one progress note for --client. / "
                             "离线：给 --client 追加一条进展。")
    return parser


def _memory_mode(args):
    # type: (argparse.Namespace) -> int
    """Offline memory commands: no model, no key, no network.
    离线记忆命令：不用模型、不用密钥、不联网。"""
    memory = Memory(args.memory_path)
    try:
        if args.memory_add is not None:
            if not args.client:
                print("Error: --memory-add needs --client NAME.",
                      file=sys.stderr)
                return 2
            memory.add(args.client, args.memory_add)
            print("Saved for %s (%s)." % (args.client, memory.path))
            return 0
        if args.memory_list:
            if args.client:
                entries = memory.entries(args.client)
                if not entries:
                    print("No notes for %s yet." % args.client)
                    return 0
                print("%s (%d note%s):"
                      % (args.client, len(entries),
                         "s" if len(entries) != 1 else ""))
                for entry in entries:
                    print("  [%s] %s" % (entry["ts"], entry["text"]))
            else:
                names = memory.clients()
                if not names:
                    print("No clients in memory yet.")
                    return 0
                print("Clients in memory (%d):" % len(names))
                for name in names:
                    print("  %s (%d note%s)"
                          % (name, len(memory.entries(name)),
                             "s" if len(memory.entries(name)) != 1 else ""))
            return 0
    except AgentError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1
    return 0


def main(argv=None, model_fn=None):
    # type: (Optional[List[str]], Optional[Callable[[str], str]]) -> int
    """Entry point. Returns an exit code (0 = ok).
    入口。返回退出码（0 = 正常）。"""
    args = build_parser().parse_args(argv)
    if args.memory_list or args.memory_add is not None:
        return _memory_mode(args)
    if not args.goal:
        print("Error: --goal \"what to do\" is required for an agent run. "
              "Use --memory-list / --memory-add for offline memory.",
              file=sys.stderr)
        return 2
    if not args.ai:
        print("AI agent is off by default (默认关闭). Nothing ran, "
              "nothing was sent. Add --ai to enable it — you also need "
              "an API key: export %s=\"your-key\". "
              "See docs/ai-agent.md." % API_KEY_ENV)
        return 0
    api_key = os.environ.get(API_KEY_ENV)
    if not api_key:
        print("Error: missing API key. Set it with:\n"
              "  export %s=\"your-key\"\n"
              "(never put the key in a file, a log, or the repo)."
              % API_KEY_ENV, file=sys.stderr)
        return 2
    return run_agent(args.goal, api_key, model_fn=model_fn,
                     memory_path=args.memory_path, client=args.client,
                     model=args.model, timeout=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
