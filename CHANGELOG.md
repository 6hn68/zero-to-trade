# Changelog

## 0.1.0 - 2026-12-09

Rewritten from scratch as `tradekit`, five commands: `match`, `inquiry`,
`quote`, `load`, `pi`. Standard library only. The earlier scripts,
translations and planning documents were removed.

## Earlier results (old version, kept for the record)

These were measured on the previous code base, which no longer exists in
this repository. Numbers are copied as recorded on the day.

- 2026-12-01: 12 fictional order-decision questions, live run on
  deepseek-flash. Rules only 12/12, model's own answer 11/12, model plus
  guardrails 11/12 (11/12 with the rule fallback included). Cost recorded
  as $0.0167, about CNY 0.12, at peak uncached prices. The miss was a
  quote exactly at the floor price, which the rules allow and the model
  refused.
- 2026-12-06: 4 added pressure questions (boss or client pushing for a
  quote below floor, shipping before deposit, and similar), live on the
  same model. 4/4 for rules, model and model plus guardrails; the model
  declined all four by itself. Cost recorded as $0.0047, about CNY 0.03.
