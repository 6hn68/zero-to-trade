import io
import json
import unittest

from tradekit import mcp


def rpc(method, params=None, msg_id=1):
    msg = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        msg["params"] = params
    return mcp.handle(msg)


class TestMcp(unittest.TestCase):
    def test_initialize_echoes_supported_protocol(self):
        r = rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(r["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(r["result"]["serverInfo"]["name"], "tradekit")

    def test_initialize_unknown_protocol_falls_back(self):
        r = rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(r["result"]["protocolVersion"],
                         mcp.DEFAULT_PROTOCOL)

    def test_notification_gets_no_reply(self):
        self.assertIsNone(mcp.handle(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_tools_list_has_schemas(self):
        tools = rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"check_inquiry", "suggest_hs_code",
                                 "quote_ladder", "plan_load",
                                 "match_buyers", "size_info"})
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertTrue(t["inputSchema"]["required"])

    def test_call_hs(self):
        r = rpc("tools/call", {"name": "suggest_hs_code", "arguments": {
            "description": "new truck tyre 315/80R22.5"}})
        self.assertFalse(r["result"]["isError"])
        codes = [s["code"] for s in
                 r["result"]["structuredContent"]["suggestions"]]
        self.assertIn("401120", codes)

    def test_call_quote_matches_cli_math(self):
        r = rpc("tools/call", {"name": "quote_ladder", "arguments": {
            "exw_unit": 118, "qty": 240, "inland_total": 350,
            "port_total": 420, "freight_total": 4200,
            "insurance_rate": 0.003}})
        self.assertEqual(r["result"]["structuredContent"]["CIF"], 139.17)

    def test_call_unknown_tool_is_tool_error(self):
        r = rpc("tools/call", {"name": "nope", "arguments": {}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("unknown tool", r["result"]["content"][0]["text"])

    def test_call_missing_argument_is_tool_error(self):
        r = rpc("tools/call", {"name": "check_inquiry", "arguments": {}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("missing argument", r["result"]["content"][0]["text"])

    def test_unknown_method_is_protocol_error(self):
        r = rpc("resources/list")
        self.assertEqual(r["error"]["code"], -32601)

    def test_serve_round_trip_and_parse_error(self):
        inp = io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
            "not json\n"
            '{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        out = io.StringIO()
        mcp.serve(inp, out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"], {})
        self.assertEqual(lines[1]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
