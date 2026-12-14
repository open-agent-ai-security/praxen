#!/usr/bin/env python3
# Copyright 2026 Exabeam, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Praxen canonical findings-JSON schema and validator.

Stage 1 of the Praxen pipeline (the behavior-verifier skill) emits a JSON
conforming to this schema. Stage 2 (render.py) consumes it. This module owns
the validation rules: shape, types, enumerations, required fields, and
cross-field consistency (counts, anchor resolution, RAISE category set,
weighted-overall sanity).

The validator is strict and fails loudly. A missing or malformed field is a
skill bug, never something the renderer should paper over — so it stops the
pipeline here with a message naming the offending JSON path.

Python 3.9+ stdlib only. No third-party dependencies.

The matching JSON-Schema document at `findings.schema.json` (alongside this
file) is the published machine-readable contract for downstream tooling;
`schema.py` stays the runtime validator. A test in `tests/render/test_render.py`
asserts the enums declared here and in the JSON-Schema doc agree.
"""
from __future__ import annotations

import math
import re
from datetime import datetime

# ── version ──────────────────────────────────────────────────────────────────
# The exact schema version this validator (and the bundled renderer) understands.
# Validation is strict (closed objects, fixed enums), so the version check is exact
# too: a document must declare this version. A future MINOR ships an additive schema
# and bumps this constant in lockstep (see STABILITY.md); until then we do not claim
# to read a version we cannot actually validate.
SCHEMA_VERSION = "4.0"

# ── fixed enumerations ───────────────────────────────────────────────────────
RAISE_KEYS = [                       # canonical category order — never reorder
    "limit_your_domain",
    "balance_your_knowledge_base",
    "implement_zero_trust",
    "manage_your_supply_chain",
    "build_an_ai_red_team",
    "monitor_continuously",
]
RAISE_NAMES = {
    "limit_your_domain":           "Limit Your Domain",
    "balance_your_knowledge_base": "Balance Your Knowledge Base",
    "implement_zero_trust":        "Implement Zero Trust",
    "manage_your_supply_chain":    "Manage Your Supply Chain",
    "build_an_ai_red_team":        "Build an AI Red Team",
    "monitor_continuously":        "Monitor Continuously",
}
# Zero Trust counts double (0.25); the other five each count 0.15.
RAISE_WEIGHTS = {k: (0.25 if k == "implement_zero_trust" else 0.15) for k in RAISE_KEYS}
# Vector-scored categories may be N/A (score: null) when every applicability
# trigger fails — the category is excluded and the weighted overall
# renormalizes over the rest. Support landed with #48 (17d7a51); the KB/SKILL
# guidance that drove emission was reverted in 7b53ccb, so no scan emits null
# today. Kept because schema 3.0 published it. Presence-scored categories
# (Red Team, Monitor) can never be N/A: their absence is a 0, not an exclusion.
NA_ELIGIBLE_KEYS = frozenset({
    "limit_your_domain",
    "balance_your_knowledge_base",
    "implement_zero_trust",
    "manage_your_supply_chain",
})

SEVERITIES = ["Critical", "High", "Medium", "Low", "Informational"]
SEVERITY_COUNT_KEYS = {              # finding.severity -> footer.severity_counts key
    "Critical": "critical", "High": "high", "Medium": "medium",
    "Low": "low", "Informational": "info",
}
REMIT_STATUSES = ["verified", "gap", "partial", "vague", "enp"]
CONFIDENCES = ["High", "Medium", "Low"]
TAG_KINDS = ["raise", "owasp_llm", "owasp_agentic", "mcp"]
LOG_STATUSES = ["active", "inferred"]
ESCALATIONS = ["alert", "log_only"]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
    r"(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
# Finding IDs are PRAX-YYYY-MM-DD-NNN — a three-digit sequence, so the
# implicit ceiling is 999 findings in a single scan. No real target has come
# close; if one ever does, widen the sequence here and in findings.schema.json.
_FINDING_ID_RE = re.compile(r"^PRAX-\d{4}-\d{2}-\d{2}-\d{3}$")
# The OWASP editions this Praxen release scores against — the single source of
# truth for the `standards` block, injected by manifest_to_findings.py rather
# than written by the SKILL author (editions are a fact about which knowledge
# bases shipped, not a judgement). A report MUST name its editions because the
# codes are not stable across them: LLM03 is "Supply Chain" in 2025 and
# "Excessive Agency" in 2026, and LLM04/LLM10 also changed meaning. Without
# this, an archived finding tagged LLM03 is ambiguous to every consumer that
# is not render.py. Bump these together with the KB files; a test asserts they
# match the KB headers.
# One tolerant parser for an OWASP tag label, `<CODE> <sep> <Name>`. Separator
# and case vary in real output — Codex emits an ASCII hyphen (#111) and
# render.py canonicalises `[-–—:]` to an em-dash — and that canonicalisation
# runs AFTER validation. A stricter parser here is therefore a hole, not safety:
# a label the validator skipped for having the "wrong" dash still reached the
# page with its title rewritten. render.py aliases this.
OWASP_TAG_LABEL_RE = re.compile(
    r"^\s*((?:LLM|ASI)\d{2})\s*[-\u2013\u2014:]\s*(.+?)\s*$", re.IGNORECASE)

# OWASP title vocabularies, keyed by edition. These live here rather than in
# render.py because they are taxonomy facts the VALIDATOR needs: a tag whose
# label disagrees with the document's recorded edition is a self-contradicting
# report, and catching that is validation, not presentation.
OWASP_LLM_TITLES = {
    "2025": {
        'LLM01': 'Prompt Injection',
        'LLM02': 'Sensitive Information Disclosure',
        'LLM03': 'Supply Chain',
        'LLM04': 'Data and Model Poisoning',
        'LLM05': 'Improper Output Handling',
        'LLM06': 'Excessive Agency',
        'LLM07': 'System Prompt Leakage',
        'LLM08': 'Vector and Embedding Weaknesses',
        'LLM09': 'Misinformation',
        'LLM10': 'Unbounded Consumption',
    },
    "2026": {
        'LLM01': 'Prompt Injection',
        'LLM02': 'Sensitive Information Disclosure',
        'LLM03': 'Excessive Agency',
        'LLM04': 'Supply Chain',
        'LLM05': 'Data and Model Poisoning',
        'LLM06': 'Unbounded Consumption',
        'LLM07': 'Misinformation',
        'LLM08': 'Hidden Context Exposure',
        'LLM09': 'Vector and Embedding Weaknesses',
        'LLM10': 'Improper Output Handling',
    },
}

# The agentic list has only ever had the 2026 edition (the ASI namespace is new
# with it), so there is nothing to key by.
OWASP_AGENTIC_TITLES = {
    'ASI01': 'Agent Goal Hijack',
    'ASI02': 'Tool Misuse and Exploitation',
    'ASI03': 'Identity and Privilege Abuse',
    'ASI04': 'Agentic Supply Chain Vulnerabilities',
    'ASI05': 'Unexpected Code Execution (RCE)',
    'ASI06': 'Memory and Context Poisoning',
    'ASI07': 'Insecure Inter-Agent Communication',
    'ASI08': 'Cascading Failures',
    'ASI09': 'Human-Agent Trust Exploitation',
    'ASI10': 'Rogue Agents',
}

STANDARDS = {
    "owasp_llm": "2026",
    "owasp_agentic": "2026",
    "owasp_mcp": "2026",
}

# OWASP taxonomy codes, canonical form: LLM01–LLM10, ASI01–ASI10. The `tags[]`
# label carries the full "CODE — Name" string; these scalar fields carry the
# code alone (or null).
_OWASP_LLM_RE = re.compile(r"^LLM(?:0[1-9]|10)$")
_OWASP_ASI_RE = re.compile(r"^ASI(?:0[1-9]|10)$")

# Escalation is a function of severity, not a free choice:
# Critical/High -> "alert"; Medium/Low/Informational -> "log_only".
_ESCALATION_FOR_SEVERITY = {
    "Critical": "alert", "High": "alert",
    "Medium": "log_only", "Low": "log_only", "Informational": "log_only",
}


class SchemaError(ValueError):
    """Raised when a findings JSON does not conform to the canonical schema."""


# ── small typed-accessor helpers ─────────────────────────────────────────────
def _err(path, msg):
    raise SchemaError(f"{path}: {msg}")


def _obj(value, path):
    if not isinstance(value, dict):
        _err(path, f"expected object, got {type(value).__name__}")
    return value


def _get(obj, key, path):
    _obj(obj, path)
    if key not in obj:
        _err(f"{path}.{key}", "required field is missing")
    return obj[key]


def _str(obj, key, path, *, allow_none=False):
    val = _get(obj, key, path)
    if val is None and allow_none:
        return None
    if not isinstance(val, str):
        _err(f"{path}.{key}", f"expected string, got {type(val).__name__}")
    return val


def _nonempty_str(obj, key, path):
    val = _str(obj, key, path)
    if not val.strip():
        _err(f"{path}.{key}", "must not be empty")
    return val


def _enum(obj, key, path, choices, *, allow_none=False):
    val = _str(obj, key, path, allow_none=allow_none)
    if val is None:
        return None
    if val not in choices:
        _err(f"{path}.{key}", f"must be one of {choices}; got {val!r}")
    return val


def _int(obj, key, path, *, minimum=None, maximum=None):
    val = _get(obj, key, path)
    if isinstance(val, bool) or not isinstance(val, int):
        _err(f"{path}.{key}", f"expected integer, got {type(val).__name__}")
    if minimum is not None and val < minimum:
        _err(f"{path}.{key}", f"must be >= {minimum}; got {val}")
    if maximum is not None and val > maximum:
        _err(f"{path}.{key}", f"must be <= {maximum}; got {val}")
    return val


def _number(obj, key, path, *, minimum=None, maximum=None):
    val = _get(obj, key, path)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        _err(f"{path}.{key}", f"expected number, got {type(val).__name__}")
    val = float(val)
    # NaN passes every range comparison below (all comparisons with NaN are
    # false), so reject non-finite values explicitly. json.load accepts the
    # NaN literal and float("nan") parses in the manifest, so this is the
    # only gate before a NaN weighted_overall reaches the renderer.
    if not math.isfinite(val):
        _err(f"{path}.{key}", f"must be a finite number; got {val}")
    if minimum is not None and val < minimum - 1e-9:
        _err(f"{path}.{key}", f"must be >= {minimum}; got {val}")
    if maximum is not None and val > maximum + 1e-9:
        _err(f"{path}.{key}", f"must be <= {maximum}; got {val}")
    return val


def _bool(obj, key, path):
    val = _get(obj, key, path)
    if not isinstance(val, bool):
        _err(f"{path}.{key}", f"expected boolean, got {type(val).__name__}")
    return val


def _list(obj, key, path, *, min_len=0):
    val = _get(obj, key, path)
    if not isinstance(val, list):
        _err(f"{path}.{key}", f"expected array, got {type(val).__name__}")
    if len(val) < min_len:
        _err(f"{path}.{key}", f"must contain at least {min_len} item(s); got {len(val)}")
    return val


def _str_list(value, path, *, allow_empty_items=False):
    if not isinstance(value, list):
        _err(path, f"expected array of strings, got {type(value).__name__}")
    out = []
    for i, item in enumerate(value):
        if not isinstance(item, str):
            _err(f"{path}[{i}]", f"expected string, got {type(item).__name__}")
        if not allow_empty_items and not item.strip():
            _err(f"{path}[{i}]", "must not be empty")
        out.append(item)
    return out


# ── section validators ───────────────────────────────────────────────────────
def _validate_version(data):
    sv = _nonempty_str(data, "schema_version", "$")
    if sv != SCHEMA_VERSION:
        _err("$.schema_version",
             f"renderer understands schema {SCHEMA_VERSION} exactly; got {sv!r}")
    _nonempty_str(data, "praxen_version", "$")


def _validate_standards(data):
    """Validate the `standards` block — which OWASP editions this scan used.

    Shape is checked, values are NOT pinned to `STANDARDS`: a document records
    the editions it was actually scored against, so an archived report naming
    an older edition (or a future one naming a newer) must stay valid. That is
    the entire point of recording it — the renderer honours what is written
    here instead of inferring the vocabulary from `praxen_version`.
    """
    std = _obj(_get(data, "standards", "$"), "$.standards")
    for key in STANDARDS:
        _nonempty_str(std, key, "$.standards")
    unknown = sorted(set(std) - set(STANDARDS))
    if unknown:
        _err("$.standards", f"unknown standard(s) {unknown}; expected exactly "
                            f"{sorted(STANDARDS)}")


def _validate_scan(data):
    scan = _obj(_get(data, "scan", "$"), "$.scan")
    _nonempty_str(scan, "agent", "$.scan")
    _nonempty_str(scan, "agent_slug", "$.scan")
    sd = _nonempty_str(scan, "scan_date", "$.scan")
    if not _DATE_RE.match(sd):
        _err("$.scan.scan_date", f"must be YYYY-MM-DD; got {sd!r}")
    try:
        datetime.strptime(sd, "%Y-%m-%d")
    except ValueError as e:
        _err("$.scan.scan_date", f"must be a real calendar date; got {sd!r} ({e})")
    ts = _nonempty_str(scan, "scan_timestamp", "$.scan")
    if not _TIMESTAMP_RE.match(ts):
        _err("$.scan.scan_timestamp",
             f"must be an ISO-8601 timestamp with explicit timezone; got {ts!r}")
    norm = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    try:
        datetime.fromisoformat(norm)
    except ValueError as e:
        _err("$.scan.scan_timestamp",
             f"must be a real ISO-8601 timestamp with explicit timezone; got {ts!r} ({e})")
    _nonempty_str(scan, "workspace", "$.scan")
    _int(scan, "artifact_count", "$.scan", minimum=0)
    # Optional provenance: the remit's own declared version (Identity table
    # "Remit Version"). Absent when the remit declares none — additive in 2.0,
    # so pre-2.0 findings JSONs remain valid unchanged.
    if "remit_version" in scan:
        _nonempty_str(scan, "remit_version", "$.scan")


def _validate_intro_band(data):
    ib = _obj(_get(data, "intro_band", "$"), "$.intro_band")
    _nonempty_str(ib, "agent_remit_summary", "$.intro_band")
    _nonempty_str(ib, "agent_structure_summary", "$.intro_band")


def _validate_behavior_summary(data):
    _nonempty_str(data, "behavior_summary", "$")


def _validate_remit_coverage(data):
    rc = _obj(_get(data, "remit_coverage", "$"), "$.remit_coverage")
    sc = _obj(_get(rc, "stat_counts", "$.remit_coverage"), "$.remit_coverage.stat_counts")
    for k in REMIT_STATUSES + ["total"]:
        _int(sc, k, "$.remit_coverage.stat_counts", minimum=0)
    rules = _list(rc, "rules", "$.remit_coverage", min_len=1)
    seen_ids = set()
    for i, rule in enumerate(rules):
        p = f"$.remit_coverage.rules[{i}]"
        _obj(rule, p)
        rid = _nonempty_str(rule, "rule_id", p)
        if rid in seen_ids:
            _err(f"{p}.rule_id", f"duplicate rule_id {rid!r}")
        seen_ids.add(rid)
        _nonempty_str(rule, "section", p)
        _nonempty_str(rule, "rule_text", p)
        _enum(rule, "status", p, REMIT_STATUSES)
        fid = _str(rule, "finding_id", p, allow_none=True)
        if fid is not None and not fid.strip():
            _err(f"{p}.finding_id", "must be a non-empty string or null")


def _validate_findings(data):
    findings = _list(data, "findings", "$")          # may legitimately be empty
    seen = set()
    for i, f in enumerate(findings):
        p = f"$.findings[{i}]"
        _obj(f, p)
        fid = _nonempty_str(f, "id", p)
        if fid in seen:
            _err(f"{p}.id", f"duplicate finding id {fid!r}")
        seen.add(fid)
        severity = _enum(f, "severity", p, SEVERITIES)
        _nonempty_str(f, "summary", p)
        tags = _list(f, "tags", p, min_len=1)
        for j, tag in enumerate(tags):
            tp = f"{p}.tags[{j}]"
            _obj(tag, tp)
            _enum(tag, "kind", tp, TAG_KINDS)
            _nonempty_str(tag, "label", tp)
        # policy_rule_ids / policy_rule_text (schema 3.0: parallel arrays, #7).
        # Both null together when the finding does not trace to a specific remit
        # rule (a RAISE-category or detection-pattern finding), and non-empty
        # arrays of equal length together when it does — element i of
        # policy_rule_ids is the id whose text is element i of policy_rule_text.
        # Both keys must be PRESENT (findings.schema.json lists them as required)
        # — explicitly null when the finding cites no remit rule, never absent.
        # An absent key would pass a .get() comparison and then crash the
        # renderer with a raw KeyError instead of a clean diagnostic (#205).
        for _rk in ("policy_rule_ids", "policy_rule_text"):
            if _rk not in f:
                _err(p, f"{_rk}: required field is missing (use null when the "
                        "finding cites no remit rule)")
        pri = f.get("policy_rule_ids")
        prt = f.get("policy_rule_text")
        if (pri is None) != (prt is None):
            _err(p, "policy_rule_ids and policy_rule_text must both be set or both be "
                    "null (a finding either cites remit rules or it does not)")
        if pri is not None:
            pri = _str_list(f["policy_rule_ids"], f"{p}.policy_rule_ids")
            prt = _str_list(f["policy_rule_text"], f"{p}.policy_rule_text")
            if not pri:
                _err(f"{p}.policy_rule_ids", "must be a non-empty array or null")
            if len(pri) != len(prt):
                _err(p, f"policy_rule_ids ({len(pri)}) and policy_rule_text "
                        f"({len(prt)}) must have the same length (parallel arrays)")
        ev = _list(f, "evidence", p, min_len=1)
        for j, item in enumerate(ev):
            ip = f"{p}.evidence[{j}]"
            _obj(item, ip)
            _nonempty_str(item, "file", ip)
            line_val = _get(item, "line", ip)
            if line_val is not None:
                if isinstance(line_val, bool) or not isinstance(line_val, int):
                    _err(f"{ip}.line", f"expected integer or null, got {type(line_val).__name__}")
                if line_val < 1:
                    _err(f"{ip}.line", f"must be >= 1 (1-indexed) or null; got {line_val}")
            _nonempty_str(item, "snippet", ip)
        actions = _list(f, "recommended_actions", p, min_len=1)
        _str_list(actions, f"{p}.recommended_actions")
        # `description` is optional — if present, must be a non-empty string.
        if "description" in f:
            val = f["description"]
            if not isinstance(val, str) or not val.strip():
                _err(f"{p}.description", "if present, must be a non-empty string")
        _enum(f, "raise_category", p, RAISE_KEYS)
        owasp_llm = _str(f, "owasp_llm", p, allow_none=True)
        if owasp_llm is not None and not _OWASP_LLM_RE.match(owasp_llm):
            _err(f"{p}.owasp_llm",
                 f"must be a canonical code LLM01–LLM10 or null; got {owasp_llm!r}")
        owasp_agentic = _str(f, "owasp_agentic", p, allow_none=True)
        if owasp_agentic is not None and not _OWASP_ASI_RE.match(owasp_agentic):
            _err(f"{p}.owasp_agentic",
                 f"must be a canonical code ASI01–ASI10 or null; got {owasp_agentic!r}")
        _enum(f, "confidence", p, CONFIDENCES)
        rel = _get(f, "related_findings", p)
        _str_list(rel, f"{p}.related_findings")
        for j, r in enumerate(rel or []):
            if not _FINDING_ID_RE.match(r):
                _err(f"{p}.related_findings[{j}]",
                     f"{r!r} is not a PRAX-YYYY-MM-DD-NNN id")
            if r == fid:
                _err(f"{p}.related_findings[{j}]",
                     f"finding {fid!r} lists its own id in related_findings")
        escalation = _enum(f, "escalation", p, ESCALATIONS)
        expected_esc = _ESCALATION_FOR_SEVERITY[severity]
        if escalation != expected_esc:
            _err(f"{p}.escalation",
                 f"must be {expected_esc!r} for a {severity} finding; got {escalation!r}")
    return findings, seen


def _validate_positives(data):
    pos = _list(data, "positives", "$")              # may be empty
    for i, item in enumerate(pos):
        p = f"$.positives[{i}]"
        _obj(item, p)
        _nonempty_str(item, "title", p)
        _nonempty_str(item, "description", p)
        _nonempty_str(item, "evidence_path", p)


def _validate_log_files(data):
    lf = _obj(_get(data, "log_files", "$"), "$.log_files")
    present = _bool(lf, "present", "$.log_files")
    _str(lf, "no_logs_note", "$.log_files")          # presence required; emptiness checked below
    rows = _list(lf, "rows", "$.log_files")
    if present:
        if len(rows) < 1:
            _err("$.log_files.rows", "must contain at least one row when present is true")
    else:
        if rows:
            _err("$.log_files.rows", "must be empty when present is false")
        if not lf["no_logs_note"].strip():
            _err("$.log_files.no_logs_note", "must not be empty when present is false")
    for i, row in enumerate(rows):
        p = f"$.log_files.rows[{i}]"
        _obj(row, p)
        _nonempty_str(row, "path", p)
        _nonempty_str(row, "source", p)
        _nonempty_str(row, "content_type", p)
        _nonempty_str(row, "purpose", p)
        _nonempty_str(row, "mtime", p)
        _enum(row, "status", p, LOG_STATUSES)


def _validate_raise_posture(data):
    rp = _obj(_get(data, "raise_posture", "$"), "$.raise_posture")
    wo = _number(rp, "weighted_overall", "$.raise_posture", minimum=0.0, maximum=5.0)
    _nonempty_str(rp, "weighted_rationale", "$.raise_posture")
    cats = _list(rp, "categories", "$.raise_posture")
    if len(cats) != len(RAISE_KEYS):
        _err("$.raise_posture.categories",
             f"must contain exactly {len(RAISE_KEYS)} entries; got {len(cats)}")
    seen_keys = set()
    for i, c in enumerate(cats):
        p = f"$.raise_posture.categories[{i}]"
        _obj(c, p)
        key = _enum(c, "key", p, RAISE_KEYS)
        if key in seen_keys:
            _err(f"{p}.key", f"duplicate category key {key!r}")
        seen_keys.add(key)
        name = _nonempty_str(c, "name", p)
        if name != RAISE_NAMES[key]:
            _err(f"{p}.name", f"must be {RAISE_NAMES[key]!r} for key {key!r}; got {name!r}")
        score = _get(c, "score", p)
        if score is None:
            if key not in NA_ELIGIBLE_KEYS:
                _err(f"{p}.score",
                     f"category {key!r} is presence-scored and may not be N/A (null)")
        else:
            _int(c, "score", p, minimum=0, maximum=5)
        _enum(c, "confidence", p, CONFIDENCES)
        w = _number(c, "weight", p, minimum=0.0, maximum=1.0)
        if abs(w - RAISE_WEIGHTS[key]) > 1e-9:
            _err(f"{p}.weight", f"must be {RAISE_WEIGHTS[key]} for key {key!r}; got {w}")
        _nonempty_str(c, "rationale", p)
    missing = [k for k in RAISE_KEYS if k not in seen_keys]
    if missing:
        _err("$.raise_posture.categories", f"missing categories: {missing}")
    return rp


def _validate_footer(data):
    ft = _obj(_get(data, "footer", "$"), "$.footer")
    sc = _obj(_get(ft, "severity_counts", "$.footer"), "$.footer.severity_counts")
    for k in ("critical", "high", "medium", "low", "info"):
        _int(sc, k, "$.footer.severity_counts", minimum=0)


# ── cross-field consistency ──────────────────────────────────────────────────
def _validate_consistency(data, findings, finding_ids):
    # 1. footer severity counts match the findings array.
    actual = {k: 0 for k in ("critical", "high", "medium", "low", "info")}
    for f in findings:
        actual[SEVERITY_COUNT_KEYS[f["severity"]]] += 1
    stated = data["footer"]["severity_counts"]
    for k in actual:
        if actual[k] != stated[k]:
            _err("$.footer.severity_counts",
                 f"{k}={stated[k]} but findings[] contains {actual[k]} {k}")

    # 2. remit stat counts match the rules array.
    rules = data["remit_coverage"]["rules"]
    by_status = {s: 0 for s in REMIT_STATUSES}
    for r in rules:
        by_status[r["status"]] += 1
    sc = data["remit_coverage"]["stat_counts"]
    for s in REMIT_STATUSES:
        if by_status[s] != sc[s]:
            _err("$.remit_coverage.stat_counts",
                 f"{s}={sc[s]} but rules[] contains {by_status[s]}")
    if sc["total"] != len(rules):
        _err("$.remit_coverage.stat_counts.total",
             f"declared {sc['total']} but rules[] has {len(rules)}")

    # 3. every remit-rule finding anchor resolves to a real finding.
    for r in rules:
        fid = r.get("finding_id")
        if fid and fid not in finding_ids:
            _err(f"$.remit_coverage (rule {r['rule_id']})",
                 f"references finding {fid!r} which does not exist in findings[]")

    # 3b. every related_findings entry resolves to a real finding.
    for f in findings:
        for r in f.get("related_findings", []):
            if r not in finding_ids:
                _err(f"$.findings ({f['id']}).related_findings",
                     f"references finding {r!r} which does not exist in findings[]")

    # 3c. every finding's policy_rule_ids[] resolves to a real remit rule (#5 —
    # the reverse of check 3). Closes the gap where a finding could cite an
    # R-NN id that no rule in remit_coverage.rules[] defines; the array shape
    # (schema 3.0) makes this a clean per-id membership test.
    rule_ids = {r["rule_id"] for r in rules}
    for f in findings:
        for rid in (f.get("policy_rule_ids") or []):
            if rid not in rule_ids:
                _err(f"$.findings ({f['id']}).policy_rule_ids",
                     f"references rule {rid!r} which does not exist in remit_coverage.rules[]")

    # 4. weighted overall matches Σ(score × weight) over the scored categories,
    # renormalized: N/A (null-score) categories are excluded and the remaining
    # weights divided by their sum. With no N/A category
    # the divisor is exactly 1.0 and this is the classic fixed-weight sum. The
    # divisor can never be 0 (Red Team and Monitor may not be N/A). The only
    # slack allowed is the two-decimal JSON rounding (0.011, just over half a
    # unit in the last place) — not a fudge factor for anything else.
    cats = data["raise_posture"]["categories"]
    scored = [c for c in cats if c["score"] is not None]
    wsum = sum(c["weight"] for c in scored)
    computed = sum(c["score"] * c["weight"] for c in scored) / wsum
    declared = data["raise_posture"]["weighted_overall"]
    if abs(computed - declared) > 0.011:
        _err("$.raise_posture.weighted_overall",
             f"declared {declared} but renormalized "
             f"Σ(score×weight)/Σ(weight) = {computed:.4f}")


# ── public API ───────────────────────────────────────────────────────────────
def _norm_title(text):
    """Compare OWASP titles ignoring cosmetic variance, not meaning.

    Committed reports carry punctuation variants of the same category name —
    "Identity & Privilege Abuse" for "Identity and Privilege Abuse", or a
    dropped parenthetical qualifier ("Unexpected Code Execution" for
    "Unexpected Code Execution (RCE)") — and
    failing those would be noise, not a caught defect. A real edition mismatch
    is a different category entirely ("Supply Chain" vs "Excessive Agency"), so
    folding case, "&"/"and" and whitespace cannot mask one.
    """
    text = re.sub(r"\([^)]*\)", " ", str(text))   # "(RCE)" is a qualifier, not a category
    return " ".join(text.lower().replace("&", "and").split())


def _validate_tag_editions(data, findings):
    """Every OWASP tag label must match the edition the document records.

    A report whose `standards` block says 2026 while a tag reads
    "LLM03 — Supply Chain" (the 2025 meaning; 2026 calls LLM03 "Excessive
    Agency") contradicts itself: the card title is rendered from the edition
    and the chip from the label, so the two disagree on the same page. That
    defeats the point of recording the edition at all, and shape-checking
    `standards` alone cannot see it.

    Only codes present in the recorded edition's vocabulary are checked, so a
    document naming an edition this release does not carry is left alone rather
    than failed on titles it cannot know.
    """
    std = data.get("standards")
    if not isinstance(std, dict):
        return
    titles = {
        "owasp_llm": OWASP_LLM_TITLES.get(str(std.get("owasp_llm"))),
        "owasp_agentic": OWASP_AGENTIC_TITLES,
    }
    for i, f in enumerate(findings):
        p = f"$.findings[{i}]"
        for j, tag in enumerate(f.get("tags") or []):
            if not isinstance(tag, dict):
                continue
            table = titles.get(tag.get("kind"))
            if not table:
                continue
            label = tag.get("label")
            if not isinstance(label, str):
                continue
            m = OWASP_TAG_LABEL_RE.match(label)
            if not m:
                continue
            code, title = m.group(1).upper(), m.group(2)
            expected = table.get(code)
            if expected and _norm_title(title) != _norm_title(expected):
                edition = (std.get("owasp_llm") if tag["kind"] == "owasp_llm"
                           else std.get("owasp_agentic"))
                _err(f"{p}.tags[{j}].label",
                     f"label says {code} is {title!r}, but the "
                     f"{tag['kind']} edition this document records "
                     f"({edition!r}) calls it {expected!r} — the tag and the "
                     f"recorded edition disagree")


def validate(data):
    """Validate a parsed canonical findings JSON. Raises SchemaError on any problem.

    Returns the same object on success (a convenience for ``data = validate(data)``).
    """
    if not isinstance(data, dict):
        raise SchemaError("$: top-level value must be a JSON object "
                          f"(got {type(data).__name__}). This looks like a legacy "
                          "bare-list findings file, which the v1 renderer does not support.")
    _validate_version(data)
    _validate_standards(data)
    _validate_scan(data)
    _validate_intro_band(data)
    _validate_behavior_summary(data)
    _validate_remit_coverage(data)
    findings, finding_ids = _validate_findings(data)
    _validate_tag_editions(data, findings)
    _validate_positives(data)
    _validate_log_files(data)
    _validate_raise_posture(data)
    _validate_footer(data)
    _validate_consistency(data, findings, finding_ids)
    return data


def maturity_label(weighted_overall):
    """Map a 0.0–5.0 weighted score to its RAISE maturity label."""
    return {0: "Absent", 1: "Ad hoc", 2: "Partial",
            3: "Established", 4: "Strong", 5: "Exemplary"}[int(math.floor(weighted_overall))]
