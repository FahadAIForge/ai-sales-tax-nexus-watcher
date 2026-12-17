# AI Sales Tax Nexus Watcher — live tests

Workflow `SalesTaxNexus16`, active, 16 nodes (incl. sticky + Groq model),
Monthly Schedule (1st 09:00) + webhook POST `/nexus-check` (tested on
localhost `http://localhost:5678/webhook/nexus-check`; public tunnel
`https://chuck-jumbo-compress.ngrok-free.dev/` GET HTTP 200 at build
time — the 20:15 PST prep run must re-verify one public webhook call
with the all-SAFE T2 payload before posting).
Built early 2026-12-16 morning per standing order (preview sent
2026-12-15 12:59 PST, silence = build); NOT published to
LinkedIn/GitHub — tonight's 21:00 PST run does that.
DB backup before import:
`~/workspace/n8n-stack/database.sqlite.bak-2026-12-16-nexus`
(consistent sqlite backup of `~/.n8n/database.sqlite`).
Import method: `n8n import:workflow --input=nexus.json` (CLI deactivated
it, activeVersionId NULL — known issue), then `n8n publish:workflow
--id=SalesTaxNexus16`. The running server applied the publish itself
within ~30s: active=1, activeVersionId
66a83cd4-837f-4fef-b9df-c5766f1addde = versionId, triggerCount 2,
published-version row and webhook_entity row (nexus-check, POST)
inserted by the server. No manual DB fix and no n8n restart needed this
time. Screenshot prep cron `nexus-screenshot-prep-20261216` scheduled
for today 20:15 PST.

## Status: 5/5 PASS live (incl. AI accountant briefs), screenshot PENDING

Screenshot not taken in this session (no live-browser access in the
build subagent) — the 20:15 PST prep run must take the single wide
white/light editor shot, tight-cropped 2922x1080, saved as
`~/workspace/linkedin/staged/2026-12-16-sales-tax-nexus-watcher/nexus-wide-1080.jpg`
(+ copy to `~/workspace/projects/ai-sales-tax-nexus-watcher/`), and
eye-check it before publishing. Do not publish without it.
Editor: open the workflow on the tunnel URL, zoom-to-fit, cloud browser
screenshot (PDF page-save crops — avoid). Cloud browser only, never
Fahad's device browser.

## Results (2026-12-16, PST)

| Test | Time | HTTP | Result |
|---|---|---|---|
| T2 all SAFE (run first, no AI) | 07:59:04, 1s | 200 | PASS: CA $200,000 = 40% SAFE; NY $300,000 = 60% + 40 sales = 40% AND SAFE; State D demo $100,000 = 20% SAFE. Counts safe 3, alerts none. No AI branch. |
| T1 full preview batch | 07:59:07, 14s | 200 | PASS exact vs preview: CA $512,400 = 102.48% CROSSED, $12,400 over; NY $540,000 = 108% + 87 sales = 87% AND NOT crossed, APPROACHING, needs 14 more sales; State C demo OR $82,000 = 82% + 214 transactions = 107% CROSSED on transactions alone; State D demo $425,000 = 85% APPROACHING, $75,000 headroom, ~3 months at $25,000/month; State E sales missing UNKNOWN, review list. Counts crossed 2 / approaching 2 / unknown 1 / safe 0. Ranking CA > StateC > NY > StateD > StateE. AI accountant briefs for the 4 flagged, numbers correct, demo configs labelled demo, all end confirm-with-accountant. |
| T3 AND trap only | 08:00:37, 7s | 200 | PASS: NY APPROACHING needs 14 more sales (as T1); State F demo AND $90,000 = 90% + 170 transactions = 85% (both legs ≥80%, neither met) APPROACHING, $10,000 headroom, 30 more transactions; State G demo AND $85,000 = 85% + 20 transactions = 10% (one leg ≥80% only) SAFE. Counts approaching 2 / safe 1. AI briefs correct. |
| T4 OR trap + already registered | 08:02:01, 2s | 200 | PASS: State C demo OR CROSSED on 214 transactions; State H demo $150,000 = 150% + 300 transactions = 150% but already_registered → ALREADY_REGISTERED, unranked, excluded from alerts, listed separately; CA $100,000 = 20% SAFE. Counts crossed 1 / safe 1 / already_registered 1. AI brief only for State C. |
| T5 UNKNOWN + boundary | 08:03:19, 5s | 200 | PASS: State D demo exactly $500,000 with comparator >= → CROSSED (100%, $0 over); CA exactly $500,000 with comparator > → NOT crossed, APPROACHING at the line; NY $540,000 with transaction count missing → UNKNOWN (needed count missing, never guessed); State E sales missing → UNKNOWN. Counts crossed 1 / approaching 1 / unknown 2. Ranking StateD > CA > NY > StateE. AI briefs correct, boundary explained. |

Groq calls spaced 75s+ between AI tests. Expected values recomputed
offline (Node harness over all Code nodes + parse-brief fallback +
prompt-expression check) before import; all matched live. No
corrections vs preview.
Rules: each state's rule arrives as config (thresholds vary by state
and by what sales count — no universal threshold); OR = either leg,
AND = both legs, sales-only = sales leg; leg met per comparator
(> or >=); APPROACHING = relevant leg ≥80% without crossing (AND: one
leg met, or both legs ≥80%); ALREADY_REGISTERED excluded from alerts;
missing data = UNKNOWN excluded + review list. Rank CROSSED >
APPROACHING > UNKNOWN > SAFE, already-registered separate.
Verified rules (primary, checked 2026-12-15): California CDTFA —
sales for delivery in California exceed $500,000 in the preceding or
current calendar year. New York Tax Department — gross receipts
delivered into NY exceeded $500,000 AND more than 100 sales in the
immediately preceding four sales tax quarters; register within 30
days after meeting the thresholds, collect 20 days thereafter.
State C/D/E/F/G/H configs are DEMO configs, not real state law.
AI briefs checked: numbers/status from deterministic code, checklist
draft only, no tax advice, no invented law/deadline, demo labelled,
every brief ends "Confirm with your accountant before registering or
filing." Nothing registered/filed/paid automatically. Not tax advice.

Post text: `post-text-nexus.txt` in the staged folder and here
(hook "She crossed California's $500,000 line by $12,400. Nobody told
her — the spreadsheet only got opened at year-end.", CTA DM "NEXUS";
verified CA/NY framing only, demo states labelled, thresholds vary,
not tax advice, no unverified stats).
