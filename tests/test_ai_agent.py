#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/ai_agent.py — the thin AI layer (route 1, round 5).

Rules / 规则：
  * No network, no real model, no money: every model call goes through
    an injected fake (model_fn). 不联网、不调真模型、不花钱：
    模型调用一律走注入的假函数。
  * The fake model returns canned plan JSON; the tools it names are the
    real scripts, run in a temp working directory so their logs never
    dirty the repo copy. 假模型只回写死的计划 JSON；计划里点的工具是真脚本，
    在临时目录里跑，日志不脏仓库副本。
  * Example data is fictional. 示例数据全部虚构。
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ai_agent  # noqa: E402


def fake_plan_ok(prompt):
    """A well-formed plan: score the example leads, then look up a rule.
    一个格式正确的计划：先给示例线索打分，再查一条市场规则。"""
    return json.dumps({"steps": [
        {"tool": "lead_score",
         "args": ["examples/leads_example.csv", "--format", "json"],
         "why": "Rank today's leads first."},
        {"tool": "market_rules",
         "args": ["--country", "Nigeria"],
         "why": "Check the rule for the top lead's market."},
    ]})


def fake_plan_garbage(prompt):
    """Not JSON at all. 根本不是 JSON。"""
    return "Sure! Here is your plan: first score the leads, then..."


def fake_plan_no_steps(prompt):
    """JSON, but no steps list. 是 JSON，但没有 steps 列表。"""
    return json.dumps({"answer": "I cannot do that with these tools."})


def fake_plan_bad_tool(prompt):
    """Names a tool that does not exist. 点了一个不存在的工具。"""
    return json.dumps({"steps": [
        {"tool": "send_whatsapp", "args": ["hello"],
         "why": "This tool does not exist."},
    ]})


def fake_plan_one_bad_step(prompt):
    """First step is bad (unknown tool), second is good: the good one
    must still run. 第一步坏（工具不存在），第二步好：好的那步必须照常跑。"""
    return json.dumps({"steps": [
        {"tool": "send_whatsapp", "args": ["hello"], "why": "Bad step."},
        {"tool": "market_rules", "args": ["--country", "Nigeria"],
         "why": "Good step."},
    ]})


class TestOffByDefault(unittest.TestCase):
    def test_no_ai_flag_prints_note_and_exits_zero(self):
        code = ai_agent.main(["--goal", "Score today's leads"])
        self.assertEqual(code, 0)

    def test_no_args_needs_goal(self):
        code = ai_agent.main([])
        self.assertEqual(code, 2)

    def test_off_mode_never_calls_the_model(self):
        def boom(prompt):
            raise AssertionError("model must not be called when off")
        code = ai_agent.main(["--goal", "Score today's leads"],
                             model_fn=boom)
        self.assertEqual(code, 0)


class TestMissingKey(unittest.TestCase):
    def test_ai_without_key_errors_and_names_the_env_var(self):
        env = dict(os.environ)
        env.pop(ai_agent.API_KEY_ENV, None)
        old = os.environ.get(ai_agent.API_KEY_ENV)
        if ai_agent.API_KEY_ENV in os.environ:
            del os.environ[ai_agent.API_KEY_ENV]
        try:
            import io
            from contextlib import redirect_stderr
            err = io.StringIO()
            with redirect_stderr(err):
                code = ai_agent.main(["--ai", "--goal", "Score leads"])
            self.assertEqual(code, 2)
            self.assertIn(ai_agent.API_KEY_ENV, err.getvalue())
        finally:
            if old is not None:
                os.environ[ai_agent.API_KEY_ENV] = old


class TestPlanParsing(unittest.TestCase):
    def test_valid_json_plan(self):
        steps = ai_agent.parse_plan(fake_plan_ok("x"))
        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0]["tool"], "lead_score")
        self.assertEqual(steps[0]["args"],
                         ["examples/leads_example.csv", "--format", "json"])
        self.assertEqual(steps[1]["tool"], "market_rules")

    def test_plan_wrapped_in_prose_still_parses(self):
        reply = ("Here is the plan:\n"
                 + fake_plan_ok("x") + "\nHope that helps!")
        steps = ai_agent.parse_plan(reply)
        self.assertEqual(len(steps), 2)

    def test_garbage_reply_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan(fake_plan_garbage("x"))
        self.assertIn("not a JSON plan", str(ctx.exception))

    def test_json_without_steps_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan(fake_plan_no_steps("x"))
        self.assertIn("steps", str(ctx.exception))

    def test_unknown_tool_only_plan_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan(fake_plan_bad_tool("x"))
        self.assertIn("no runnable steps", str(ctx.exception))

    def test_bad_step_skipped_good_step_kept(self):
        steps = ai_agent.parse_plan(fake_plan_one_bad_step("x"))
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["tool"], "market_rules")


class TestToolCalls(unittest.TestCase):
    def test_tool_success_captures_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = ai_agent.run_tool(
                "market_rules", ["--country", "Nigeria"],
                cwd=Path(tmp))
            self.assertEqual(result["returncode"], 0)
            self.assertIn("Nigeria", result["stdout"])

    def test_tool_failure_returns_stderr_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = ai_agent.run_tool(
                "lead_score", ["does_not_exist.csv"],
                cwd=Path(tmp))
            self.assertNotEqual(result["returncode"], 0)
            # The tool's own error must come back, not be swallowed.
            # 工具自己的报错必须原样回来，不许吞掉。
            self.assertTrue(result["stderr"].strip())

    def test_tool_timeout_is_reported_not_a_crash(self):
        result = ai_agent.run_tool("market_rules", ["--country", "Nigeria"],
                                   timeout=0)
        self.assertEqual(result["returncode"], -1)
        self.assertIn("timed out", result["stderr"])


class TestMemory(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "ai_memory.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_then_read_back(self):
        memory = ai_agent.Memory(self.path)
        memory.add("Sample Trading Co", "Sent first email")
        memory.add("Sample Trading Co", "Replied, asked for quote")
        entries = memory.entries("Sample Trading Co")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["text"], "Sent first email")
        self.assertEqual(entries[1]["text"], "Replied, asked for quote")
        self.assertTrue(all("ts" in e for e in entries))

    def test_unknown_client_reads_empty(self):
        memory = ai_agent.Memory(self.path)
        self.assertEqual(memory.entries("Nobody Here"), [])

    def test_clients_listed_sorted(self):
        memory = ai_agent.Memory(self.path)
        memory.add("Zebra Ltd", "x")
        memory.add("Alpha Ltd", "y")
        self.assertEqual(memory.clients(), ["Alpha Ltd", "Zebra Ltd"])

    def test_memory_file_round_trips_as_json(self):
        memory = ai_agent.Memory(self.path)
        memory.add("Sample Trading Co", "First touch")
        with open(self.path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["clients"]["Sample Trading Co"][0]["text"],
                         "First touch")

    def test_corrupt_memory_file_fails_loudly(self):
        self.path.write_text("{not json", encoding="utf-8")
        memory = ai_agent.Memory(self.path)
        with self.assertRaises(ai_agent.AgentError):
            memory.entries("Sample Trading Co")


class TestAgentRunWithFakeModel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)
        self.memory_path = self.cwd / "ai_memory.json"

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, model_fn, client=None):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ai_agent.run_agent(
                "Score today's leads", "fake-key-for-test",
                model_fn=model_fn,
                memory_path=self.memory_path, client=client)
        return code, out.getvalue(), err.getvalue()

    def test_full_run_executes_plan_and_prints_it(self):
        code, out, _err = self._run(fake_plan_ok)
        self.assertEqual(code, 0)
        self.assertIn("Plan", out)
        self.assertIn("lead_score", out)
        self.assertIn("market_rules", out)
        self.assertIn("2 ok, 0 failed", out)

    def test_run_records_memory_for_client(self):
        code, out, _err = self._run(fake_plan_ok,
                                    client="Sample Trading Co")
        self.assertEqual(code, 0)
        memory = ai_agent.Memory(self.memory_path)
        entries = memory.entries("Sample Trading Co")
        self.assertEqual(len(entries), 1)
        self.assertIn("2/2 steps ok", entries[0]["text"])

    def test_garbage_plan_exits_one_with_clear_error(self):
        code, _out, err = self._run(fake_plan_garbage)
        self.assertEqual(code, 1)
        self.assertIn("not a JSON plan", err)

    def test_model_timeout_is_a_clean_error_not_a_crash(self):
        def timeout_model(prompt):
            raise ai_agent.AgentError(
                "DeepSeek request timed out after 120 seconds. Try again.")
        code, _out, err = self._run(timeout_model)
        self.assertEqual(code, 1)
        self.assertIn("timed out", err)


class TestMemoryCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self._tmp.name) / "ai_memory.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_memory_add_and_list_round_trip(self):
        code = ai_agent.main(["--memory-add", "Sent first email",
                              "--client", "Sample Trading Co",
                              "--memory-path", self.path])
        self.assertEqual(code, 0)
        code = ai_agent.main(["--memory-list",
                              "--client", "Sample Trading Co",
                              "--memory-path", self.path])
        self.assertEqual(code, 0)

    def test_memory_add_without_client_errors(self):
        code = ai_agent.main(["--memory-add", "Sent first email",
                              "--memory-path", self.path])
        self.assertEqual(code, 2)

    def test_memory_list_empty_is_not_an_error(self):
        code = ai_agent.main(["--memory-list",
                              "--memory-path", self.path])
        self.assertEqual(code, 0)


class TestDefaultMemoryPathIsGitignored(unittest.TestCase):
    """The default memory file must never show up in git status.
    默认记忆文件绝不能出现在 git status 里。
    Same trick as test_gitignore_state_files.py: a temp git repo with
    the real .gitignore in it (the work copy here has no .git)."""

    @classmethod
    def setUpClass(cls):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git 不可用，跳过")
        cls._tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls._tmp.name)
        proc = subprocess.run(["git", "init", "-q"], capture_output=True,
                              cwd=cls.repo)
        assert proc.returncode == 0, proc.stderr
        shutil.copyfile(REPO_ROOT / ".gitignore", cls.repo / ".gitignore")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _is_ignored(self, relpath):
        proc = subprocess.run(["git", "check-ignore", "-q", relpath],
                              capture_output=True, cwd=self.repo)
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc.returncode == 0

    def test_default_memory_path_is_ignored(self):
        rel = str(ai_agent.default_memory_path()
                  .relative_to(ai_agent.repo_root()))
        self.assertTrue(self._is_ignored(rel),
                        "%s 应该被 .gitignore 挡住" % rel)

    def test_default_path_is_under_private(self):
        self.assertEqual(
            ai_agent.default_memory_path().parent.name, "private")


class TestPlanParsingEdges(unittest.TestCase):
    """Malformed plans beyond plain garbage: every shape must fail
    loudly or skip cleanly, never crash. 乱格式计划的边角：
    每种形状都要么大声报错、要么干净跳过，绝不崩。"""

    def test_steps_as_string_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan('{"steps": "lead_score"}')
        self.assertIn("steps", str(ctx.exception))

    def test_top_level_list_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan(
                '[{"tool": "lead_score", "args": []}]')
        self.assertIn("steps", str(ctx.exception))

    def test_step_not_an_object_is_skipped_good_step_kept(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            steps = ai_agent.parse_plan(json.dumps({"steps": [
                "lead_score",
                {"tool": "market_rules", "args": ["--country", "Nigeria"],
                 "why": "Good step."},
            ]}))
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["tool"], "market_rules")
        self.assertIn("not an object", err.getvalue())

    def test_non_string_args_skipped_good_step_kept(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            steps = ai_agent.parse_plan(json.dumps({"steps": [
                {"tool": "lead_score", "args": [123],
                 "why": "Args must be strings."},
                {"tool": "market_rules", "args": ["--country", "Nigeria"],
                 "why": "Good step."},
            ]}))
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["tool"], "market_rules")
        self.assertIn("list of strings", err.getvalue())

    def test_args_not_a_list_skipped(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            steps = ai_agent.parse_plan(json.dumps({"steps": [
                {"tool": "lead_score", "args": "--format json",
                 "why": "Args must be a list."},
                {"tool": "market_rules", "args": ["--country", "Nigeria"],
                 "why": "Good step."},
            ]}))
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["tool"], "market_rules")

    def test_none_reply_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            ai_agent.parse_plan(None)
        self.assertIn("not text", str(ctx.exception))


class _FakeResponse(object):
    """A stub for urllib's response: context manager + .read().
    urllib 返回值的替身：支持 with 语句和 .read()。"""

    def __init__(self, payload):
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._payload


def _deepseek_envelope(content):
    """A minimal chat-completions envelope, DeepSeek-shaped.
    最小的 chat-completions 返回包，DeepSeek 的形状。"""
    return json.dumps({"id": "chatcmpl-test", "object": "chat.completion",
                       "choices": [{"index": 0, "message":
                                    {"role": "assistant",
                                     "content": content}}]})


class TestCallDeepseekUrlopen(unittest.TestCase):
    """The real urllib path in call_deepseek, with urlopen stubbed.
    Route 1 only tested an injected fake model; this covers the actual
    HTTP layer: envelope parsing, HTTP errors, timeouts, bad bodies.
    call_deepseek 真正的 urllib 路径（urlopen 换成替身，不联网）：
    第 1 路只测了注入的假模型，这里补真的 HTTP 层——返回包解析、
    HTTP 报错、超时、坏 body。"""

    def _call(self, side_effect=None, return_value=None):
        if side_effect is not None:
            patcher = mock.patch.object(
                ai_agent.urllib.request, "urlopen",
                side_effect=side_effect)
        else:
            patcher = mock.patch.object(
                ai_agent.urllib.request, "urlopen",
                return_value=return_value)
        with patcher:
            return ai_agent.call_deepseek("hi", "test-key")

    def test_happy_path_parses_envelope(self):
        content = '{"steps": []}'
        got = self._call(return_value=_FakeResponse(
            _deepseek_envelope(content)))
        self.assertEqual(got, content)

    def test_request_shape_is_deepseek_flash_post(self):
        seen = {}

        def fake_open(request, timeout=None):
            seen["url"] = request.full_url
            seen["method"] = request.get_method()
            seen["headers"] = dict(request.header_items())
            seen["body"] = json.loads(request.data.decode("utf-8"))
            seen["timeout"] = timeout
            return _FakeResponse(_deepseek_envelope("ok"))

        with mock.patch.object(ai_agent.urllib.request, "urlopen",
                               side_effect=fake_open):
            got = ai_agent.call_deepseek("hi", "test-key", timeout=7)
        self.assertEqual(got, "ok")
        self.assertEqual(seen["url"], ai_agent.API_URL)
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["body"]["model"], "deepseek-flash")
        self.assertEqual(seen["timeout"], 7)
        self.assertIn("Authorization", seen["headers"])
        # The key travels in a header, never in the body or the URL.
        # 密钥只走 header，绝不进 body 或 URL。
        self.assertNotIn("test-key", json.dumps(seen["body"]))
        self.assertNotIn("test-key", seen["url"])

    def test_http_error_reports_code_and_provider_reason(self):
        body = io.BytesIO(
            b'{"error": {"message": "Insufficient balance"}}')
        err = urllib.error.HTTPError(
            ai_agent.API_URL, 402, "Payment Required", {}, body)
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(side_effect=err)
        self.assertIn("HTTP 402", str(ctx.exception))
        self.assertIn("Insufficient balance", str(ctx.exception))

    def test_url_error_reports_cannot_reach(self):
        err = urllib.error.URLError(ConnectionRefusedError("refused"))
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(side_effect=err)
        self.assertIn("cannot reach", str(ctx.exception))

    def test_wrapped_timeout_is_reported_as_timeout(self):
        # This is the timeout a real urlopen actually raises: the
        # socket TimeoutError wrapped in URLError. It must read as a
        # timeout ("timed out after 120 seconds"), not as "cannot reach".
        # 真实超时的样子：socket 的 TimeoutError 被 urlopen 包进
        # URLError。必须报成"超时"，不能报成"连不上"。
        err = urllib.error.URLError(TimeoutError("timed out"))
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(side_effect=err)
        self.assertIn("timed out after 120 seconds", str(ctx.exception))
        self.assertNotIn("cannot reach", str(ctx.exception))

    def test_bare_timeout_is_reported_as_timeout(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(side_effect=TimeoutError("timed out"))
        self.assertIn("timed out after 120 seconds", str(ctx.exception))

    def test_non_json_body_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(return_value=_FakeResponse("not json at all"))
        self.assertIn("cannot read", str(ctx.exception))

    def test_envelope_without_choices_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(return_value=_FakeResponse('{"id": "x"}'))
        self.assertIn("cannot read", str(ctx.exception))

    def test_empty_content_fails_loudly(self):
        with self.assertRaises(ai_agent.AgentError) as ctx:
            self._call(return_value=_FakeResponse(
                _deepseek_envelope("   ")))
        self.assertIn("empty reply", str(ctx.exception))


class TestAgentRunFailureHandling(unittest.TestCase):
    """End-to-end failure handling: unknown tools, bad args, a tool
    that fails mid-plan, a model that blows up unexpectedly.
    端到端失败处理：未知工具、坏参数、计划中途工具失败、
    模型以预料之外的方式炸掉。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, model_fn):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ai_agent.run_agent(
                "Score today's leads", "fake-key-for-test",
                model_fn=model_fn, cwd=self.cwd)
        return code, out.getvalue(), err.getvalue()

    def test_unexpected_model_exception_exits_one_without_traceback(self):
        def boom(prompt):
            raise RuntimeError("something unexpected broke")

        code, _out, err = self._run(boom)
        self.assertEqual(code, 1)
        self.assertIn("unexpectedly", err)
        self.assertIn("RuntimeError", err)
        self.assertNotIn("Traceback", err)

    def test_model_returning_none_exits_one_cleanly(self):
        def none_model(prompt):
            return None

        code, _out, err = self._run(none_model)
        self.assertEqual(code, 1)
        self.assertIn("not text", err)
        self.assertNotIn("Traceback", err)

    def test_unknown_tool_plus_good_tool_full_run(self):
        code, out, err = self._run(fake_plan_one_bad_step)
        self.assertEqual(code, 0)
        self.assertIn("unknown tool", err)
        self.assertIn("market_rules", out)
        self.assertIn("1 ok, 0 failed", out)

    def test_failing_tool_keeps_later_steps_running(self):
        def plan(prompt):
            return json.dumps({"steps": [
                {"tool": "lead_score", "args": ["does_not_exist.csv"],
                 "why": "This one will fail."},
                {"tool": "market_rules", "args": ["--country", "Nigeria"],
                 "why": "This one must still run."},
            ]})

        code, out, err = self._run(plan)
        self.assertEqual(code, 1)
        # The good step still ran after the failure.
        # 失败那步之后，好的那步照常跑了。
        self.assertIn("market_rules", out)
        self.assertIn("Nigeria", out)
        self.assertIn("1 ok, 1 failed", out)
        # The failing tool's own error came back verbatim on stderr.
        # 失败工具自己的报错原样回到 stderr。
        self.assertIn("does_not_exist.csv", err)
        self.assertTrue(err.strip())


class TestCallDeepseekFull(unittest.TestCase):
    """Thinking models spend max_tokens on reasoning first (2026-12-01).
    推理模型先把 max_tokens 花在思考上（2026-12-01 实测）。"""

    def _envelope(self, content, finish, usage=None):
        env = {"choices": [{"index": 0, "finish_reason": finish,
                            "message": {"role": "assistant",
                                        "content": content}}]}
        if usage is not None:
            env["usage"] = usage
        return json.dumps(env)

    def test_max_tokens_is_sent(self):
        seen = {}

        def fake_open(request, timeout=None):
            seen["body"] = json.loads(request.data.decode("utf-8"))
            return _FakeResponse(self._envelope("ok", "stop"))

        with mock.patch.object(ai_agent.urllib.request, "urlopen",
                               side_effect=fake_open):
            ai_agent.call_deepseek("hi", "test-key")
        self.assertEqual(seen["body"]["max_tokens"],
                         ai_agent.DEFAULT_MAX_TOKENS)
        self.assertGreaterEqual(ai_agent.DEFAULT_MAX_TOKENS, 4000)

    def test_empty_reply_cut_by_length_says_so(self):
        with mock.patch.object(
                ai_agent.urllib.request, "urlopen",
                return_value=_FakeResponse(self._envelope("", "length"))):
            with self.assertRaises(ai_agent.AgentError) as ctx:
                ai_agent.call_deepseek("hi", "test-key", max_tokens=300)
        self.assertIn("max_tokens", str(ctx.exception))
        self.assertIn("300", str(ctx.exception))

    def test_full_returns_usage_and_finish(self):
        usage = {"prompt_tokens": 3, "completion_tokens": 9}
        with mock.patch.object(
                ai_agent.urllib.request, "urlopen",
                return_value=_FakeResponse(
                    self._envelope("ok", "stop", usage))):
            got = ai_agent.call_deepseek_full(
                [{"role": "user", "content": "hi"}], "test-key")
        self.assertEqual(got["content"], "ok")
        self.assertEqual(got["usage"], usage)
        self.assertEqual(got["finish_reason"], "stop")


if __name__ == "__main__":
    unittest.main()
