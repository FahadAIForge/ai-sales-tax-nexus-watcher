#!/usr/bin/env python3
"""Build the AI Sales Tax Nexus Watcher n8n workflow JSON.

A small online seller ships into many states and nobody watches the
per-state sales-tax economic-nexus thresholds until year-end. Schedule
Trigger (monthly, 1st 09:00) + Webhook POST /nexus-check. Input: per-state
sales for the measurement period, transaction count, that state's
threshold config (sales threshold, transaction threshold, operator
OR / AND / SALES_ONLY, comparator > or >=), already-registered flag,
average monthly sales, data-complete flag. Deterministic Code decides
every status and number (AI never decides nexus, never changes a number):
CROSSED (threshold logic met: OR = either leg, AND = both legs,
sales-only = sales leg; not already registered), APPROACHING (not crossed
but a relevant leg >=80% of its threshold; for AND: one leg met, or both
legs >=80%), SAFE (below 80% on every relevant leg), ALREADY_REGISTERED
(excluded from alerts, listed separately), UNKNOWN (sales or a needed
transaction count missing / data incomplete - excluded, review list,
never guessed). Headroom/overage in $ and %, transaction gap, and
months-to-threshold projection from average monthly sales where supplied.
AI Agent + Groq writes the accountant brief + registration checklist draft
ONLY for CROSSED/APPROACHING states, never gives tax advice, and every
brief ends with a confirm-with-your-accountant line. Nothing is
registered, filed or paid automatically. No Gmail/Sheets nodes.

Verified rules in the demo batch (primary sources checked 2026-12-15):
California CDTFA - economic nexus when total combined sales of tangible
personal property for delivery in California exceed $500,000 in the
preceding or current calendar year. New York Tax Department - register
when, in the immediately preceding four sales tax quarters, gross
receipts delivered into NY exceeded $500,000 AND more than 100 sales
were made. Thresholds vary by state and by what sales count; each
state's rule arrives as config. The State C/D/E configs in the demo
batch are DEMO configs, not real state law. Not tax advice.
Demo fixtures verified 2026-12-15: CA $512,400 CROSSED +$12,400;
NY $540,000/87 sales APPROACHING, needs 14 more sales (AND trap);
State C demo OR $82,000/214 transactions CROSSED on transactions alone
(OR trap); State D demo $425,000 = 85% APPROACHING, $75,000 headroom,
~3 months at $25,000/month; State E sales missing UNKNOWN.
Counts CROSSED 2, APPROACHING 2, UNKNOWN 1.
"""
import json
import uuid

WORKFLOW_ID = "SalesTaxNexus16"
WORKFLOW_NAME = "AI Sales Tax Nexus Watcher"
WEBHOOK_PATH = "nexus-check"
GROQ_CREDENTIAL_ID = "7JX1ltl0qs1xrSEY"
WEBHOOK_ID = "d4b2e8f1-6c3a-4f9d-9a2b-7e5c1d0f8a64"


def nid():
    return str(uuid.uuid4())


VALIDATE_JS = """const body = $json.body || $json;
// Schedule Trigger runs carry no batch: fall back to the demo batch so the
// monthly run is runnable as-is. In live use this is where the real
// per-state sales export would be loaded instead. California and New York
// configs below are the verified rules (primary sources checked
// 2026-12-15); State C/D/E are DEMO configs, not real state law.
const DEMO_STATES = [
  {state_id: 'CA', state: 'California', sales: 512400, transactions: null, sales_threshold: 500000, transaction_threshold: null, operator: 'SALES_ONLY', comparator: '>', already_registered: false, avg_monthly_sales: null, data_complete: true, config_note: 'California CDTFA rule verified 2026-12-15: sales for delivery in California exceed $500,000 in the preceding or current calendar year.'},
  {state_id: 'NY', state: 'New York', sales: 540000, transactions: 87, sales_threshold: 500000, transaction_threshold: 100, operator: 'AND', comparator: '>', already_registered: false, avg_monthly_sales: null, data_complete: true, config_note: 'New York Tax Department rule verified 2026-12-15: gross receipts delivered into NY exceeded $500,000 AND more than 100 sales in the immediately preceding four sales tax quarters.'},
  {state_id: 'StateC', state: 'State C (demo)', sales: 82000, transactions: 214, sales_threshold: 100000, transaction_threshold: 200, operator: 'OR', comparator: '>=', already_registered: false, avg_monthly_sales: null, data_complete: true, config_note: 'DEMO config - not real state law.'},
  {state_id: 'StateD', state: 'State D (demo)', sales: 425000, transactions: null, sales_threshold: 500000, transaction_threshold: null, operator: 'SALES_ONLY', comparator: '>=', already_registered: false, avg_monthly_sales: 25000, data_complete: true, config_note: 'DEMO config - not real state law.'},
  {state_id: 'StateE', state: 'State E (demo)', sales: null, transactions: null, sales_threshold: 100000, transaction_threshold: 200, operator: 'OR', comparator: '>=', already_registered: false, avg_monthly_sales: null, data_complete: false, config_note: 'DEMO config - not real state law.'}
];
const period_label = (body.period_label || 'Demo measurement period').toString().trim();
const source = Array.isArray(body.states) ? 'webhook' : 'schedule-demo';
const states = Array.isArray(body.states) ? body.states : DEMO_STATES;
if (!states.length) throw new Error('Invalid batch: states must be a non-empty array');
states.forEach(function(s, i) {
  if (!s || !s.state) throw new Error('Invalid batch: state #' + (i + 1) + ' needs a state name');
});
return [{json: {period_label, source, states}}];
"""

NORMALISE_JS = """const d = $json;
function num(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }
const states = d.states.map(function(s, i) {
  let operator = s.operator ? s.operator.toString().trim().toUpperCase() : 'SALES_ONLY';
  if (['OR', 'AND', 'SALES_ONLY'].indexOf(operator) === -1) operator = 'SALES_ONLY';
  return {
    state_id: s.state_id ? s.state_id.toString().trim() : 'S' + (i + 1),
    state: s.state.toString().trim(),
    sales: num(s.sales),
    transactions: num(s.transactions),
    sales_threshold: num(s.sales_threshold),
    transaction_threshold: num(s.transaction_threshold),
    operator: operator,
    comparator: s.comparator === '>=' ? '>=' : '>',
    already_registered: s.already_registered === true,
    avg_monthly_sales: num(s.avg_monthly_sales),
    data_complete: s.data_complete !== false,
    config_note: s.config_note ? s.config_note.toString().trim() : null
  };
});
return [{json: Object.assign({}, d, {states})}];
"""

CHECK_JS = """const d = $json;
function r2(n) { return Math.round(n * 100) / 100; }
function r1(n) { return Math.round(n * 10) / 10; }
function money(v) { return '$' + v.toLocaleString('en-US'); }
// Deterministic nexus checks - AI never touches these numbers and never
// decides nexus. Each state's rule arrives as config (thresholds vary by
// state and by what sales count). Precedence: ALREADY_REGISTERED
// (excluded from alerts, listed separately) > UNKNOWN (sales or a needed
// transaction count missing, or data incomplete - refused to judge,
// excluded, staff/accountant review list, never guessed) > CROSSED
// (OR = either leg met, AND = both legs met, SALES_ONLY = sales leg met;
// a leg is met when value > threshold, or >= threshold, per the config
// comparator) > APPROACHING (not crossed, but a relevant leg is at >=80%
// of its threshold; for AND: one leg met, or both legs >=80%) > SAFE.
// One item per state.
return d.states.map(function(s) {
  const relevantTxn = (s.operator === 'OR' || s.operator === 'AND') && s.transaction_threshold !== null;
  const salesPct = (s.sales !== null && s.sales_threshold) ? r2(s.sales / s.sales_threshold * 100) : null;
  const txnPct = (s.transactions !== null && s.transaction_threshold) ? r2(s.transactions / s.transaction_threshold * 100) : null;
  function legMet(v, t) { return s.comparator === '>' ? v > t : v >= t; }
  const salesMet = (s.sales !== null && s.sales_threshold !== null) ? legMet(s.sales, s.sales_threshold) : null;
  const txnMet = (relevantTxn && s.transactions !== null) ? legMet(s.transactions, s.transaction_threshold) : null;
  const headroom = (s.sales !== null && s.sales_threshold !== null) ? r2(Math.max(s.sales_threshold - s.sales, 0)) : null;
  const overage = (s.sales !== null && s.sales_threshold !== null) ? r2(Math.max(s.sales - s.sales_threshold, 0)) : null;
  const txnNeeded = !relevantTxn ? null
    : (s.transactions === null ? null
    : (txnMet ? 0 : (s.comparator === '>' ? s.transaction_threshold - s.transactions + 1 : s.transaction_threshold - s.transactions)));
  const months = (s.avg_monthly_sales && s.avg_monthly_sales > 0 && headroom !== null && headroom > 0 && salesMet === false)
    ? r1(headroom / s.avg_monthly_sales) : null;
  const base = Object.assign({}, s, {
    sales_pct: salesPct, transactions_pct: txnPct,
    sales_leg_met: salesMet, transaction_leg_met: txnMet,
    headroom_to_sales_threshold: headroom,
    overage_over_sales_threshold: overage,
    transactions_needed: txnNeeded,
    months_to_sales_threshold: months,
    note: null, accountant_brief: null
  });
  if (s.already_registered) {
    return {json: Object.assign({}, base, {
      status: 'ALREADY_REGISTERED',
      note: 'Already registered in this state - excluded from alerts and listed separately. No action drafted.'
    })};
  }
  const missing = [];
  if (s.sales === null) missing.push('sales figure');
  if (s.sales_threshold === null) missing.push('sales threshold config');
  if ((s.operator === 'OR' || s.operator === 'AND') && s.transaction_threshold === null) missing.push('transaction threshold config');
  if (relevantTxn && s.transactions === null) missing.push('transaction count');
  if (!s.data_complete) missing.push('data marked incomplete');
  if (missing.length) {
    return {json: Object.assign({}, base, {
      status: 'UNKNOWN',
      note: 'Missing/unusable ' + missing.join(', ') + ' - refused to judge, excluded from the alert counts. Staff/accountant review the source data.'
    })};
  }
  const crossed = s.operator === 'AND' ? (salesMet && txnMet)
    : s.operator === 'OR' ? (salesMet || txnMet)
    : salesMet;
  const meetWord = s.comparator === '>' ? 'exceed' : 'meet or exceed';
  if (crossed) {
    let note;
    if (s.operator === 'OR' && txnMet && !salesMet) {
      note = s.transactions + ' transactions ' + meetWord + ' the ' + s.transaction_threshold + ' transaction threshold (' + txnPct + '%) while sales ' + money(s.sales) + ' are still under ' + money(s.sales_threshold) + ' (' + salesPct + '%) - crossed on the transaction leg alone (OR rule: either leg).';
    } else if (s.operator === 'AND') {
      note = 'Both legs met (AND rule): sales ' + money(s.sales) + ' vs ' + money(s.sales_threshold) + ' (' + salesPct + '%) and ' + s.transactions + ' transactions vs ' + s.transaction_threshold + ' (' + txnPct + ').';
    } else if (overage > 0) {
      note = 'Sales ' + money(s.sales) + ' are ' + money(overage) + ' over the ' + money(s.sales_threshold) + ' threshold (' + salesPct + '%, comparator ' + s.comparator + ').';
    } else {
      note = 'Sales ' + money(s.sales) + ' meet the >= ' + money(s.sales_threshold) + ' threshold exactly (' + salesPct + '%).';
    }
    return {json: Object.assign({}, base, {status: 'CROSSED', note: note})};
  }
  const approaching = s.operator === 'AND'
    ? ((salesMet || txnMet) || (salesPct >= 80 && txnPct >= 80))
    : (salesPct >= 80 || (relevantTxn && txnPct >= 80));
  if (approaching) {
    let note;
    if (s.operator === 'AND' && salesMet && !txnMet) {
      note = 'Sales leg met (' + money(s.sales) + ' vs ' + money(s.sales_threshold) + ', ' + salesPct + '%) but ' + s.transactions + ' transactions do not ' + meetWord + ' ' + s.transaction_threshold + ' (' + txnPct + '%) - AND rule, NOT crossed. Needs ' + txnNeeded + ' more transactions to cross on both legs.';
    } else if (s.operator === 'AND' && txnMet && !salesMet) {
      note = 'Transaction leg met (' + s.transactions + ' vs ' + s.transaction_threshold + ', ' + txnPct + '%) but sales ' + money(s.sales) + ' do not ' + meetWord + ' ' + money(s.sales_threshold) + ' (' + salesPct + '%) - AND rule, NOT crossed. ' + money(headroom) + ' of sales headroom to the line.';
    } else if (headroom === 0 && s.comparator === '>') {
      note = 'Sales exactly at ' + money(s.sales_threshold) + ' (' + salesPct + '%) - the comparator is >, so NOT crossed yet; any further sale into this state crosses the line.';
    } else {
      note = 'At ' + salesPct + '% of the ' + money(s.sales_threshold) + ' sales threshold with ' + money(headroom) + ' headroom'
        + (months !== null ? ' - about ' + months + ' months to the line at the ' + money(s.avg_monthly_sales) + '/month average.' : '.')
        + (relevantTxn && !txnMet ? ' Transactions at ' + txnPct + '% (' + s.transactions + ' of ' + s.transaction_threshold + '), ' + txnNeeded + ' more needed on that leg.' : '');
    }
    return {json: Object.assign({}, base, {status: 'APPROACHING', note: note})};
  }
  return {json: Object.assign({}, base, {
    status: 'SAFE',
    note: (s.operator === 'AND'
      ? 'AND rule: neither leg met and not both legs at 80% or more (sales ' + salesPct + '%, transactions ' + txnPct + '%) - no alert.'
      : 'Below 80% on every relevant leg (sales ' + salesPct + '%' + (relevantTxn ? ', transactions ' + txnPct + '%' : '') + ') - no alert.')
  })};
});
"""

PARSE_BRIEF_JS = """// AI Agent output {output: '<json>'} per flagged state - recover the
// accountant brief and re-attach it to the checked state (matched by
// state_id, falling back to the flagged-item order). Every number and the
// status always come from Check Nexus Thresholds, never the AI. Every
// brief ends with a confirm-with-your-accountant line, enforced here.
const checked = $('Check Nexus Thresholds').all().map(function(i) { return i.json; });
let flagged = [];
try { flagged = $('Flagged States').all().map(function(i) { return i.json; }); } catch (e) { flagged = []; }
function textOf(raw) {
  if (typeof raw === 'string') return raw.trim();
  if (raw && typeof raw === 'object') return (raw.output || raw.text || raw.message || '').toString().trim();
  return '';
}
let raw = textOf($json.output);
raw = raw.replace(/```json/gi, '').replace(/```/g, '').trim();
let parsed = null;
try { parsed = JSON.parse(raw); } catch (e) {
  const m = raw.match(/\\{[\\s\\S]*\\}/);
  if (m) { try { parsed = JSON.parse(m[0]); } catch (e2) { parsed = null; } }
}
const id = parsed && parsed.state_id ? parsed.state_id.toString().trim() : null;
let base = id ? checked.find(function(t) { return t.state_id === id; }) : null;
if (!base && typeof $itemIndex === 'number' && flagged[$itemIndex]) {
  const fid = flagged[$itemIndex].state_id;
  base = checked.find(function(t) { return t.state_id === fid; }) || flagged[$itemIndex];
}
if (!base) throw new Error('Accountant brief parse failed: AI output did not name a checked state: ' + raw.slice(0, 200));
let brief = parsed && parsed.accountant_brief ? parsed.accountant_brief.toString().trim() : '';
const fallback = base.state + ': ' + base.status + '. ' + (base.note || 'Flagged for accountant review.')
  + ' Checklist draft: gather the per-state sales records for the measurement period, confirm what sales count toward the threshold, and ask your accountant about registration timing.'
  + ' Confirm with your accountant before registering or filing.';
if (brief && !/confirm with your accountant/i.test(brief)) {
  brief = brief.replace(/\\.?\\s*$/, '.') + ' Confirm with your accountant before registering or filing.';
}
return {json: Object.assign({}, base, {accountant_brief: brief || fallback})};
"""

RANK_JS = """const meta = $('Validate Batch').first().json;
// Merge Results appends flagged (with AI accountant briefs), SAFE,
// UNKNOWN and ALREADY_REGISTERED branches. Dedupe by state_id, rank
// CROSSED > APPROACHING > UNKNOWN > SAFE (sales % descending inside a
// status), ALREADY_REGISTERED separate and unranked at the end.
const seen = {};
const states = [];
$input.all().forEach(function(i) {
  const t = i.json;
  if (t && t.state_id && !seen[t.state_id]) { seen[t.state_id] = true; states.push(t); }
});
if (!states.length) throw new Error('Rank failed: no states reached the report');
const order = {CROSSED: 0, APPROACHING: 1, UNKNOWN: 2, SAFE: 3, ALREADY_REGISTERED: 4};
states.sort(function(a, b) {
  const byStatus = order[a.status] - order[b.status];
  if (byStatus !== 0) return byStatus;
  const ap = a.sales_pct === null ? -1 : a.sales_pct;
  const bp = b.sales_pct === null ? -1 : b.sales_pct;
  if (bp !== ap) return bp - ap;
  return a.state_id.localeCompare(b.state_id);
});
let rank = 0;
states.forEach(function(t) { t.rank = t.status === 'ALREADY_REGISTERED' ? null : ++rank; });
function count(status) { return states.filter(function(t) { return t.status === status; }).length; }
return [{json: {
  period_label: meta.period_label,
  source: meta.source,
  states: states,
  ranking: states.map(function(t) { return t.state_id; }),
  counts: {
    crossed: count('CROSSED'),
    approaching: count('APPROACHING'),
    unknown: count('UNKNOWN'),
    safe: count('SAFE'),
    already_registered: count('ALREADY_REGISTERED')
  },
  alert_list: states.filter(function(t) { return t.status === 'CROSSED' || t.status === 'APPROACHING'; })
    .map(function(t) { return t.state_id + ' ' + t.state + ' (' + t.status + ')'; }),
  review_list: states.filter(function(t) { return t.status === 'UNKNOWN'; })
    .map(function(t) { return t.state_id + ' ' + t.state; }),
  already_registered_list: states.filter(function(t) { return t.status === 'ALREADY_REGISTERED'; })
    .map(function(t) { return t.state_id + ' ' + t.state; })
}}];
"""

BUILD_REPORT_JS = """const d = $json;
function esc(v) {
  return (v === null || v === undefined ? '-' : v.toString())
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function money(v) { return v === null || v === undefined ? '-' : '$' + v.toLocaleString('en-US'); }
const rows = d.states.map(function(t) {
  const brief = t.accountant_brief ? '<br><em>' + esc(t.accountant_brief) + '</em>' : (t.note ? '<br><em>' + esc(t.note) + '</em>' : '');
  const rule = t.operator + ' ' + t.comparator + ' ' + money(t.sales_threshold)
    + (t.transaction_threshold !== null ? ' / ' + t.transaction_threshold + ' transactions' : '');
  const gap = t.status === 'CROSSED' && t.overage_over_sales_threshold > 0
    ? money(t.overage_over_sales_threshold) + ' over'
    : (t.headroom_to_sales_threshold !== null ? money(t.headroom_to_sales_threshold) + ' headroom' : '-')
      + (t.transactions_needed ? ', ' + t.transactions_needed + ' more transactions' : '')
      + (t.months_to_sales_threshold !== null ? ', ~' + t.months_to_sales_threshold + ' months' : '');
  return '<tr><td>' + (t.rank === null ? '-' : t.rank) + '</td><td>' + esc(t.state) + '</td><td>' + money(t.sales) + '</td><td>' + (t.sales_pct === null ? '-' : t.sales_pct + '%') + '</td><td>' + (t.transactions === null ? '-' : t.transactions) + '</td><td>' + esc(rule) + '</td><td>' + t.status + '</td><td>' + gap + brief + (t.config_note ? '<br><small>' + esc(t.config_note) + '</small>' : '') + '</td></tr>';
}).join('');
const html = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Sales Tax Nexus Watch - ' + esc(d.period_label) + '</title></head><body>'
  + '<h1>Sales Tax Nexus Watch</h1>'
  + '<p>' + esc(d.period_label) + ' | CROSSED: ' + d.counts.crossed + ' | APPROACHING: ' + d.counts.approaching + ' | UNKNOWN: ' + d.counts.unknown + ' | SAFE: ' + d.counts.safe + ' | ALREADY_REGISTERED: ' + d.counts.already_registered + '</p>'
  + '<p><strong>Alerts for the accountant: ' + (d.alert_list.length ? esc(d.alert_list.join(', ')) : 'none') + '.</strong> UNKNOWN states are excluded from the alert counts and listed for review: ' + (d.review_list.length ? esc(d.review_list.join(', ')) : 'none') + '. Already registered (no alert): ' + (d.already_registered_list.length ? esc(d.already_registered_list.join(', ')) : 'none') + '.</p>'
  + '<table border="1" cellpadding="6"><tr><th>Rank</th><th>State</th><th>Sales</th><th>Sales %</th><th>Transactions</th><th>Rule (config)</th><th>Status</th><th>Headroom / overage / accountant brief</th></tr>' + rows + '</table>'
  + '<p><small>Deterministic code decides: each state rule arrives as config because thresholds vary by state and by what sales count - there is no universal threshold. OR = either leg met, AND = both legs met, sales-only = sales leg; a leg is met per the config comparator (&gt; or &gt;=). APPROACHING = a relevant leg at 80% or more without crossing (AND: one leg met, or both legs at 80% or more). Missing data = UNKNOWN, never guessed. Demo-labelled configs are not real state law. AI only writes the accountant brief for CROSSED/APPROACHING states; it never decides nexus, never changes a number and never gives tax advice. This report is not tax advice - confirm with your accountant before registering or filing. Nothing is registered, filed or paid automatically.</small></p>'
  + '</body></html>';
return [{json: Object.assign({}, d, {report_html: html})}];
"""

LOG_JS = """const d = $json;
return [{json: {
  logged: true,
  period_label: d.period_label,
  source: d.source,
  counts: d.counts,
  alert_list: d.alert_list,
  review_list: d.review_list,
  already_registered_list: d.already_registered_list,
  summary: 'Nexus watch ' + d.period_label + ': ' + d.counts.crossed + ' CROSSED, ' + d.counts.approaching + ' APPROACHING, ' + d.counts.unknown + ' UNKNOWN, ' + d.counts.safe + ' SAFE, ' + d.counts.already_registered + ' ALREADY_REGISTERED.'
}}];
"""

BRIEF_PROMPT = (
    "={{ '<context>You write a short accountant brief about one state flagged by a sales-tax nexus watcher. The status and every number were decided by deterministic code from that state rule config - you did NOT decide them, must never change or restate them differently, and must never give tax advice or say whether the business must register.</context>'"
    " + '<task>Return ONLY one JSON object, no markdown, no fences, no commentary, with flat keys: state_id, accountant_brief.</task>'"
    " + '<input>State id: ' + $json.state_id + ' | State: ' + $json.state + ' | Status: ' + $json.status + ' | Sales: $' + $json.sales + ' (' + $json.sales_pct + '% of $' + $json.sales_threshold + ' threshold) | Transactions: ' + $json.transactions + ' (' + $json.transactions_pct + '% of ' + $json.transaction_threshold + ') | Rule: ' + $json.operator + ' comparator ' + $json.comparator + ' | Headroom: $' + $json.headroom_to_sales_threshold + ' | Overage: $' + $json.overage_over_sales_threshold + ' | Transactions needed: ' + $json.transactions_needed + ' | Months to threshold: ' + $json.months_to_sales_threshold + ' | Note: ' + $json.note + ' | Config note: ' + $json.config_note + '</input>'"
    " + '<rules>state_id must be exactly the state id given. accountant_brief: under 70 words, written for the business owner to forward to their accountant. Say what the deterministic check found, then a short checklist draft: gather per-state sales records for the measurement period, confirm what sales count toward the threshold, ask about registration timing. Never give tax advice, never state a filing deadline, never invent a number or a law. If the config note says DEMO, say the config is a demo, not real state law. End the brief with exactly: Confirm with your accountant before registering or filing.</rules>' }}"
)

STICKY = """## AI Sales Tax Nexus Watcher (demo batch - CA + NY verified rules, State C/D/E demo configs)
She crossed California's $500,000 line by $12,400. Nobody told her - the spreadsheet only got opened at year-end. Monthly (Schedule Trigger 1st 09:00) or on a manual batch (Webhook POST /nexus-check: {period_label, states:[{state_id, state, sales, transactions, sales_threshold, transaction_threshold, operator OR/AND/SALES_ONLY, comparator > or >=, already_registered, avg_monthly_sales, data_complete, config_note}]}), deterministic Code checks every state against ITS OWN rule config - thresholds vary by state, there is no universal threshold: CROSSED (OR = either leg, AND = both legs, sales-only = sales leg), APPROACHING (relevant leg >=80% without crossing; AND: one leg met or both >=80%), SAFE, ALREADY_REGISTERED (excluded, listed separately), UNKNOWN (missing data, never guessed, review list). Headroom/overage, transaction gap, months-to-line. AI (Groq) writes the accountant brief + checklist draft ONLY for CROSSED/APPROACHING - never decides nexus, never changes a number, never gives tax advice, brief ends confirm-with-accountant. Ranked report CROSSED > APPROACHING > UNKNOWN > SAFE. Nothing registered/filed/paid automatically. Not tax advice. Schedule runs use the demo batch until a real per-state sales export is connected."""


def switch_rule(status):
    return {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "",
                        "typeValidation": "loose", "version": 2},
            "conditions": [{
                "id": str(uuid.uuid4()),
                "leftValue": "={{ $json.status }}",
                "rightValue": status,
                "operator": {"type": "string", "operation": "equals"},
            }],
            "combinator": "and",
        },
        "renameOutput": True,
        "outputKey": status,
    }


def node(name, ntype, version, x, y, params, extra=None):
    n = {"id": nid(), "name": name, "type": ntype, "typeVersion": version,
         "position": [x, y], "parameters": params}
    if extra:
        n.update(extra)
    return n


def build():
    nodes = [
        node("README Note", "n8n-nodes-base.stickyNote", 1, 0, 0,
             {"color": 4, "content": STICKY, "height": 400, "width": 680}),
        node("Monthly Schedule (1st 09:00)", "n8n-nodes-base.scheduleTrigger", 1.2, 0, 460,
             {"rule": {"interval": [{"field": "cronExpression",
                                     "expression": "0 9 1 * *"}]}},
             {"notes": "Monthly sales-tax nexus watch, 1st of the month 09:00. Runs the demo batch until a real per-state sales export is connected."}),
        node("Nexus Check Webhook", "n8n-nodes-base.webhook", 2, 0, 680,
             {"httpMethod": "POST", "options": {}, "path": WEBHOOK_PATH,
              "responseMode": "responseNode"},
             {"notes": "POST a states batch here (JSON): {period_label: '2026 measurement period', states: [{state_id: 'CA', state: 'California', sales: 512400, transactions: null, sales_threshold: 500000, transaction_threshold: null, operator: 'SALES_ONLY', comparator: '>', already_registered: false, avg_monthly_sales: null, data_complete: true, config_note: '...'}, ...]}. Each state rule arrives as config - thresholds vary by state. sales null = missing (UNKNOWN, never guessed).",
              "webhookId": WEBHOOK_ID}),
        node("Validate Batch", "n8n-nodes-base.code", 2, 280, 560,
             {"jsCode": VALIDATE_JS}),
        node("Normalise States", "n8n-nodes-base.code", 2, 520, 560,
             {"jsCode": NORMALISE_JS}),
        node("Check Nexus Thresholds", "n8n-nodes-base.code", 2, 760, 560,
             {"jsCode": CHECK_JS}),
        node("Route by Status", "n8n-nodes-base.switch", 3.2, 1000, 560,
             {"mode": "rules",
              "rules": {"values": [switch_rule("CROSSED"), switch_rule("APPROACHING"),
                                   switch_rule("SAFE"), switch_rule("UNKNOWN"),
                                   switch_rule("ALREADY_REGISTERED")]},
              "options": {"fallbackOutput": "extra",
                          "renameFallbackOutput": True,
                          "fallbackOutputKey": "UNKNOWN"}}),
        node("Flagged States", "n8n-nodes-base.merge", 3, 1240, 300,
             {"mode": "append", "numberInputs": 2, "options": {}}),
        node("AI Accountant Brief", "@n8n/n8n-nodes-langchain.agent", 3.1, 1480, 300,
             {"promptType": "define", "text": BRIEF_PROMPT,
              "options": {"systemMessage": "You write one short accountant brief per flagged state. Deterministic code decided the status and numbers; you never give tax advice. Return ONLY the JSON object - no markdown, no fences, no extra commentary."}}),
        node("Parse Accountant Brief", "n8n-nodes-base.code", 2, 1720, 300,
             {"jsCode": PARSE_BRIEF_JS, "mode": "runOnceForEachItem"}),
        node("Merge Results", "n8n-nodes-base.merge", 3, 1960, 560,
             {"mode": "append", "numberInputs": 4, "options": {}}),
        node("Rank & Summarise", "n8n-nodes-base.code", 2, 2200, 560,
             {"jsCode": RANK_JS}),
        node("Build Nexus Report", "n8n-nodes-base.code", 2, 2440, 560,
             {"jsCode": BUILD_REPORT_JS}),
        node("Respond — Nexus Report", "n8n-nodes-base.respondToWebhook", 1.1, 2680, 560,
             {"respondWith": "text",
              "responseBody": "={{ JSON.stringify($json) }}",
              "options": {"responseHeaders": {"entries": [
                  {"name": "Content-Type", "value": "application/json; charset=utf-8"}]}}}),
        node("Log Run Summary", "n8n-nodes-base.code", 2, 2920, 560,
             {"jsCode": LOG_JS}),
        node("Groq Chat Model", "@n8n/n8n-nodes-langchain.lmChatGroq", 1, 1480, 60,
             {"model": "openai/gpt-oss-120b",
              "options": {"temperature": 0.3, "maxTokensToSample": 8000}},
             {"credentials": {"groqApi": {"id": GROQ_CREDENTIAL_ID, "name": "Groq account"}}}),
    ]

    connections = {}
    for src, dst, inp in [
        ("Monthly Schedule (1st 09:00)", "Validate Batch", 0),
        ("Nexus Check Webhook", "Validate Batch", 0),
        ("Validate Batch", "Normalise States", 0),
        ("Normalise States", "Check Nexus Thresholds", 0),
        ("Check Nexus Thresholds", "Route by Status", 0),
        ("Flagged States", "AI Accountant Brief", 0),
        ("AI Accountant Brief", "Parse Accountant Brief", 0),
        ("Parse Accountant Brief", "Merge Results", 0),
        ("Merge Results", "Rank & Summarise", 0),
        ("Rank & Summarise", "Build Nexus Report", 0),
        ("Build Nexus Report", "Respond — Nexus Report", 0),
        ("Respond — Nexus Report", "Log Run Summary", 0),
    ]:
        connections.setdefault(src, {"main": [[]]})
        connections[src]["main"][0].append({"index": inp, "node": dst, "type": "main"})
    # Switch: CROSSED + APPROACHING -> AI brief branch; SAFE, UNKNOWN
    # (+ fallback) and ALREADY_REGISTERED bypass the AI.
    connections["Route by Status"] = {"main": [
        [{"index": 0, "node": "Flagged States", "type": "main"}],
        [{"index": 1, "node": "Flagged States", "type": "main"}],
        [{"index": 1, "node": "Merge Results", "type": "main"}],
        [{"index": 2, "node": "Merge Results", "type": "main"}],
        [{"index": 3, "node": "Merge Results", "type": "main"}],
        [{"index": 2, "node": "Merge Results", "type": "main"}],
    ]}
    connections["Groq Chat Model"] = {"ai_languageModel": [
        [{"index": 0, "node": "AI Accountant Brief", "type": "ai_languageModel"}],
    ]}

    return {"id": WORKFLOW_ID, "active": True, "connections": connections,
            "name": WORKFLOW_NAME, "nodes": nodes, "pinData": {},
            "settings": {"executionOrder": "v1"}}


if __name__ == "__main__":
    wf = build()
    out = "/home/hatch/workspace/projects/ai-sales-tax-nexus-watcher/nexus.json"
    with open(out, "w") as f:
        json.dump(wf, f, indent=1, ensure_ascii=False)
    print("wrote", out, "nodes:", len(wf["nodes"]), "id:", wf["id"])
    print("webhookId:", WEBHOOK_ID)
