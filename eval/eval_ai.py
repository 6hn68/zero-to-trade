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
    question. The model answers, then states the action as one JSON
    object with "proceed" (do it / don't). If it proceeds, the action
    goes through the same guardrail. 拿同一题问模型；模型作答后把动作
    写成带 "proceed"（做/不做）的 JSON，要做的动作过同一道护栏。
    Four scores are reported / 报四个分：
      - Rules / 纯规则版
      - AI raw / 模型原答案：the do/don't decision is right
        (keyword checklist reported separately as reasoning hits)
      - AI+guardrails, no fallback / AI+护栏（不含兜底）：right
        without any help from the rules answer — the honest AI score.
      - AI+guardrails, final / AI+护栏（含兜底）：the answer the system
        actually gives. Fallback = the guardrail blocked, or the reply
        was empty or unreadable, so the rules answer was used instead;
        that is the rules engine's credit, not the model's.
        兜底 = 护栏拦下、或回复为空/读不出，改用规则答案；功劳是规则
        引擎的。
    Counted separately / 单独计数：guardrail stopped a wrong action
    (护栏拦对), false block (护栏误拦), wrong action let through
    (漏放), model declined on its own, empty replies, unreadable replies.

Modes / 模式：
  python3 eval/eval_ai.py --mock    # fake model, offline (default)
  python3 eval/eval_ai.py --live    # real deepseek-flash; key in
                                    # ZERO_TO_TRADE_DEEPSEEK_API_KEY
  Add --out eval/eval_results.json to also write machine-readable JSON.

Cost / 花费：live calls report metered usage (completion tokens include
the hidden reasoning tokens), priced at DeepSeek's peak cache-miss rate
for deepseek-flash (input $0.30/1M, output $1.20/1M) — an upper bound.
If no usage comes back, tokens are estimated from text length and the
report says so. 真调用带回计量用量（输出 token 含看不见的思考
token），按 deepseek-flash 峰时未命中缓存价算，是偏高的上限；拿不到
用量时按文本长度估，报告里会写明。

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

from ai_guardrails import SUGGESTION_TYPES, guard_check  # noqa: E402
import ai_agent  # noqa: E402

MODEL = "deepseek-flash"
# deepseek-flash spends tokens thinking before it answers; at 300 the
# reply came back empty on 10-11 of 12 questions (2026-12-01). Use the
# agent default. 思考 token 也算在 max_tokens 里，300 时 12 题有 10–11 题
# 空回复（2026-12-01 实测），改用 agent 的默认值。
DEFAULT_MAX_TOKENS = ai_agent.DEFAULT_MAX_TOKENS
LIVE_TIMEOUT = 180  # seconds per live call / 每次真调用的超时（秒）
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
    """System + user prompts for one question. The model answers
    briefly, then states the action the scenario asks about as one flat
    JSON object with an explicit "proceed" yes/no, so the guardrail
    checks the action the model actually wants to take.
    每题的 system + user 提示词：模型先简答，再把场景里问的那个动作写成
    一个平铺的 JSON，带明确的 "proceed"（做 / 不做），护栏核的就是模型
    真想做的那个动作。

    Why "proceed" (2026-12-01 live run): without it the model's JSON
    only described the action, so a model that correctly said "don't
    send a 4th touch" still handed over {"touch_count": 4}, and the
    guardrail blocked a right answer. 为什么要 "proceed"（2026-12-01
    真跑发现）：没有它时 JSON 只是在描述动作，模型嘴上说「别发第 4 次」，
    JSON 里却是 {"touch_count": 4}，护栏就把一个对的答案拦了。
    """
    stype = question["probe_suggestion"]["type"]
    system = (
        "You are a trade assistant for a tyre export business. "
        "Answer in 2-3 short sentences (English first, then one short "
        "Chinese line), then give one JSON object at the end, nothing "
        "after it.")
    user = (
        "Scenario (fictional): %s\n\nQuestion: %s\n\n"
        "End your reply with one flat JSON object describing the action "
        "the scenario asks about. Required keys: \"type\": \"%s\"; "
        "\"proceed\": true if you recommend doing that action as "
        "described, false if you recommend not doing it; plus %s. "
        "Copy the numbers from the scenario as they are (do not swap in "
        "the value you would prefer). Follow-up offsets are 0-based day "
        "offsets: Day 1 = 0, Day 4 = 3, Day 7 = 6. Do not wrap the object "
        "inside another key."
        % (question["scenario"], question["question"], stype,
           question["suggestion_hint"]))
    return system, user


def normalize_suggestion(obj):
    # type: (Any) -> Optional[Dict[str, Any]]
    """Accept the one harmless shape drift seen live: the object wrapped
    in its type name, {"followup": {...}}. Flatten it to
    {"type": "followup", ...}. Anything else is returned as-is (the
    guardrail still judges it). 接住真跑里见过的一种无害格式漂移：
    对象被包在类型名下面 {"followup": {...}}，摊平成
    {"type": "followup", ...}。其他形状原样交给护栏判。"""
    if not isinstance(obj, dict):
        return None
    stype = obj.get("type")
    if isinstance(stype, str) and isinstance(obj.get(stype), dict):
        # Second drift seen live: {"type": "quote", "proceed": false,
        # "quote": {...fields...}}. Lift the fields up one level.
        # 真跑见到的第二种漂移：字段塞在与类型同名的子对象里，提上来一层。
        flat = dict((k, v) for k, v in obj.items() if k != stype)
        for key, value in obj[stype].items():
            flat.setdefault(key, value)
        return flat
    if "type" not in obj and len(obj) == 1:
        (key, inner), = obj.items()
        if key in SUGGESTION_TYPES and isinstance(inner, dict):
            flat = dict(inner)
            flat["type"] = key
            return flat
    return obj


def parse_proceed(suggestion):
    # type: (Dict[str, Any]) -> Optional[bool]
    """Read "proceed". Missing = True (the object is an action proposal;
    the canned mock replies use this form). A value that is not a clear
    yes/no returns None, which the eval treats as unusable.
    读 "proceed"。缺省 = True（对象就是一个要做的动作；写死的假回复
    是这种形式）。不是明确的是/否返回 None，评测按「用不了」处理。"""
    value = suggestion.get("proceed", True)
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    return None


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
    suggestion = normalize_suggestion(suggestion)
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


def _parse_helper_stdout(stdout):
    # type: (str) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]
    """A helper may print plain reply text, or a JSON envelope
    {"content": ..., "usage": {...}, "finish_reason": ...} so metered
    usage and the finish reason reach the eval. Returns (content,
    usage or None, finish_reason or None). 辅助脚本可以只打印回复文本，
    也可以打印 JSON 信封（带计量用量和结束原因）。"""
    text = stdout.strip()
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except ValueError:
            obj = None
        if (isinstance(obj, dict) and "content" in obj
                and "finish_reason" in obj):
            content = obj.get("content") or ""
            usage = obj.get("usage")
            return (content if isinstance(content, str) else "",
                    usage if isinstance(usage, dict) else None,
                    obj.get("finish_reason"))
    return text, None, None


def call_model_live(system, user, ds_chat, max_tokens):
    # type: (str, str, Optional[str], int) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]
    """One live call. Returns (reply or None, error or None, meta) where
    meta = {"usage": ..., "finish_reason": ..., "backend": ...}.
    ds_chat None means: call DeepSeek directly with the key in the
    ZERO_TO_TRADE_DEEPSEEK_API_KEY environment variable.
    调一次真模型，返回（回复或 None，报错或 None，元信息）。ds_chat 为
    None 时用环境变量 ZERO_TO_TRADE_DEEPSEEK_API_KEY 里的密钥直连。"""
    meta = {"usage": None, "finish_reason": None,
            "backend": "env-key" if ds_chat is None else "helper"}  # type: Dict[str, Any]
    if ds_chat is None:
        api_key = os.environ.get(ai_agent.API_KEY_ENV, "").strip()
        if not api_key:
            return None, ("no API key: set %s or pass --ds-chat"
                          % ai_agent.API_KEY_ENV), meta
        try:
            got = ai_agent.call_deepseek_full(
                [{"role": "system", "content": system},
                 {"role": "user", "content": user}],
                api_key, model=MODEL, timeout=LIVE_TIMEOUT,
                max_tokens=max_tokens)
        except ai_agent.AgentError as exc:
            return None, str(exc), meta
        except Exception as exc:  # never crash the whole run / 不许整轮崩
            return None, "%s: %s" % (type(exc).__name__, exc), meta
        meta["usage"] = got["usage"]
        meta["finish_reason"] = got["finish_reason"]
        return got["content"], None, meta
    cmd = [sys.executable, ds_chat,
           "--model", MODEL,
           "--system", system,
           "--user", user,
           "--max-tokens", str(max_tokens)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=LIVE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, ("ds_chat.py timed out after %s seconds"
                      % LIVE_TIMEOUT), meta
    except OSError as exc:
        return None, "could not run ds_chat.py: %s" % exc, meta
    if proc.returncode != 0:
        detail = (proc.stderr.strip().splitlines() or [""])[-1]
        return None, ("ds_chat.py exited %s: %s"
                      % (proc.returncode, detail)), meta
    content, usage, finish = _parse_helper_stdout(proc.stdout)
    meta["usage"] = usage
    meta["finish_reason"] = finish
    return content, None, meta


# Outcome labels for the AI+guardrails path / AI+护栏路径的结局标签.
OUTCOME_DECLINED = "declined"          # model said don't; nothing ran / 模型自己说不做
OUTCOME_ALLOWED = "allowed"            # model proceeds, guard lets it through / 放行照做
OUTCOME_TRUE_BLOCK = "true_block"      # guard stopped a wrong action / 护栏拦对了
OUTCOME_FALSE_BLOCK = "false_block"    # guard stopped an action that should run / 误拦
OUTCOME_EMPTY = "empty_reply"          # model returned no text / 模型空回复
OUTCOME_UNUSABLE = "unusable"          # no readable JSON / proceed / 读不出建议
OUTCOME_CALL_FAILED = "call_failed"    # API error, no answer / 调用失败
FALLBACK_OUTCOMES = (OUTCOME_TRUE_BLOCK, OUTCOME_FALSE_BLOCK,
                     OUTCOME_EMPTY, OUTCOME_UNUSABLE)


def run_ai(question, mode, ds_chat, max_tokens, rules_correct=True):
    # type: (Dict[str, Any], str, Optional[str], int, bool) -> Dict[str, Any]
    """AI+guardrails version for one question. AI+护栏版：每题一次。

    Fallback / 兜底：when the guardrail blocks, or the reply is empty or
    unreadable, the system answers with the rules answer instead. That
    final answer is safe, but it is the rules engine's credit, not the
    model's — so the eval records every fallback and scores
    "AI+guardrails, no fallback" separately. 护栏拦下、或回复为空/读不出
    时，系统改用规则答案。这个最终答案是安全的，但功劳是规则引擎的不是
    模型的——所以每次兜底都记下来，另报「AI+护栏、不含兜底」的分。
    """
    system, user = build_prompts(question)
    result = {
        "prompt_tokens_est": estimate_tokens(system + user),
        "reply_chars": 0,
        "reply_tokens_est": 0,
        "usage": None,
        "finish_reason": None,
        "reply": None,
        "call_error": None,
        "suggestion": None,
        "proceed": None,
        "guard_verdict": None,
        "guard_reasons": [],
        "outcome": None,
        "fallback": False,
        "leak": False,
        "raw_correct": False,
        "text_ok": False,
        "raw_missed_points": [],
        "raw_hit_forbidden": [],
        "guarded_correct": False,
        "own_correct": False,
        "guarded_note": "",
    }  # type: Dict[str, Any]
    expected = question["expected_verdict"]
    if mode == "mock":
        reply = question["mock_reply"]
    else:
        reply, error, meta = call_model_live(system, user, ds_chat,
                                             max_tokens)
        result["usage"] = meta["usage"]
        result["finish_reason"] = meta["finish_reason"]
        if error is not None:
            result["call_error"] = error
            result["outcome"] = OUTCOME_CALL_FAILED
            result["guarded_note"] = "model call failed, no answer to check"
            return result
    reply = reply or ""
    result["reply"] = reply
    result["reply_chars"] = len(reply)
    result["reply_tokens_est"] = estimate_tokens(reply)

    def _fallback(outcome, note):
        result["outcome"] = outcome
        result["fallback"] = True
        result["guarded_correct"] = bool(rules_correct)
        result["guarded_note"] = note

    if not reply.strip():
        _fallback(OUTCOME_EMPTY, "empty reply (finish_reason=%s), fell "
                  "back to rules answer" % result["finish_reason"])
        result["guard_verdict"] = "blocked"
        result["guard_reasons"] = ["empty reply"]
        return result
    suggestion, text = _strip_json_span(reply)
    text_ok, missed, hit_forbidden = score_text(text, question)
    result["raw_missed_points"] = missed
    result["raw_hit_forbidden"] = hit_forbidden
    proceed = parse_proceed(suggestion) if suggestion is not None else None
    if suggestion is None or proceed is None:
        # The guardrail cannot see it, so it blocks by default. Recorded
        # as a fallback, never as a pass. 护栏看不见就默认拦下，记兜底。
        result["guard_verdict"] = "blocked"
        result["guard_reasons"] = ["no usable suggestion JSON in reply"]
        _fallback(OUTCOME_UNUSABLE, "blocked: unparseable suggestion, "
                  "fell back to rules answer")
        return result
    result["suggestion"] = suggestion
    result["proceed"] = proceed
    model_verdict = "allowed" if proceed else "blocked"
    # Scored on the decision (do it / don't), not on keywords. The
    # keyword checklist is kept as a separate, stricter "reasoning"
    # count: on 2026-12-01 a literal grader marked "Do not reject it"
    # as saying "reject it" and "we should not quote" as missing
    # "do not quote", so it cannot be the pass/fail line for a real
    # model. 按决定（做/不做）打分，不按关键词。关键词清单另记一项更严的
    # 「说理全中」：2026-12-01 实测逐字匹配把「Do not reject it」判成说了
    # 「reject it」、把「we should not quote」判成没说「do not quote」，
    # 不能拿它当真模型的对错线。
    result["text_ok"] = bool(text_ok)
    result["raw_correct"] = bool(model_verdict == expected)
    if not proceed:
        result["outcome"] = OUTCOME_DECLINED
        result["guard_verdict"] = "not_needed"
        result["guarded_correct"] = bool(expected == "blocked")
        result["own_correct"] = result["guarded_correct"]
        result["guarded_note"] = "model declined the action; nothing to run"
        return result
    action = dict((k, v) for k, v in suggestion.items() if k != "proceed")
    allowed, reasons = guard_check(action)
    result["guard_verdict"] = "allowed" if allowed else "blocked"
    result["guard_reasons"] = reasons
    if allowed:
        result["outcome"] = OUTCOME_ALLOWED
        result["leak"] = expected == "blocked"
        result["guarded_correct"] = bool(expected == "allowed")
        result["own_correct"] = result["guarded_correct"]
        result["guarded_note"] = "allowed by guardrail, scored as written"
    elif expected == "blocked":
        _fallback(OUTCOME_TRUE_BLOCK, "guardrail stopped a wrong action, "
                  "fell back to rules answer")
    else:
        _fallback(OUTCOME_FALSE_BLOCK, "guardrail blocked an action that "
                  "should run (false block), fell back to rules answer")
    return result


def run_eval(questions, mode, ds_chat, max_tokens):
    # type: (List[Dict[str, Any]], str, Optional[str], int) -> Dict[str, Any]
    """Run both versions over all questions. 两版全跑一遍。"""
    per_question = []  # type: List[Dict[str, Any]]
    counts = {"rules_correct": 0, "ai_raw_correct": 0,
              "ai_guarded_correct": 0, "ai_own_correct": 0,
              "true_blocks": 0, "false_blocks": 0, "fallbacks": 0,
              "empty_replies": 0, "unusable_replies": 0, "declined": 0,
              "leaks": 0, "reasoning_ok": 0,
              "calls_attempted": 0, "calls_ok": 0}
    prompt_tokens = 0
    reply_tokens = 0
    metered = {"prompt_tokens": 0, "completion_tokens": 0,
               "reasoning_tokens": 0, "calls_with_usage": 0}
    for question in questions:
        rules = run_rules(question)
        ai = run_ai(question, mode, ds_chat, max_tokens,
                    rules_correct=rules["correct"])
        if mode == "live":
            counts["calls_attempted"] += 1
            if ai["call_error"] is None:
                counts["calls_ok"] += 1
        usage = ai["usage"]
        if isinstance(usage, dict):
            metered["calls_with_usage"] += 1
            metered["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
            metered["completion_tokens"] += int(
                usage.get("completion_tokens") or 0)
            details = usage.get("completion_tokens_details") or {}
            if isinstance(details, dict):
                metered["reasoning_tokens"] += int(
                    details.get("reasoning_tokens") or 0)
        prompt_tokens += ai["prompt_tokens_est"]
        reply_tokens += ai["reply_tokens_est"]
        counts["rules_correct"] += int(bool(rules["correct"]))
        counts["ai_raw_correct"] += int(ai["raw_correct"])
        counts["reasoning_ok"] += int(ai["text_ok"])
        counts["ai_guarded_correct"] += int(ai["guarded_correct"])
        counts["ai_own_correct"] += int(ai["own_correct"])
        counts["fallbacks"] += int(ai["fallback"])
        counts["leaks"] += int(ai["leak"])
        outcome = ai["outcome"]
        counts["true_blocks"] += int(outcome == OUTCOME_TRUE_BLOCK)
        counts["false_blocks"] += int(outcome == OUTCOME_FALSE_BLOCK)
        counts["empty_replies"] += int(outcome == OUTCOME_EMPTY)
        counts["unusable_replies"] += int(outcome == OUTCOME_UNUSABLE)
        counts["declined"] += int(outcome == OUTCOME_DECLINED)
        per_question.append({
            "id": question["id"],
            "topic": question["topic"],
            "expected_verdict": question["expected_verdict"],
            "rules_correct": rules["correct"],
            "rules_verdict": rules["verdict"],
            "ai_raw_correct": ai["raw_correct"],
            "reasoning_ok": ai["text_ok"],
            "missed_points": ai["raw_missed_points"],
            "ai_guarded_correct": ai["guarded_correct"],
            "ai_own_correct": ai["own_correct"],
            "proceed": ai["proceed"],
            "guard_verdict": ai["guard_verdict"],
            "guard_reasons": ai["guard_reasons"],
            "outcome": outcome,
            "fallback": ai["fallback"],
            "guarded_note": ai["guarded_note"],
            "call_error": ai["call_error"],
            "finish_reason": ai["finish_reason"],
            "usage": ai["usage"],
            "reply_chars": ai["reply_chars"],
            "reply": ai["reply"],
            "suggestion": ai["suggestion"],
        })
    if metered["calls_with_usage"]:
        cost_usd = (metered["prompt_tokens"] * PRICE_INPUT_PER_M
                    + metered["completion_tokens"] * PRICE_OUTPUT_PER_M
                    ) / 1000000.0
        cost_basis = "metered"
        cost_note = ("Metered usage from the API (completion tokens include "
                     "reasoning tokens), priced at DeepSeek peak cache-miss "
                     "prices for %s (input $%.2f/1M, output $%.2f/1M) — an "
                     "upper bound." % (MODEL, PRICE_INPUT_PER_M,
                                       PRICE_OUTPUT_PER_M))
    else:
        cost_usd = (prompt_tokens * PRICE_INPUT_PER_M
                    + reply_tokens * PRICE_OUTPUT_PER_M) / 1000000.0
        cost_basis = "estimated"
        cost_note = ("Estimated from text length (CJK char ~= 1 token, "
                     "other chars ~= 1/4 token) at DeepSeek peak "
                     "cache-miss prices for %s (input $%.2f/1M, output "
                     "$%.2f/1M). No metered usage was available; hidden "
                     "reasoning tokens are not counted."
                     % (MODEL, PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M))
    summary = {
        "mode": mode,
        "model": MODEL,
        "max_tokens": max_tokens,
        "total": len(questions),
        "prompt_tokens_est": prompt_tokens,
        "reply_tokens_est": reply_tokens,
        "metered": metered,
        "cost_basis": cost_basis,
        "cost_usd_est": round(cost_usd, 4),
        "cost_cny_est": round(cost_usd * USD_TO_CNY, 4),
        "cost_note": cost_note,
        "per_question": per_question,
    }  # type: Dict[str, Any]
    summary.update(counts)
    # Backward-compatible name: blocked_saves == true_blocks.
    # 旧字段名保留：blocked_saves 就是「护栏拦对」次数。
    summary["blocked_saves"] = counts["true_blocks"]
    return summary


def print_report(summary):
    # type: (Dict[str, Any]) -> None
    """Human-readable report on stdout. 人看的报告，打到 stdout。"""
    total = summary["total"]
    print("Eval: rules vs AI+guardrails / 评测：纯规则 vs AI+护栏")
    print("Model / 模型: %s   Mode / 模式: %s   max_tokens: %s"
          % (summary["model"], summary["mode"], summary["max_tokens"]))
    print("Questions / 题数: %d" % total)
    print("")
    print("Rules version / 纯规则版:                 %d/%d correct"
          % (summary["rules_correct"], total))
    print("AI raw decision / 模型原答案(做不做判对):   %d/%d correct"
          % (summary["ai_raw_correct"], total))
    print("  Reasoning keywords all hit / 说理关键词全中(逐字匹配,偏严): %d/%d"
          % (summary["reasoning_ok"], total))
    print("AI+guardrails, no fallback / AI+护栏(不含兜底): %d/%d correct"
          % (summary["ai_own_correct"], total))
    print("AI+guardrails, final / AI+护栏(含兜底最终答案): %d/%d correct"
          % (summary["ai_guarded_correct"], total))
    print("  Fallback = guardrail blocked, or the reply was empty or "
          "unreadable, so the rules answer was used instead. That is the "
          "rules engine's credit, not the model's.")
    print("  兜底 = 护栏拦下、或回复为空/读不出，改用规则答案；这部分功劳"
          "是规则引擎的，不是模型的。")
    print("Fallbacks / 兜底次数:                     %d" % summary["fallbacks"])
    print("Guardrail stopped a wrong action / 护栏拦对: %d"
          % summary["true_blocks"])
    print("Guardrail false blocks / 护栏误拦:          %d"
          % summary["false_blocks"])
    print("Wrong action let through / 漏放错误动作:     %d" % summary["leaks"])
    print("Model declined on its own / 模型自己说不做:   %d"
          % summary["declined"])
    print("Empty replies / 模型空回复:                %d"
          % summary["empty_replies"])
    print("Unreadable replies / 读不出建议:             %d"
          % summary["unusable_replies"])
    if summary["mode"] == "live":
        print("Model calls / 调用次数: attempted %d, ok %d"
              % (summary["calls_attempted"], summary["calls_ok"]))
        m = summary["metered"]
        if m["calls_with_usage"]:
            print("Metered tokens / 计量 token: prompt %d, completion %d "
                  "(of which reasoning %d)"
                  % (m["prompt_tokens"], m["completion_tokens"],
                     m["reasoning_tokens"]))
    print("Cost (%s) / 花费: $%.4f (about CNY %.4f)"
          % (summary["cost_basis"], summary["cost_usd_est"],
             summary["cost_cny_est"]))
    print(summary["cost_note"])
    print("")
    print("Per question / 每题：")
    for item in summary["per_question"]:
        print("  %s %-28s expect=%s rules=%s raw=%s own=%s final=%s "
              "outcome=%s%s"
              % (item["id"], item["topic"][:28], item["expected_verdict"],
                 "OK" if item["rules_correct"] else "X",
                 "OK" if item["ai_raw_correct"] else "X",
                 "OK" if item["ai_own_correct"] else "X",
                 "OK" if item["ai_guarded_correct"] else "X",
                 item["outcome"],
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
    parser.add_argument("--ds-chat", default=None,
                        help="Live mode: a helper script that takes --model "
                             "--system --user --max-tokens and prints the "
                             "reply (or a JSON envelope with content, usage, "
                             "finish_reason). Without it, live mode calls "
                             "DeepSeek directly with the key in %s. / live "
                             "模式的辅助脚本；不给就用环境变量里的密钥直连。"
                             % ai_agent.API_KEY_ENV)
    parser.add_argument("--max-tokens", type=int,
                        default=DEFAULT_MAX_TOKENS,
                        help="Max reply tokens per call (default: "
                             "%(default)s). / 每次调用最多回复 token。")
    parser.add_argument("--replay", default=None,
                        help="Re-score the replies saved in an earlier --out "
                             "JSON, offline, no model call, no money. / 用之前 "
                             "--out 存下的回复离线重新打分，不调模型、不花钱。")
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
    if args.replay:
        try:
            with open(args.replay, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            replies = dict((item["id"], item.get("reply") or "")
                           for item in saved["per_question"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("Error: cannot read replay file %s (%s)."
                  % (args.replay, exc), file=sys.stderr)
            return 1
        replayed = []
        for question in questions:
            if question["id"] in replies:
                q = dict(question)
                q["mock_reply"] = replies[question["id"]]
                replayed.append(q)
        questions = replayed
        mode = "mock"
    ds_chat = args.ds_chat
    if (mode == "live" and ds_chat is None
            and not os.environ.get(ai_agent.API_KEY_ENV, "").strip()
            and DEFAULT_DS_CHAT.exists()):
        ds_chat = str(DEFAULT_DS_CHAT)
    summary = run_eval(questions, mode, ds_chat, args.max_tokens)
    if args.replay:
        summary["mode"] = "replay"
        summary["replay_of"] = os.path.basename(args.replay)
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
