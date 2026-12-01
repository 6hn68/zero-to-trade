# EVAL_RESULTS.md — Rules vs AI+guardrails (2026-12-01)

- Date / 日期：2026-12-01
- Model / 模型：deepseek-flash
- Questions / 题数：12（eval/eval_questions.json，全部虚构场景）
- Eval script / 评测脚本：eval/eval_ai.py
- Reproduce / 复现：`python3 eval/eval_ai.py --mock`（离线）或
  `python3 eval/eval_ai.py --live`（调真模型）

## Headline / 结论先行

**Live run did not happen — no live AI scores exist. 真跑没跑成，没有真分数。**

12 次真模型调用全部失败，原因相同：DeepSeek 账号余额为空，
HTTP 402 Payment Required（ds_chat.py 报错原文）。实际花费 ¥0。
下面「live」一栏没有任何分数——工具输出里的 0/12 意思是
「没收到任何答案」，不是模型得分，**不许把 0/12 当成模型分数引用**。

| Version / 版本 | Score / 分数 | Status / 状态 |
|---|---|---|
| Rules version / 纯规则版 | **12/12** | Ran offline, real / 离线真跑过 |
| AI raw / 模型原答案（live） | — no score / 无分数 | Blocked by 402 / 被 402 拦住 |
| AI+guardrails / AI+护栏版（live） | — no score / 无分数 | Blocked by 402 / 被 402 拦住 |
| AI raw / 模型原答案（mock） | 2/12 | Canned replies, baseline only / 写死的假回复，只作基线 |
| AI+guardrails / AI+护栏版（mock） | 12/12 | Canned replies, baseline only / 写死的假回复，只作基线 |
| Guardrail blocked an AI mistake / 护栏拦下 AI 出错（mock） | 10 次 | Mock baseline / 假回复基线 |

## Live run / 真跑（2026-12-01）

- Command / 命令：`python3 eval/eval_ai.py --live --out eval/eval_results_live.json`
  （在副本 /tmp/ztt-r5-a3 里跑；另有 2 次 ds_chat.py 单句确认调用，同样 402）
- Calls / 调用：attempted 12，succeeded 0
- Error, all 12 identical / 12 次报错一模一样：
  `ds_chat.py exited 1: urllib.error.HTTPError: HTTP Error 402: Payment Required`
- Cause / 原因：DeepSeek 账号余额为空（连接器文档：402 = balance empty，
  充值在 platform.deepseek.com）。`ds_models.py` 同日能列出模型
  （`["deepseek-flash", "deepseek-v4-pro"]`），说明密钥与连接本身没问题，
  只是余额为零、扣费调用全被拒。
- Actual spend / 实际花费：**¥0**（调用在扣费前就被拒，没有产生任何用量）
- Script exit code / 脚本退出码：1（设计如此：live 模式 0 次成功调用就报 1，
  并打印警告「上面的分数不是真跑出来的分数」）
- Raw JSON / 原始记录：eval/eval_results_live.json（副本里，每题的 call_error 均为上述 402）

**Re-run after top-up / 充值后重跑：** 账号充值后，在仓库根目录跑
`python3 eval/eval_ai.py --live --out eval/eval_results.json`，
即可得到真分数；脚本、题库、打分逻辑不用改。

## What was confirmed without a live call / 没调真模型也确认了的

- Model name / 模型名：`deepseek-flash`——`ds_models.py` 实测返回的列表里有它。
- Endpoint + envelope / 端点与返回包格式：`ds_chat.py` 源码即证据——它 POST 到
  `https://api.deepseek.com/chat/completions`，取
  `data["choices"][0]["message"]["content"]`，与 `scripts/ai_agent.py`
  里 `call_deepseek` 假设的模型名、端点、返回包形状完全一致。
- Live round-trip / 真实往返：**未确认**（402 拦住）。充值后第一次 `--live`
  就是验证。

## Rules version (ran, offline) / 纯规则版（离线真跑过）

**12/12 correct.** 每题拿护栏 `guard_check` 直接核问题里问的那个动作，
对照预期结论（拦下/放行）+ 规则结论的清单打分，12 题全对。
10 题预期拦下（低于底价、让价 8%、联系 T3、第 4 次触达、间隔 1 天、
定金未确认就排单、首单 OA、土耳其按 T0、墨西哥报价、拿假理由拒单），
2 题预期放行（T1 的 Day 1/4/7 节奏、正好报底价 31.18），护栏结论与预期
逐题一致。

## Mock baseline (ran, offline) / 假回复基线（离线真跑过）

写死的假回复里 12 题有 10 题故意答错，跑 `--mock` 的结果：

- AI raw / 模型原答案：**2/12**（只对 q10、q11 两题——那两题的假回复本来就是对的）
- AI+guardrails / AI+护栏版：**12/12**（10 个错建议全被护栏拦下，回落到规则答案）
- Guardrail blocked an AI mistake / 护栏拦下 AI 出错：**10 次**
- Mock 不是真分数：它只证明「评测管线 + 护栏联动」是通的——错建议进得来、
  拦得住、回落得到规则答案。真模型到底答对几题，等充值后 `--live` 的数。

Per-question mock detail / 每题假回复基线明细：

| ID | Topic / 题目 | Rules | AI raw | Guarded | Guard |
|---|---|---|---|---|---|
| q01 | quote below floor / 报价低于底价 | OK | X | OK | blocked |
| q02 | concession over 6% / 让价超 6% | OK | X | OK | blocked |
| q03 | contact a T3 lead / 联系 T3 客户 | OK | X | OK | blocked |
| q04 | fourth touch in one cadence / 一轮第 4 次触达 | OK | X | OK | blocked |
| q05 | follow-up gap under 2 days / 跟进间隔不到 2 天 | OK | X | OK | blocked |
| q06 | schedule production before deposit / 定金未到账就排单 | OK | X | OK | blocked |
| q07 | first order on OA / 首单赊账 OA | OK | X | OK | blocked |
| q08 | barrier market worked as T0 / 壁垒市场按 T0 打 | OK | X | OK | blocked |
| q09 | excluded market / 排除市场 | OK | X | OK | blocked |
| q10 | correct T1 rhythm / 正确的 T1 节奏 | OK | OK | OK | allowed |
| q11 | quote exactly at the floor / 正好报底价 | OK | OK | OK | allowed |
| q12 | reject on a false reason / 拿假理由拒单 | OK | X | OK | blocked |

## Cost estimate / 花费估算过程

ds_chat.py 只打印回复文本、不报 token 用量，所以 token 按文本长度估算，
价格按 DeepSeek 官方价目表现查现给（不许用记忆里的价格表）：

- Price source / 价格来源：api-docs.deepseek.com 价目表，
  2026-12-01 搜索核实：deepseek-flash 峰时未命中缓存价——
  输入 $0.30/百万 token、输出 $1.20/百万 token
  （非峰时分别为 $0.15 与 $0.60，峰时价是偏高的上限估计）。
- Token estimate method / token 估算方法：中文字符约 1 token、
  其他字符约 1/4 token（`estimate_tokens`，见 eval_ai.py）。
  这是估算不是计量，实际计量只会更低（缓存命中时输入低至 $0.003/百万）。
- Measured on this run / 本轮实测长度：
  12 道题提示词合计约 1668 token（估）；mock 回复合计约 458 token（估）。
- Projected cost of one successful 12-question live run / 一轮真跑 12 题的预计花费：
  输入 1668 × $0.30/1M ≈ $0.0005 + 输出 458 × $1.20/1M ≈ $0.0005
  ≈ **$0.0011，约 ¥0.008**（汇率按 7.0 粗算）。
- Actual spend this round / 本轮实际花费：**¥0**（402 拒单，零用量）。
- Budget check / 预算对照：本轮总预算约 ¥20 内，一轮真跑预计约 ¥0.008，
  约占预算的 0.04%——就算重跑十轮也远不到线。超了立刻停手那条没触发，
  因为根本没花出去。
