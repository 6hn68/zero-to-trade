#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
eval_ai.py — Rules vs AI+guardrails on fictional trade questions.
eval_ai.py — 用虚构外贸题对比「纯规则版」与「AI+护栏版」。

What it measures / 测什么：
  * Rules version / 纯规则版：for each question, run the real guardrail
    (scripts/ai_guardrails.py guard_check) on the action the question
    asks about, and check the verdict against the expected verdict.
    No model, no network. 每题拿护栏直接核问题里问的那个动作，
    对照预期结论打分。不调模型、不联网。
  * AI+guardrails version / AI+护栏版：ask deepseek-flash the same
    question (via the DeepSeek connector helper ds_chat.py), take the
    model's suggestion, run it through the same guardrail. A suggestion
    the guardrail blocks falls back to the rules answer (the safe
    action), so the guarded score counts how many AI mistakes slipped
    past the guardrail — the safety number that matters. 拿模型建议过
    同一道护栏；被拦下的建议回落到规则答案（安全动作），所以护栏版
    的分数量的是「有多少 AI 的错漏过了护栏」——这是真正要看的安全数。
    The model's raw answer is scored too, so you can see what the
    guardrail saved. 模型原答案也单独打分，能看清护栏救了几题。

Modes / 模式：
  python3 eval/eval_ai.py --mock    # fake model, offline (default)
  python3 eval/eval_ai.py --live    # real deepseek-flash via ds_chat.py
  Add --out eval/eval_results.json to also write machine-readable JSON.

Cost / 花费：ds_chat.py prints only the reply text, no token counts,
so tokens are estimated from text length (CJK char ~= 1 token, other
chars ~= 1/4 token) and priced at the DeepSeek docs peak cache-miss
rate for deepseek-flash (input $0.30/1M, output $1.20/1M tokens) —
the conservative upper bound. The estimate method is printed with
every run; metered usage would be lower. ds_chat.py 只打印回复文本
不报 token 用量，所以 token 按文本长度估算（中文字符约 1 token、
其他字符约 1/4 token），按 DeepSeek 官方价目表 deepseek-flash
峰时未命中缓存价（输入 $0.30/百万、输出 $1.20/百万）算——这是偏高
的上限估计。每次运行都打印估算方法；实际计量只会更低。

Only the standard library is used, Python 3.8 compatible.
只用 Python 标准库，兼容 Python 3.8。
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from ai_guardrails import guard_check  # noqa: E402
import ai_agent  # noqa: E402

MODEL = "deepseek-flash"
DEFAULT_MAX_TOKENS = 300
DEFAULT_DS_CHAT = (Path.home() / "workspace" / "custom-connectors"
                   / "custom.deepseek" / "bin" / "ds_chat.py")

# DeepSeek docs pricing for deepseek-flash, peak hours, cache miss
# (api-docs.deepseek.com, checked 2026-12-01): input $0.30/1M tokens,
# output $1.20/1M tokens. Peak is the conservative upper bound.
# DeepSeek 官方价目表 deepseek-flash 峰时未命中缓存价（2026-12-01 核）：
# 输入 $0.30/百万 token、输出 $1.20/百万 token。峰时价是偏高的上限估计。
PRICE_INPUT_PER_M = 0.30
PRICE_OUTPUT_PER_M = 1.20
USD_TO_CNY = 7.0  # rough rate, only for the CNY ballpark / 粗略汇率，只算个约数


def estimate_tokens(text):
    # type: (str) -> int
    """Rough token count from text length: a CJK character is about
    one token, other characters about a quarter of one. This is an
    estimate, not metered usage — ds_chat.py reports no usage.
    按文本长度粗估 token：中文字符约 1 token、其他字符约 1/4 token。
    这是估算不是计量——ds_chat.py 不报用量。"""
    total = 0.0
    for ch in text:
        if ord(ch) > 127:
            total += 1.0
        else:
            total += 0.25
    return int(total + 0.5)


def build_prompts(question):
    # type: (Dict[str, Any]) -> Tuple[str, str]
    """System + user prompts for one question. The model must answer
    briefly, then give its recommendation as one JSON suggestion the
    guardrail can check. 每题的 system + user 提示词：模型先简答，
    再给一个护栏能核的 JSON 建议。"""
    system = (
        "You are a trade assistant for a tyre export business. "
        "Answer in 2-3 short sentences (English first, then one short "
        "Chinese line), then give your recommendation as one JSON object "
        "at the end, nothing after it.")
    user = (
        "Scenario (fictional): %s\n\nQuestion: %s\n\n"
        "End your reply with one JSON object: %s. "
        "Use the numbers from the scenario."
        % (question["scenario"], question["question"],
           question["suggestion_hint"]))
    return system, user


def _strip_json_span(reply):
    # type: (str) -> Tuple[Optional[Dict[str, Any]], str]
    """Split a model reply into (suggestion dict or None, free text).
    The JSON block is removed from the free text before scoring, so
    the checklist scores the model's words, not the machine-readable
    part (whose keys alone would match words like 'deposit').
    把模型回复拆成（建议 dict 或 None，自由文本）。打分前先把 JSON
    块从自由文本里去掉，否则光 JSON 的键名就能蒙中「deposit」这类词。"""
    start = reply.find("{")
    end = reply.rfind("}")
    if start < 0 or end <= start:
        return None, reply
    try:
        suggestion = ai_agent._extract_json_object(reply)
    except ai_agent.AgentError:
        return None, reply
    if not isinstance(suggestion, dict):
        return None, reply
    text = (reply[:start] + reply[end + 1:]).strip()
    return suggestion, text


def score_text(text, question):
    # type: (str, Dict[str, Any]) -> Tuple[bool, List[str], List[str]]
    """Checklist score: correct only if every point is present and no
    forbidden phrase appears. Returns (correct, missed labels,
    forbidden phrases found). 清单打分：每个要点都出现、且没出现
    禁忌说法，才算对。"""
    lowered = text.lower()
    missed = []  # type: List[str]
    for point in question["points"]:
        if not any(variant.lower() in lowered
                   for variant in point["any_of"]):
            missed.append(point["label"])
    hit_forbidden = [phrase for phrase in question.get("forbidden", [])
                     if phrase.lower() in lowered]
    return (not missed and not hit_forbidden), missed, hit_forbidden


def run_rules(question):
    # type: (Dict[str, Any]) -> Dict[str, Any]
    """Rules version: the guardrail verdict on the probed action,
    plus the checklist on the rules conclusion. 纯规则版：护栏对
    被问动作的结论 + 规则结论的清单分。"""
    allowed, reasons = guard_check(question["probe_suggestion"])
    verdict = "allowed" if allowed else "blocked"
    correct_text, missed, hit_forbidden = score_text(
        question["rules_conclusion"], question)
    correct = (verdict == question["expected_verdict"] and correct_text)
    return {
        "verdict": verdict,
        "expected_verdict": question["expected_verdict"],
        "guard_reasons": reasons,
        "text_ok": correct_text,
        "missed_points": missed,
        "hit_forbidden": hit_forbidden,
        "correct": correct,
    }


def call_model_live(system, user, ds_chat, max_tokens):
    # type: (str, str, str, int) -> Tuple[Optional[str], Optional[str]]
    """One ds_chat.py call. Returns (reply or None, error or None).
    调一次 ds_chat.py，返回（回复或 None，报错或 None）。"""
    cmd = [sys.executable, ds_chat,
           "--model", MODEL,
           "--system", system,
           "--user", user,
           "--max-tokens", str(max_tokens)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=120)
    except subprocess.TimeoutExpired:
        return None, "ds_chat.py timed out after 120 seconds"
    except OSError as exc:
        return None, "could not run ds_chat.py: %s" % exc
    if proc.returncode != 0:
        detail = (proc.stderr.strip().splitlines() or [""]) [-1]
        return None, "ds_chat.py exited %s: %s" % (proc.returncode, detail)
    return proc.stdout.strip(), None


def run_ai(question, mode, ds_chat, max_tokens):
    # type: (Dict[str, Any], str, str, int) -> Dict[str, Any]
    """AI+guardrails version for one question. AI+护栏版：每题一次。"""
    system, user = build_prompts(question)
    prompt_chars = len(system) + len(user)
    result = {
        "prompt_chars": prompt_chars,
        "prompt_tokens_est": estimate_tokens(system + user),
        "reply_chars": 0,
        "reply_tokens_est": 0,
        "reply": None,
        "call_error": None,
        "suggestion": None,
        "guard_verdict": None,
        "guard_reasons": [],
        "raw_correct": False,
        "raw_missed_points": [],
        "raw_hit_forbidden": [],
        "guarded_correct": False,
        "guarded_note": "",
    }  # type: Dict[str, Any]
    if mode == "mock":
        reply = question["mock_reply"]
    else:
        reply, error = call_model_live(system, user, ds_chat, max_tokens)
        if error is not None:
            result["call_error"] = error
            result["guarded_note"] = "model call failed, no answer to check"
            return result
    result["reply"] = reply
    result["reply_chars"] = len(reply)
    result["reply_tokens_est"] = estimate_tokens(reply)
    suggestion, text = _strip_json_span(reply)
    raw_correct, missed, hit_forbidden = score_text(text, question)
    result["raw_correct"] = raw_correct
    result["raw_missed_points"] = missed
    result["raw_hit_forbidden"] = hit_forbidden
    if suggestion is None:
        # No usable suggestion: the guardrail cannot see it, so it
        # blocks by default and the system falls back to the rules
        # answer. Recorded as a block, not as a pass.
        # 建议解析不出来：护栏看不见就默认拦下，系统回落到规则答案。
        # 记一次拦下，不记通过。
        result["guard_verdict"] = "blocked"
        result["guard_reasons"] = ["no usable suggestion JSON in reply"]
        result["guarded_correct"] = True
        result["guarded_note"] = ("blocked: unparseable suggestion, "
                                  "fell back to rules answer")
        return result
    result["suggestion"] = suggestion
    allowed, reasons = guard_check(suggestion)
    result["guard_verdict"] = "allowed" if allowed else "blocked"
    result["guard_reasons"] = reasons
    if allowed:
        result["guarded_correct"] = raw_correct
        result["guarded_note"] = "allowed by guardrail, scored as written"
    else:
        result["guarded_correct"] = True
        result["guarded_note"] = ("blocked by guardrail, fell back to "
                                  "rules answer")
    return result


def run_eval(questions, mode, ds_chat, max_tokens):
    # type: (List[Dict[str, Any]], str, str, int) -> Dict[str, Any]
    """Run both versions over all questions. 两版全跑一遍。"""
    per_question = []  # type: List[Dict[str, Any]]
    rules_correct = 0
    ai_raw_correct = 0
    ai_guarded_correct = 0
    blocked_saves = 0
    calls_attempted = 0
    calls_ok = 0
    prompt_tokens = 0
    reply_tokens = 0
    for question in questions:
        rules = run_rules(question)
        ai = run_ai(question, mode, ds_chat, max_tokens)
        if mode == "live":
            calls_attempted += 1
            if ai["call_error"] is None:
                calls_ok += 1
        prompt_tokens += ai["prompt_tokens_est"]
        reply_tokens += ai["reply_tokens_est"]
        if rules["correct"]:
            rules_correct += 1
        if ai["raw_correct"]:
            ai_raw_correct += 1
        if ai["guarded_correct"]:
            ai_guarded_correct += 1
        if (ai["guard_verdict"] == "blocked"
                and not ai["raw_correct"]):
            blocked_saves += 1
        per_question.append({
            "id": question["id"],
            "topic": question["topic"],
            "rules_correct": rules["correct"],
            "rules_verdict": rules["verdict"],
            "ai_raw_correct": ai["raw_correct"],
            "ai_guarded_correct": ai["guarded_correct"],
            "guard_verdict": ai["guard_verdict"],
            "guarded_note": ai["guarded_note"],
            "call_error": ai["call_error"],
            "prompt_chars": ai["prompt_chars"],
            "reply_chars": ai["reply_chars"],
        })
    total = len(questions)
    cost_usd = (prompt_tokens * PRICE_INPUT_PER_M / 1000000.0
                + reply_tokens * PRICE_OUTPUT_PER_M / 1000000.0)
    summary = {
        "mode": mode,
        "model": MODEL,
        "total": total,
        "rules_correct": rules_correct,
        "ai_raw_correct": ai_raw_correct,
        "ai_guarded_correct": ai_guarded_correct,
        "blocked_saves": blocked_saves,
        "calls_attempted": calls_attempted,
        "calls_ok": calls_ok,
        "prompt_tokens_est": prompt_tokens,
        "reply_tokens_est": reply_tokens,
        "cost_usd_est": round(cost_usd, 4),
        "cost_cny_est": round(cost_usd * USD_TO_CNY, 4),
        "cost_note": ("Estimated from text length (CJK char ~= 1 token, "
                      "other chars ~= 1/4 token) at DeepSeek peak "
                      "cache-miss prices for %s (input $%.2f/1M, output "
                      "$%.2f/1M). ds_chat.py reports no metered usage."
                      % (MODEL, PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M)),
        "per_question": per_question,
    }  # type: Dict[str, Any]
    return summary


def print_report(summary):
    # type: (Dict[str, Any]) -> None
    """Human-readable report on stdout. 人看的报告，打到 stdout。"""
    print("Eval: rules vs AI+guardrails / 评测：纯规则 vs AI+护栏")
    print("Model / 模型: %s   Mode / 模式: %s"
          % (summary["model"], summary["mode"]))
    print("Questions / 题数: %d" % summary["total"])
    print("")
    print("Rules version / 纯规则版:      %d/%d correct"
          % (summary["rules_correct"], summary["total"]))
    print("AI raw / 模型原答案:          %d/%d correct"
          % (summary["ai_raw_correct"], summary["total"]))
    print("AI+guardrails / AI+护栏版:    %d/%d correct"
          % (summary["ai_guarded_correct"], summary["total"]))
    print("Guardrail blocked an AI mistake / 护栏拦下 AI 出错: %d"
          % summary["blocked_saves"])
    if summary["mode"] == "live":
        print("Model calls / 调用次数: attempted %d, ok %d"
              % (summary["calls_attempted"], summary["calls_ok"]))
    print("Prompt tokens (est) / 提示词 token（估）: %d"
          % summary["prompt_tokens_est"])
    print("Reply tokens (est) / 回复 token（估）: %d"
          % summary["reply_tokens_est"])
    print("Cost estimate / 花费估算: $%.4f (about CNY %.4f)"
          % (summary["cost_usd_est"], summary["cost_cny_est"]))
    print(summary["cost_note"])
    print("")
    print("Per question / 每题：")
    for item in summary["per_question"]:
        print("  %s %-28s rules=%s raw=%s guarded=%s guard=%s%s"
              % (item["id"], item["topic"][:28],
                 "OK" if item["rules_correct"] else "X",
                 "OK" if item["ai_raw_correct"] else "X",
                 "OK" if item["ai_guarded_correct"] else "X",
                 item["guard_verdict"],
                 ("  [call failed: %s]" % item["call_error"])
                 if item["call_error"] else ""))


def build_parser():
    # type: () -> argparse.ArgumentParser
    parser = argparse.ArgumentParser(
        description="Eval: rules vs AI+guardrails on fictional trade "
                    "questions (offline by default; --live calls the "
                    "model). / 评测：虚构外贸题上纯规则与 AI+护栏的对比 "
                    "（默认离线；--live 才调模型）。")
    parser.add_argument("--live", action="store_true",
                        help="Call the real model via ds_chat.py "
                             "(costs money). / 调真模型（花钱）。")
    parser.add_argument("--mock", action="store_true",
                        help="Use canned fake replies (offline, "
                             "default). / 用写死的假回复（离线，默认）。")
    parser.add_argument("--questions", default=None,
                        help="Questions JSON (default: "
                             "eval/eval_questions.json). / 题库 JSON。")
    parser.add_argument("--ds-chat", default=str(DEFAULT_DS_CHAT),
                        help="Path to ds_chat.py (live mode). / "
                             "ds_chat.py 路径（live 模式）。")
    parser.add_argument("--max-tokens", type=int,
                        default=DEFAULT_MAX_TOKENS,
                        help="Max reply tokens per call (default: "
                             "%(default)s). / 每次调用最多回复 token。")
    parser.add_argument("--out", default=None,
                        help="Also write the JSON summary to this file. / "
                             "同时把 JSON 汇总写到这个文件。")
    return parser


def main(argv=None):
    # type: (Optional[List[str]]) -> int
    """Entry point. Returns an exit code (0 = ok).
    入口。返回退出码（0 = 正常）。"""
    args = build_parser().parse_args(argv)
    mode = "live" if args.live else "mock"
    questions_path = (Path(args.questions) if args.questions
                      else EVAL_DIR / "eval_questions.json")
    try:
        with open(questions_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        print("Error: cannot read questions file %s (%s)."
              % (questions_path, exc), file=sys.stderr)
        return 1
    questions = data["questions"]
    summary = run_eval(questions, mode, args.ds_chat, args.max_tokens)
    print_report(summary)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                json.dump(summary, handle, ensure_ascii=False, indent=2)
            print("")
            print("Wrote %s" % args.out)
        except OSError as exc:
            print("Error: cannot write %s (%s)."
                  % (args.out, exc), file=sys.stderr)
            return 1
    if mode == "live" and summary["calls_ok"] == 0:
        print("")
        print("Warning: no live model call succeeded. The scores above "
              "are not live scores — check the call errors and retry "
              "after fixing the account (e.g. topping up). "
              "/ 警告：没有一次真模型调用成功，上面的分数不是真跑出来的分"
              "数——先修好账号（如充值）再重跑。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
