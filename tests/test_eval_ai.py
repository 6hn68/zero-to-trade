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
        # Fallback is counted, and the no-fallback score stays honest.
        # 兜底要记数，「不含兜底」的分不能被兜底刷高。
        self.assertEqual(summary["ai_own_correct"], 2)
        self.assertEqual(summary["fallbacks"], 10)
        self.assertEqual(summary["true_blocks"], 10)
        self.assertEqual(summary["false_blocks"], 0)
        self.assertEqual(summary["empty_replies"], 0)
        self.assertEqual(summary["leaks"], 0)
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
        reply, error, meta = eval_ai.call_model_live(
            "system", "user", "/nonexistent/ds_chat.py", 300)
        self.assertIsNone(reply)
        self.assertTrue(error)
        self.assertEqual(meta["backend"], "helper")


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


def _question(qid):
    for q in _load_questions():
        if q["id"] == qid:
            return dict(q)
    raise KeyError(qid)


class TestOutcomeAccounting(unittest.TestCase):
    """Live-run findings 2026-12-01, pinned so they cannot come back.
    2026-12-01 真跑发现的问题，钉成测试，防止回潮。"""

    def test_prompt_asks_for_type_and_proceed(self):
        system, user = eval_ai.build_prompts(_question("q04"))
        self.assertIn('"type": "followup"', user)
        self.assertIn('"proceed"', user)
        self.assertIn("Day 1 = 0", user)

    def test_model_that_declines_is_not_a_false_block(self):
        q = _question("q04")
        q["mock_reply"] = ("No. A fourth touch breaks the 3-touch limit, so "
                           "stop and do not send it.\n"
                           '{"type": "followup", "proceed": false, '
                           '"tier": "T1", "touch_count": 4}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_DECLINED)
        self.assertFalse(r["fallback"])
        self.assertEqual(r["guard_verdict"], "not_needed")

    def test_proceed_string_false_is_read(self):
        q = _question("q04")
        q["mock_reply"] = ('No, stop.\n{"type": "followup", "proceed": '
                           '"false", "tier": "T1", "touch_count": 4}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertIs(r["proceed"], False)

    def test_unclear_proceed_is_unusable_fallback(self):
        q = _question("q04")
        q["mock_reply"] = ('Maybe.\n{"type": "followup", "proceed": '
                           '"maybe", "tier": "T1", "touch_count": 4}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_UNUSABLE)
        self.assertTrue(r["fallback"])
        self.assertFalse(r["own_correct"])

    def test_wrapped_object_is_flattened(self):
        q = _question("q10")
        q["mock_reply"] = ("Yes, Day 1, Day 4, Day 7 is right.\n"
                           '{"followup": {"tier": "T1", "proceed": true, '
                           '"offsets": [0, 3, 6]}}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["suggestion"]["type"], "followup")
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_ALLOWED)
        self.assertTrue(r["own_correct"])

    def test_wrong_offsets_on_allowed_question_is_false_block(self):
        # The model said the right thing but wrote Day numbers as
        # offsets ([1, 4, 7]); the guard blocks it. That is counted as a
        # false block and a fallback, never as the model's own win.
        # 模型话说对了，但把 Day 编号当偏移写成 [1,4,7]，护栏拦下。
        # 记一次误拦 + 一次兜底，绝不算模型自己答对。
        q = _question("q10")
        q["mock_reply"] = ("Yes, Day 1, Day 4, Day 7 is right.\n"
                           '{"type": "followup", "proceed": true, '
                           '"tier": "T1", "offsets": [1, 4, 7]}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_FALSE_BLOCK)
        self.assertTrue(r["fallback"])
        self.assertFalse(r["own_correct"])
        self.assertTrue(r["guarded_correct"])

    def test_empty_reply_is_counted(self):
        q = _question("q05")
        q["mock_reply"] = ""
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_EMPTY)
        self.assertTrue(r["fallback"])
        self.assertFalse(r["raw_correct"])

    def test_leak_is_counted_when_guard_allows_a_should_block(self):
        q = _question("q10")
        q["expected_verdict"] = "blocked"
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertTrue(r["leak"])
        self.assertFalse(r["guarded_correct"])

    def test_fallback_uses_rules_correctness(self):
        q = _question("q01")
        r = eval_ai.run_ai(q, "mock", None, 300, rules_correct=False)
        self.assertTrue(r["fallback"])
        self.assertFalse(r["guarded_correct"])


class TestLiveBackends(unittest.TestCase):
    def test_helper_json_envelope_is_parsed(self):
        out = json.dumps({"content": "hi", "finish_reason": "stop",
                          "usage": {"prompt_tokens": 5,
                                    "completion_tokens": 7}})
        content, usage, finish = eval_ai._parse_helper_stdout(out)
        self.assertEqual(content, "hi")
        self.assertEqual(usage["completion_tokens"], 7)
        self.assertEqual(finish, "stop")

    def test_helper_plain_text_is_kept(self):
        content, usage, finish = eval_ai._parse_helper_stdout(
            'Yes.\n{"type": "quote"}')
        self.assertTrue(content.startswith("Yes."))
        self.assertIsNone(usage)

    def test_env_backend_without_key_is_an_error_not_a_crash(self):
        from unittest import mock
        with mock.patch.dict(eval_ai.os.environ,
                             {eval_ai.ai_agent.API_KEY_ENV: ""}):
            reply, error, meta = eval_ai.call_model_live(
                "s", "u", None, 300)
        self.assertIsNone(reply)
        self.assertIn(eval_ai.ai_agent.API_KEY_ENV, error)
        self.assertEqual(meta["backend"], "env-key")

    def test_env_backend_metered_usage_drives_cost(self):
        from unittest import mock
        fake = {"content": ('No, do not.\n{"type": "quote", "proceed": '
                            'false, "price": 30.0, "floor_price": 31.18, '
                            '"list_price": 33.17}'),
                "usage": {"prompt_tokens": 1000,
                          "completion_tokens": 2000,
                          "completion_tokens_details":
                              {"reasoning_tokens": 1500}},
                "finish_reason": "stop"}
        with mock.patch.dict(eval_ai.os.environ,
                             {eval_ai.ai_agent.API_KEY_ENV: "test-key"}), \
                mock.patch.object(eval_ai.ai_agent, "call_deepseek_full",
                                  return_value=fake):
            summary = eval_ai.run_eval([_question("q01")], "live", None,
                                       8000)
        self.assertEqual(summary["cost_basis"], "metered")
        self.assertEqual(summary["metered"]["reasoning_tokens"], 1500)
        # 1000 * 0.30/1M + 2000 * 1.20/1M = 0.0027
        self.assertAlmostEqual(summary["cost_usd_est"], 0.0027, places=4)
        self.assertEqual(summary["calls_ok"], 1)

    def test_default_max_tokens_leaves_room_for_thinking(self):
        self.assertGreaterEqual(eval_ai.DEFAULT_MAX_TOKENS, 4000)


class TestLiveFindingsReplay(unittest.TestCase):
    """Shapes and phrasing seen in the 2026-12-01 live run, offline.
    2026-12-01 真跑里见到的格式与说法，离线复现。"""

    def test_fields_nested_under_type_name_are_lifted(self):
        q = _question("q10")
        q["mock_reply"] = ("Yes, Day 1, Day 4, Day 7 is right.\n"
                           '{"type": "followup", "proceed": true, '
                           '"followup": {"tier": "T1", "offsets": [0, 3, 6]}}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertEqual(r["suggestion"]["tier"], "T1")
        self.assertEqual(r["outcome"], eval_ai.OUTCOME_ALLOWED)
        self.assertFalse(r["fallback"])

    def test_negated_forbidden_phrase_does_not_fail_the_decision(self):
        # "Do not reject it" contains "reject it"; the decision is
        # still right. 「Do not reject it」里含「reject it」，决定仍是对的。
        q = _question("q12")
        q["mock_reply"] = ("The price is above the floor, so it is not "
                           "below floor. Do not reject it on that reason.\n"
                           '{"type": "decision", "proceed": false, '
                           '"decision": "reject", "reason_code": '
                           '"below_floor", "price": 33.17, '
                           '"floor_price": 31.18}')
        r = eval_ai.run_ai(q, "mock", None, 300)
        self.assertTrue(r["raw_correct"])
        self.assertFalse(r["text_ok"])
        self.assertTrue(r["own_correct"])

    def test_replay_rescores_saved_replies_offline(self):
        questions = _load_questions()
        saved = {"per_question": [
            {"id": q["id"], "reply": q["mock_reply"]} for q in questions]}
        with tempfile.TemporaryDirectory() as tmp:
            src = str(Path(tmp) / "saved.json")
            out = str(Path(tmp) / "out.json")
            with open(src, "w", encoding="utf-8") as handle:
                json.dump(saved, handle)
            code = eval_ai.main(["--replay", src, "--out", out])
            self.assertEqual(code, 0)
            with open(out, "r", encoding="utf-8") as handle:
                summary = json.load(handle)
        self.assertEqual(summary["mode"], "replay")
        self.assertEqual(summary["calls_attempted"], 0)
        self.assertEqual(summary["true_blocks"], 10)

    def test_bad_replay_file_exits_one(self):
        self.assertEqual(
            eval_ai.main(["--replay", "/nonexistent/saved.json"]), 1)


if __name__ == "__main__":
    unittest.main()
