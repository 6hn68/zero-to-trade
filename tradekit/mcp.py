"""MCP server over stdio: python -m tradekit mcp

Speaks the Model Context Protocol (JSON-RPC 2.0, one message per line)
so an AI agent can call the same functions the CLI exposes: inquiry
check, HS suggestion, quote ladder, container load, buyer matching and
tyre size lookup. Standard library only, no network, no file access:
buyer matching takes the profile and buyer list inline as JSON values,
not paths, so the agent cannot read arbitrary files through this server.

Implemented methods: initialize, ping, tools/list, tools/call.
Notifications (messages without an id) get no reply, per JSON-RPC.
"""
import json
import sys

from . import __version__, buyers, hs, inquiry, load, quote, sizes

SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
DEFAULT_PROTOCOL = "2025-06-18"


def _tool(name, description, properties, required):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
        },
    }


_NUM = {"type": "number"}
_STR = {"type": "string"}

TOOLS = [
    _tool("check_inquiry",
          "Score a buyer's inquiry text: sizes, quantity, port, incoterm, "
          "payment and lead time found, what is missing, and follow-up "
          "questions to ask.",
          {"text": _STR}, ["text"]),
    _tool("suggest_hs_code",
          "Suggest 6-digit HS codes (4011-4013) for a tyre or tube from a "
          "plain description. Suggestion only, not a customs ruling.",
          {"description": _STR}, ["description"]),
    _tool("quote_ladder",
          "EXW to FOB/CFR/CIF unit prices. Shipment costs are totals for "
          "the whole shipment and are spread over qty. insurance_rate is "
          "a fraction, e.g. 0.003.",
          {"exw_unit": _NUM, "qty": {"type": "integer"},
           "inland_total": _NUM, "port_total": _NUM,
           "freight_total": _NUM, "insurance_rate": _NUM},
          ["exw_unit", "qty"]),
    _tool("plan_load",
          "How many tyres of a size fit in a container (20GP, 40GP, "
          "40HQ), with a weight check when unit_kg is given. Geometry "
          "only unless history (past loads) is supplied.",
          {"size": _STR, "container": _STR, "unit_kg": _NUM,
           "history": {"type": "array", "items": {"type": "object"}}},
          ["size", "container"]),
    _tool("match_buyers",
          "Rank buyers for a seller profile. profile and buyers are the "
          "same JSON structures the CLI reads from files. Certificates "
          "are a hard gate; contacts without a source are dropped.",
          {"profile": {"type": "object"},
           "buyers": {"type": "array", "items": {"type": "object"}},
           "mode": {"type": "string", "enum": ["rules", "bm25", "hybrid"]},
           "top": {"type": "integer"}},
          ["profile", "buyers"]),
    _tool("size_info",
          "Dimensions of a tyre size and the nearest sizes by width and "
          "overall diameter on the same rim. Nearest by dimensions only, "
          "not a fitment recommendation.",
          {"size": _STR}, ["size"]),
]


def call_tool(name, args):
    """Run one tool and return its result as plain data."""
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    if name == "check_inquiry":
        return inquiry.check(args["text"])
    if name == "suggest_hs_code":
        return {"suggestions": hs.suggest(args["description"])}
    if name == "quote_ladder":
        return quote.ladder(
            args["exw_unit"], args["qty"],
            inland_total=args.get("inland_total", 0.0),
            port_total=args.get("port_total", 0.0),
            freight_total=args.get("freight_total", 0.0),
            insurance_rate=args.get("insurance_rate", 0.0))
    if name == "plan_load":
        return load.plan(args["size"], args["container"],
                         unit_kg=args.get("unit_kg"),
                         history=args.get("history"))
    if name == "match_buyers":
        rows = buyers.rank(args["profile"], args["buyers"],
                           mode=args.get("mode", "rules"),
                           top=args.get("top", 10))
        return {"matches": rows,
                "filtered_out": [{"name": n, "reason": why}
                                  for n, why in buyers.excluded(
                                      args["profile"], args["buyers"])]}
    if name == "size_info":
        return sizes.info(args["size"])
    raise ValueError(f"unknown tool: {name}")


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


def handle(msg):
    """One JSON-RPC message in, one response dict out (None for
    notifications, which must not be answered)."""
    if not isinstance(msg, dict):
        return _error(None, -32600, "invalid request")
    method = msg.get("method")
    msg_id = msg.get("id")
    if msg_id is None:
        return None
    params = msg.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
        return _result(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "tradekit", "version": __version__},
        })
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        try:
            data = call_tool(name, params.get("arguments") or {})
        except KeyError as e:
            data, is_error = f"missing argument: {e.args[0]}", True
        except (ValueError, TypeError) as e:
            data, is_error = str(e), True
        else:
            is_error = False
        text = data if is_error else json.dumps(data, ensure_ascii=False)
        result = {"content": [{"type": "text", "text": text}],
                  "isError": is_error}
        if not is_error:
            result["structuredContent"] = data
        return _result(msg_id, result)
    return _error(msg_id, -32601, f"method not found: {method}")


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            resp = _error(None, -32700, "parse error")
        else:
            resp = handle(msg)
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
