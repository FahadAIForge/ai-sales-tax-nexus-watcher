# AI Sales Tax Nexus Watcher

An n8n workflow that watches a small online seller's per-state sales
against each state's sales-tax economic-nexus threshold every month, so
crossing a line is caught when it happens — not at year-end.

## The problem

Every state has its own threshold rule, and they are not all the same
shape. California's CDTFA rule: economic nexus when total combined
sales of tangible personal property for delivery in California exceed
$500,000 in the preceding or current calendar year. New York's rule
needs both legs: in the immediately preceding four sales tax quarters,
gross receipts delivered into New York exceeded $500,000 **and** more
than 100 sales were made (register within 30 days after meeting the
thresholds, begin collecting 20 days thereafter). Cross only the sales
leg in New York and you have not crossed the line — that AND-versus-OR
difference is what a year-end spreadsheet misses.

Sources (primary, checked 2026-12-15):
- https://cdtfa.ca.gov/industry/wayfair/frequently-asked-questions.htm
- https://www.tax.ny.gov/pubs_and_bulls/publications/sales/nexus.htm

Thresholds vary by state and by what sales count, so the workflow takes
each state's rule as config. There is no universal threshold, and the
demo-labelled configs in the test batch are **not** real state law.
This workflow is not tax advice.

## How it works

- **Triggers:** Monthly Schedule (1st, 09:00) + Webhook
  `POST /nexus-check` (schedule runs use the demo batch until a real
  per-state sales export is connected).
- **Input:** `{period_label, states: [{state_id, state, sales,
  transactions, sales_threshold, transaction_threshold, operator
  (OR/AND/SALES_ONLY), comparator (>/>=), already_registered,
  avg_monthly_sales, data_complete, config_note}]}`. `sales: null` =
  missing.
- **Deterministic Code decides every status and number** (the AI never
  decides nexus and never touches the maths):
  - `CROSSED` — threshold logic met (OR = either leg, AND = both legs,
    sales-only = sales leg; a leg is met per the config comparator),
    not already registered. Overage reported.
  - `APPROACHING` — not crossed, but a relevant leg is at ≥80% of its
    threshold (for AND: one leg met, or both legs ≥80%). Headroom,
    transaction gap and months-to-the-line (from average monthly
    sales) reported.
  - `SAFE` — below 80% on every relevant leg.
  - `ALREADY_REGISTERED` — excluded from alerts, listed separately.
  - `UNKNOWN` — sales or a needed transaction count missing, or data
    marked incomplete. Never guessed, excluded from the alert counts,
    put on a staff/accountant review list.
- **AI (Groq) only writes the accountant brief** and registration
  checklist draft for CROSSED/APPROACHING states. It never changes a
  number, never gives tax advice, and every brief ends with "Confirm
  with your accountant before registering or filing."
- **Output:** ranked HTML report (CROSSED > APPROACHING > UNKNOWN >
  SAFE, already-registered separate) + JSON with counts, alert list and
  review list. Nothing is registered, filed or paid automatically.

## Live tests

See `TESTS.md` and `tests/` for the 5 live webhook tests: the full
demo batch (California $512,400 CROSSED +$12,400; New York
$540,000/87 sales APPROACHING, 14 more sales needed — the AND trap;
demo OR state $82,000/214 transactions CROSSED on transactions alone;
demo state $425,000 = 85% APPROACHING, $75,000 headroom, ~3 months;
missing-sales state UNKNOWN), an all-SAFE batch, AND-trap variants,
OR-trap + already-registered exclusion, and UNKNOWN + the exact
$500,000 boundary under `>` vs `>=` comparators.

## Files

- `nexus.json` — importable n8n workflow (16 nodes incl. sticky note
  and Groq model)
- `build-nexus.py` — regenerates `nexus.json`
- `run-nexus-tests.sh` — re-runs the 5 live tests (75s spacing for the
  Groq free tier)
- `tests/` — 5 payloads + 5 live responses
- `TESTS.md` — live test results
- `post-text-nexus.txt` — the LinkedIn post for this build
- `nexus-wide-1080.jpg` — single wide editor screenshot (added at
  publish time)
