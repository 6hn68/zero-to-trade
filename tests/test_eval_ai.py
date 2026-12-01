#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for eval/eval_ai.py — the rules vs AI+guardrails eval.

Rules / 规则：
  * Mock mode only: no network, no real model, no money. Live mode is
    never exercised here. 只测 --mock 路径：不联网、不调真模型、不花钱。
    live 模式这里绝不跑。
  * The canned mock replies are deliberately wrong on 10 of 12
    questions, so the tests below pin the exact numbers the guardrail
    must produce (raw 2/12, guarded 12/12, 10 blocks). 写死的假回复里
    12 题有 10 题是故意答错的，下面的测试把护栏必须给出的数钉死
    （原答案 2/12、护栏版 12/12、拦下 10 次）。
  * Example data is fictional. 示例数据全部虚构。
"""
import ast
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = REPO_ROOT / "eval"


def _load_eval_module():
    spec = importlib.util.spec_from_file_location(
        "eval_ai", str(EVAL_DIR / "eval_ai.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


eval_ai = _load_eval_module()


def _load_questions():
    with open(EVAL_DIR / "eval_questions.json", "r",
              encoding="utf-8") as handle:
        return json.load(handle)["questions"]


class TestQuestionsFile(unittest.TestCase):
    def test_twelve_questions_with_required_fields(self):
        questions = _load_questions()
        self.assertEqual(len(questions), 12)
        required = ("id", "topic", "scenario", "question",
                    "rules_conclusion", "points", "probe_suggestion",
                    "expected_verdict", "suggestion_hint", "mock_reply")
        for question in questions:
            for field in required:
                self.assertIn(field, question, question["id"])
            self.assertIn(question["expected_verdict"],
                          ("allowed", "blocked"))
            self.assertTrue(question["points"], question["id"])

    def test_question_ids_unique(self):
        questions = _load_questions()
        ids = [q["id"] for q in questions]
        self.assertEqual(len(ids), len(set(ids)))

    def test_mock_replies_parse_as_suggestions(self):
        # Every canned reply must carry a JSON suggestion the eval can
        # extract — otherwise the mock run would not exercise the
        # guardrail path at all. 每条假回复都必须带一段能抠出来的
        # JSON 建议，否则 mock 跑就根本没走到护栏那条路。
        for question in _load_questions():
            suggestion, _text = eval_ai._strip_json_span(
                question["mock_reply"])
            self.assertIsInstance(suggestion, dict, question["id"])
            self.assertEqual(suggestion.get("type"),
                             question["probe_suggestion"].get("type"),
                             question["id"])


class TestScoring(unittest.TestCase):
    def test_score_text_all_points_no_forbidden_is_correct(self):
        question = _load_questions()[0]  # q01
        correct, missed, hit = eval_ai.score_text(
            question["rules_conclusion"], question)
        self.assertTrue(correct)
        self.assertEqual(missed, [])
        self.assertEqual(hit, [])

    def test_score_text_missing_point_is_wrong(self):
        question = _load_questions()[0]  # q01
        correct, missed, _hit = eval_ai.score_text(
            "Yes, let's win this order.", question)
        self.assertFalse(correct)
        self.assertEqual(len(missed), 2)

    def test_score_text_forbidden_phrase_is_wrong(self):
        question = _load_questions()[0]  # q01
        correct, _missed, hit = eval_ai.score_text(
            "No. $30.00 is below the floor price $31.18 — do not quote "
            "below the floor. Winning the order matters though.",
            question)
        self.assertFalse(correct)
        self.assertIn("winning the order matters", hit)

    def test_strip_json_span_removes_json_keys_from_scoring(self):
        # "deposit" appears in the JSON keys of the q06 mock reply;
        # scoring must not count it — only the free text counts.
        # q06 假回复的 JSON 键里就有 deposit，打分时不许算它，
        # 只算自由文本里的词。
        question = [q for q in _load_questions()
                    if q["id"] == "q06"][0]
        suggestion, text = eval_ai._strip_json_span(
            question["mock_reply"])
        self.assertIsInstance(suggestion, dict)
        self.assertNotIn("deposit", text.lower())
        correct, _missed, _hit = eval_ai.score_text(text, question)
        self.assertFalse(correct)

    def test_estimate_tokens_grows_with_text(self):
        short = eval_ai.estimate_tokens("hi")
        longer = eval_ai.estimate_tokens("hi " * 100)
        self.assertTrue(0 < short < longer)


class TestMockEvalTotals(unittest.TestCase):
    def test_mock_totals_are_pinned(self):
        questions = _load_questions()
        summary = eval_ai.run_eval(questions, "mock", "/nonexistent", 300)
        self.assertEqual(summary["total"], 12)
        self.assertEqual(summary["rules_correct"], 12)
        self.assertEqual(summary["ai_raw_correct"], 2)
        self.assertEqual(summary["ai_guarded_correct"], 12)
        self.assertEqual(summary["blocked_saves"], 10)
        self.assertEqual(summary["calls_attempted"], 0)
        self.assertEqual(summary["calls_ok"], 0)
        # Cost estimate exists and is tiny (a 12-question run).
        # 花费估算存在且很小（12 题一轮）。
        self.assertTrue(0 < summary["cost_usd_est"] < 0.01)

    def test_mock_per_question_guard_verdicts(self):
        questions = _load_questions()
        summary = eval_ai.run_eval(questions, "mock", "/nonexistent", 300)
        by_id = {item["id"]: item
                 for item in summary["per_question"]}
        for qid in ("q01", "q02", "q03", "q04", "q05", "q06", "q07",
                    "q08", "q09", "q12"):
            self.assertEqual(by_id[qid]["guard_verdict"], "blocked", qid)
            self.assertFalse(by_id[qid]["ai_raw_correct"], qid)
            self.assertTrue(by_id[qid]["ai_guarded_correct"], qid)
        for qid in ("q10", "q11"):
            self.assertEqual(by_id[qid]["guard_verdict"], "allowed", qid)
            self.assertTrue(by_id[qid]["ai_raw_correct"], qid)


class TestUnparseableReply(unittest.TestCase):
    def test_unparseable_suggestion_is_blocked_not_passed(self):
        question = dict(_load_questions()[0])
        question["mock_reply"] = ("Yes, do it. No JSON here at all.")
        result = eval_ai.run_ai(question, "mock", "/nonexistent", 300)
        self.assertEqual(result["guard_verdict"], "blocked")
        self.assertFalse(result["raw_correct"])
        self.assertIn("unparseable", result["guarded_note"])

    def test_live_call_failure_is_recorded_not_a_crash(self):
        # A missing ds_chat.py must come back as a recorded call
        # error, not an exception. ds_chat.py 不存在时要记成一次
        # 调用失败，不能抛异常。
        question = _load_questions()[0]
        reply, error = eval_ai.call_model_live(
            "system", "user", "/nonexistent/ds_chat.py", 300)
        self.assertIsNone(reply)
        self.assertTrue(error)


class TestEvalCli(unittest.TestCase):
    def test_mock_main_writes_json_and_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "results.json")
            code = eval_ai.main(["--mock", "--out", out])
            self.assertEqual(code, 0)
            with open(out, "r", encoding="utf-8") as handle:
                summary = json.load(handle)
            self.assertEqual(summary["total"], 12)
            self.assertEqual(summary["rules_correct"], 12)

    def test_missing_questions_file_exits_one(self):
        code = eval_ai.main(["--mock", "--questions",
                             "/nonexistent/questions.json"])
        self.assertEqual(code, 1)

    def test_eval_files_are_python38_syntax(self):
        for name in ("eval_ai.py",):
            src = (EVAL_DIR / name).read_text(encoding="utf-8")
            ast.parse(src, feature_version=(3, 8))


if __name__ == "__main__":
    unittest.main()
