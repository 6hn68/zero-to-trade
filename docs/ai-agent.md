# AI Agent (`scripts/ai_agent.py`)

A thin AI layer over the 15 original business scripts. The model plans, the
scripts do the work, you stay in charge.
给原有 15 个业务脚本加一层薄薄的 AI：模型出计划，脚本干活，你说了算。

> Status / 状态：off by default. Nothing goes online until you add
> `--ai` and set a key. 默认关闭。不加 `--ai`、不设密钥，什么都不会联网。

## What it does / 它是干什么的

1. **Planning / 出计划**：you give one goal in `--goal`; the model
   replies with a short JSON step plan, and the plan is printed before
   anything runs. 你用 `--goal` 一句话说目标，模型回一个简短 JSON
   步骤计划，执行前先把计划打印出来给你看。
2. **Tool use / 调工具**：each step runs an existing script as a
   tool (`python3 scripts/<tool>.py <args>`, via subprocess). The
   tool's stdout is printed; if a tool fails, its stderr comes back
   verbatim — never swallowed. 每步把一个现有脚本当工具跑，输出照常打印；
   工具失败时它的报错原样带回，绝不静默吞掉。
3. **Memory / 记进度**：progress per client is kept in a local JSON
   file (see below). 按客户把进展记在本地 JSON 文件里（见下）。

## How to enable / 怎么开

The AI layer needs two things, both explicit:
开启 AI 层要两样东西，都是显式给的：

```bash
# 1. Your own DeepSeek key, as an environment variable (never in a file).
# 1. 你自己的 DeepSeek 密钥，走环境变量（别写进文件）。
export ZERO_TO_TRADE_DEEPSEEK_API_KEY="your-key-here"

# 2. The --ai flag on every run.
# 2. 每次运行时都加 --ai 标志。
python3 scripts/ai_agent.py --goal "Score today's leads" --ai
```

Without `--ai`, the script prints one short note and exits 0 — offline,
no key needed, nothing changes. Without the key, `--ai` exits 2 and
tells you exactly where to set it.
不加 `--ai` 时只打印一句简短说明就正常退出（exit 0），不联网、不要密钥、
什么也不改。加了 `--ai` 但没设密钥时退出码 2，并告诉你去哪设。

Model: `deepseek-flash`, called with stdlib `urllib` only (zero
dependencies). Request timeout: 120 seconds (change with `--timeout`); max_tokens 8000, because deepseek-flash spends tokens thinking before it replies.
模型：`deepseek-flash`，只用标准库 `urllib` 直连（零依赖）。
请求超时 120 秒（用 `--timeout` 改）；max_tokens 给 8000，因为 deepseek-flash 先花 token 思考再作答，给少了会空回复。

## Examples / 例子

```bash
# Score the example leads, then check the market rule (fake data).
# 给示例线索打分，再查一条市场规则（示例数据）。
python3 scripts/ai_agent.py --goal "Score today's leads and check the rule for Nigeria" --ai

# Same run, recorded in memory under this client.
# 同一次运行，记进这个客户的记忆里。
python3 scripts/ai_agent.py --goal "Score today's leads" --ai --client "Sample Trading Co"

# Memory is offline: no --ai, no key, no network.
# 记忆是离线的：不用 --ai、不用密钥、不联网。
python3 scripts/ai_agent.py --memory-list
python3 scripts/ai_agent.py --memory-list --client "Sample Trading Co"
python3 scripts/ai_agent.py --memory-add "Sent first email" --client "Sample Trading Co"
```

## Tools the model can use / 模型能用的工具

The 15 original business scripts in `scripts/` (the model may only pick from this list;
an unknown tool name is skipped with a warning). 原有 15 个业务脚本
（模型只能从这张表里选；点了不存在的工具名会跳过并警告一句）：

| Tool / 工具 | What it does / 干什么 |
|---|---|
| `lead_score` | Score leads from a CSV into T0–T3. / 线索 CSV 分级 T0–T3。 |
| `market_rules` | Look up the market rule for one country. / 查一个国家的市场规则。 |
| `outreach_gen` | Draft outreach messages (EN+ZH). / 写建联文案（中英对照）。 |
| `followup_plan` | Build a dated follow-up schedule for one tier. / 给某一级排带日期的跟进表。 |
| `quote_engine` | FOB/CIF quote ranges and concession steps. / FOB/CIF 报价区间与让步阶梯。 |
| `due_diligence` | L1/L2/L3 background check on one company. / 给一家公司做 L1/L2/L3 背调。 |
| `tire_pack` | Tyre specs + market → GCC points and customs docs. / 轮胎规格+市场出 GCC 要点与清关单证。 |
| `landed_cost` | FOB + freight + insurance → CIF, then + duty → DDP. / 到岸成本。 |
| `trade_show` | Trade-show cards → 24h follow-up plan. / 展会名片转 24 小时跟进计划。 |
| `nudge` | Nudge scripts (D3/D7/D14/D30 × 3 scenarios). / 催单话术。 |
| `anchor_price` | Competitor anchors + own cost → three CIF anchors. / 三档 CIF 锚价。 |
| `fast_path` | Seven-day fast path: today's task / tick one off. / 七天快路径。 |
| `daily_video_list` | Today's 5-video shooting list. / 今日 5 条视频拍摄清单。 |
| `fulfillment_checklist` | Order-fulfilment checklist, ten steps. / 订单交付核对清单。 |
| `check_private_data` | Pre-submit self-check for real customer data. / 提交前自查真实客户数据。 |

## Memory file / 记忆文件在哪

Default: `private/ai_memory.json` under the repo root. That path is
covered by the `private/` rule in `.gitignore`, so it never shows up
in `git status` and never enters the repo. Override with
`--memory-path <path>`.
默认：仓库根目录下的 `private/ai_memory.json`。这条路径被 `.gitignore`
里的 `private/` 规则挡住了，永远不会出现在 `git status` 里，也绝不进仓库。
用 `--memory-path <路径>` 可以改。

File shape / 文件结构：

```json
{"version": 1, "clients": {"Sample Trading Co": [
  {"ts": "2026-12-01T02:15:50Z", "text": "Sent first email"}
]}}
```

Notes: one entry per line of progress, oldest first; a corrupt memory
file fails loudly instead of silently dropping notes (fix it or move it
aside — the script will not overwrite it).
说明：一条进展一行，最早的在前；记忆文件坏了会大声报错，不静默丢记录
（修好它或移走——脚本不会替你覆盖它）。

## Exit codes / 退出码

| Code / 码 | Meaning / 含义 |
|---|---|
| 0 | OK — or AI off (note printed, nothing ran). / 正常——或 AI 未开（只打印说明，什么都没跑）。 |
| 1 | Plan was not usable JSON, a model request failed/timed out, or at least one tool step failed. / 计划不是可用 JSON、模型请求失败/超时、或至少一步工具失败。 |
| 2 | Usage error: `--goal` missing, or `--ai` without an API key, or `--memory-add` without `--client`. / 用法错：缺 `--goal`、有 `--ai` 没密钥、`--memory-add` 没给 `--client`。 |

## Limits — what this does NOT do / 限制——没做的事

- **Drafts only, never sends.** The agent only runs local tools and
  prints drafts. It never sends an email, message, or form by itself —
  every draft still needs a human to approve before it goes out.
  **只起草、不发送。** 只跑本地工具、打印草稿，绝不自己发邮件、
  消息或表单——草稿发出前仍需人工逐条批准。
- **One plan, one pass.** The model plans once up front; a failed
  step is reported verbatim and the run continues with the next step.
  It does not re-plan mid-run. **一次计划、跑一遍。** 模型只在开头出一次
  计划；某步失败就原样报错、继续下一步，中间不重新计划。
- **No live lookups.** The tools only work with facts you pass in on
  the command line (e.g. `--company`, `--country`); the agent does not
  browse the web or fetch company data for you.
  **不联网查资料。** 工具只用你在命令行给的事实（比如 `--company`、
  `--country`），不替你上网查公司资料。
- **Memory is local and flat.** One JSON file, per-client notes only.
  No search across clients, no summaries of old notes.
  **记忆是本地扁平文件。** 一个 JSON，按客户记几行字；不跨客户搜索，
  不给旧记录做摘要。
- **The key stays yours.** It is read from the environment only, and
  is never written to a file, a log, or the repo.
  **密钥只在你手里。** 只从环境变量读，绝不写进文件、日志或仓库。
