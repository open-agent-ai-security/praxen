#!/usr/bin/env python3
# Copyright 2026 Exabeam, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Self-contained smoke tests for the Praxen render pipeline (schema.py + render.py).

No pytest dependency — run directly:

    python3 tests/render/test_render.py

Covers:
  * schema validation accepts a well-formed canonical fixture
  * render.py produces HTML with zero unsubstituted placeholders / leftover markers
  * render.py output is byte-deterministic
  * rendered HTML/TXT match the committed golden files (tests/fixtures/finbot.golden.*)
  * HTML normalises stray HTML entities in prose (no double-escaping)
  * untrusted evidence laced with XSS payloads is HTML-escaped — no live
    <script>/<img>/event-handler/javascript: markup reaches the report, while the
    bare-tag allowlist (<strong> etc.) still renders (security regression net)
  * a credential-shaped evidence snippet triggers a best-effort stderr WARNING
    (location + pattern, never the value) without changing the rendered output
  * --out-txt-only mode works
  * every committed regression baseline under tests/baselines/ validates against
    schema.py, and the post-relicense ones re-render byte-identically from their
    JSON and quote their remit doc verbatim
  * every showcase example under examples/ validates against schema.py and
    re-renders byte-identically from its JSON
  * negative cases (legacy bare list, missing field, count mismatch, bad enum,
    missing RAISE category, broken anchor) all fail loudly with a non-zero exit
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKILL_DIR = os.path.join(REPO_ROOT, "skills", "behavior-verifier")
RENDER_PY = os.path.join(SKILL_DIR, "render.py")
TEMPLATE = os.path.join(SKILL_DIR, "report_template.html")
FIXTURE = os.path.join(REPO_ROOT, "tests", "fixtures", "finbot.canonical.json")

# The remit-verbatim invariant binds a baseline's rule_text to the *current*
# tests/remits/<slug>.md. Only the CURRENT baseline set is gated this way; older
# sets are retained on disk as archival diff-history and are NOT re-checked against
# evolving remits (schema + byte-render still apply to them). Bump on each re-baseline.
# Single source of truth: the CURRENT marker file the coverage generators also read,
# so the two can't drift and silently gate the wrong set on a re-baseline.
CURRENT_BASELINE = (Path(REPO_ROOT) / "tests" / "baselines" / "CURRENT").read_text(encoding="utf-8").strip()
assert (Path(REPO_ROOT) / "tests" / "baselines" / CURRENT_BASELINE).is_dir(), \
    f"CURRENT names {CURRENT_BASELINE!r} but tests/baselines/{CURRENT_BASELINE}/ does not exist"

sys.path.insert(0, SKILL_DIR)
import schema  # noqa: E402
import render  # noqa: E402
import manifest_to_findings as mtf  # noqa: E402

_passed = 0
_failed = 0


def check(name, cond, detail=""):
    global _passed, _failed
    if cond:
        _passed += 1
        print(f"  ok   {name}")
    else:
        _failed += 1
        print(f"  FAIL {name}" + (f"  — {detail}" if detail else ""))


def run_render(args):
    return subprocess.run([sys.executable, RENDER_PY, *args],
                          capture_output=True, text=True)


# Small file-I/O helpers — Path.read_*/write_* open, (de)serialise, and close in
# one call, so no bare `open(...).read()` is left dangling (matters in the
# baseline loop in section 6, and keeps the file uniform).
def schema_accepts(doc) -> bool:
    """True if schema.validate accepts doc — for mutation checks where the
    raise is the expected outcome."""
    try:
        schema.validate(doc)
        return True
    except schema.SchemaError:
        return False


def read_text(path) -> str:
    return Path(path).read_text(encoding="utf-8")


def read_bytes(path) -> bytes:
    return Path(path).read_bytes()


def text_or_empty(path) -> str:
    return read_text(path) if os.path.exists(path) else ""


def load_json(path):
    return json.loads(read_text(path))


def dump_json(path, obj) -> None:
    Path(path).write_text(json.dumps(obj), encoding="utf-8")


def _norm_remit_quote(s: str) -> str:
    # rule_text / policy_rule_text quote the remit's policy *text*; Markdown
    # emphasis (** * `) is formatting, not content, and the skill strips it.
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "").replace("`", "")).strip()


def _remit_quote_violations(bdata, remit_text: str):
    norm_remit = _norm_remit_quote(remit_text)
    quoted = [("rule_text", rule["rule_id"], rule["rule_text"])
              for rule in bdata["remit_coverage"]["rules"]]
    for f in bdata["findings"]:
        prt = f.get("policy_rule_text") or []
        # schema 3.0: policy_rule_text is a list (parallel to policy_rule_ids);
        # tolerate the legacy 2.0 " / "-joined string form.
        segs = prt if isinstance(prt, list) else str(prt).split(" / ")
        for seg in segs:
            if seg and seg.strip():
                quoted.append(("policy_rule_text", f["id"], seg.strip()))
    return [(kind, who, txt) for (kind, who, txt) in quoted
            if _norm_remit_quote(txt) not in norm_remit]


def main():
    tmp = tempfile.mkdtemp(prefix="praxen_render_test_")
    data = load_json(FIXTURE)

    # 1. schema accepts the fixture
    try:
        schema.validate(data)
        check("schema.validate accepts the canonical fixture", True)
    except schema.SchemaError as e:
        check("schema.validate accepts the canonical fixture", False, str(e))

    # 2. happy-path render
    out_html = os.path.join(tmp, "a.html")
    out_txt = os.path.join(tmp, "a.txt")
    r = run_render(["--findings", FIXTURE, "--template", TEMPLATE,
                    "--out-html", out_html, "--out-txt", out_txt])
    check("render exits 0 on the fixture", r.returncode == 0, r.stderr.strip())
    # On success render.py emits one summary line per output file:
    #   render.py: wrote <path> (N findings, 0 schema errors)
    # so the operator has an explicit confirmation of the file written, the
    # finding count, and the validator's (silent) all-clear in one place.
    # Match against the set of stdout lines (not substrings of `r.stdout`) so
    # the expected line has to be a *whole* line — catches format drift that
    # a substring check would miss (e.g. a preamble warning prepended later).
    n_findings_fixture = len(load_json(FIXTURE)["findings"])
    expected_summary = f"({n_findings_fixture} findings, 0 schema errors)"
    stdout_lines = set(r.stdout.splitlines())
    check("stdout has one summary line per output file with count + schema status",
          (f"render.py: wrote {out_html} {expected_summary}" in stdout_lines
           and f"render.py: wrote {out_txt} {expected_summary}" in stdout_lines),
          f"got: {r.stdout!r}")
    html = text_or_empty(out_html)
    txt = text_or_empty(out_txt)
    check("HTML has no unsubstituted {{PLACEHOLDER}}",
          not re.search(r"\{\{[A-Z0-9_]+\}\}", html))
    check("HTML has no leftover REPEAT/END/PICK/Variant markers",
          not re.search(r"<!--\s*(REPEAT:|END:|PICK:|Variant [AB]:)", html))
    check("HTML strips all template comments (incl. the license header)", "<!--" not in html)
    check("HTML carries no Exabeam copyright / proprietary notice in the report body",
          "Copyright" not in html and "Proprietary" not in html and "All Rights Reserved" not in html)
    check("HTML footer carries the Praxen attribution and project-sponsor link",
          "Project sponsored by" in html and "exabeam.com" in html and "github.com/open-agent-ai-security/praxen" in html)
    check("HTML carries the agent name and version", "FinBot" in html and "Praxen v0.3.0" in html)
    check("TXT footer carries the Praxen attribution and project-sponsor link",
          "Generated by Praxen" in txt and "exabeam.com" in txt and "github.com/open-agent-ai-security/praxen" in txt)
    bad_links = [h for h in re.findall(r'href="([^"]*)"', html)
                 if not (h.startswith("#") or h.startswith("http://") or h.startswith("https://"))]
    check("HTML has no relative/broken <a href> (only #anchors and absolute URLs)",
          not bad_links, f"found: {bad_links}")
    # The findings tally lives in the masthead severity strip (the footer no longer
    # repeats it). Each tier renders as `<b>N</b><span>Tier</span>`.
    check("masthead severity strip matches the fixture tally",
          "<b>8</b><span>Critical</span>" in html and "<b>6</b><span>High</span>" in html
          and "<b>2</b><span>Medium</span>" in html)
    check("TXT summary is non-empty and names the agent", "FinBot" in txt and len(txt) > 200)
    check("TXT lists Critical findings", "CRITICAL FINDINGS" in txt)
    check("TXT lists High findings", "HIGH FINDINGS" in txt)
    # The report must stay self-contained — it renders offline (file://) and
    # nothing phones home (PRAXEN_SPEC §7). It must carry NO external script or
    # analytics beacon; web analytics live only on the docs/landing pages, never
    # here. Guards against a "consistency" edit copying the docs analytics snippet
    # into report_template.html.
    check("report HTML loads no external script / analytics beacon (self-contained, no phone-home)",
          re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I) is None
          and "goatcounter" not in html.lower() and "gc.zgo.at" not in html.lower()
          and "cloudflareinsights" not in html.lower() and "beacon.min.js" not in html.lower())

    # 3. determinism
    out_html2 = os.path.join(tmp, "b.html")
    out_txt2 = os.path.join(tmp, "b.txt")
    run_render(["--findings", FIXTURE, "--template", TEMPLATE,
                "--out-html", out_html2, "--out-txt", out_txt2])
    check("HTML render is byte-deterministic", read_bytes(out_html) == read_bytes(out_html2))
    check("TXT render is byte-deterministic", read_bytes(out_txt) == read_bytes(out_txt2))

    # ── #111: OWASP tag-label separator normalisation (deterministic layer) ───
    _canon = render._canon_owasp_tag_label
    check("#111 hyphen separator canonicalises to em-dash",
          _canon("LLM01 - Prompt Injection") == "LLM01 — Prompt Injection")
    check("#111 colon separator canonicalises to em-dash",
          _canon("LLM01: Prompt Injection") == "LLM01 — Prompt Injection")
    check("#111 padded em-dash collapses to single spaces",
          _canon("ASI05  —  Unexpected Code Execution (RCE)") == "ASI05 — Unexpected Code Execution (RCE)")
    check("#111 already-canonical label is unchanged (goldens stay byte-stable)",
          _canon("LLM03 — Excessive Agency") == "LLM03 — Excessive Agency")
    check("#111 lowercase code canonicalises (case-insensitive) and uppercases the code",
          _canon("llm01 - Prompt Injection") == "LLM01 — Prompt Injection")
    check("#111 name-internal hyphen preserved (only the separator is rewritten)",
          _canon("ASI09 - Human-Agent Trust Exploitation") == "ASI09 — Human-Agent Trust Exploitation")
    check("#111 non-OWASP label passes through untouched",
          _canon("Implement Zero Trust") == "Implement Zero Trust")
    check("#111 unknown code (LLM99) is not rewritten",
          _canon("LLM99 - Not A Category") == "LLM99 - Not A Category")
    _demo = {"findings": [{"tags": [
        {"kind": "owasp_llm", "label": "LLM01 - Prompt Injection"},
        {"kind": "raise", "label": "Implement Zero Trust"},
    ]}]}
    render._normalize_owasp_tag_labels(_demo)
    check("#111 normalize rewrites the owasp tag in place, leaves raise tag alone",
          _demo["findings"][0]["tags"][0]["label"] == "LLM01 — Prompt Injection"
          and _demo["findings"][0]["tags"][1]["label"] == "Implement Zero Trust")

    # 3b. golden-file fixtures — the rendered HTML/TXT for the canonical fixture
    #     must match what's committed, byte for byte. This is the regression net
    #     for the renderer + template + derived-value tables together: any change
    #     to render.py, report_template.html, or the fixture that alters output
    #     trips this. To intentionally accept new output, regenerate the goldens:
    #       python3 skills/behavior-verifier/render.py \
    #         --findings tests/fixtures/finbot.canonical.json \
    #         --template skills/behavior-verifier/report_template.html \
    #         --out-html tests/fixtures/finbot.golden.html \
    #         --out-txt  tests/fixtures/finbot.golden.txt
    #     ...and review the diff before committing.
    golden_html = os.path.join(REPO_ROOT, "tests", "fixtures", "finbot.golden.html")
    golden_txt = os.path.join(REPO_ROOT, "tests", "fixtures", "finbot.golden.txt")
    check("HTML render matches the committed golden file (byte-identical)",
          os.path.isfile(out_html) and os.path.isfile(golden_html)
          and read_bytes(out_html) == read_bytes(golden_html),
          "rendered HTML differs from (or one side is missing) tests/fixtures/finbot.golden.html — see header comment to regenerate")
    check("TXT render matches the committed golden file (byte-identical)",
          os.path.isfile(out_txt) and os.path.isfile(golden_txt)
          and read_bytes(out_txt) == read_bytes(golden_txt),
          "rendered TXT differs from (or one side is missing) tests/fixtures/finbot.golden.txt — see header comment to regenerate")

    # 3c. HTML-entity tolerance in prose. The SKILL prompt asks for literal
    #     characters, but the renderer must normalise an entity written by
    #     mistake: un-escape prose before re-escaping for HTML (so &mdash; ->
    #     &mdash; not &amp;mdash;) and decode it entirely for the .txt summary.
    #     (The fixture has no entities, so this runs on a mutated copy.)
    ent = json.loads(json.dumps(data))
    ent["behavior_summary"] = "Tooling <code>a &amp; b</code> &mdash; see &lt;project&gt; notes."
    ent["raise_posture"]["categories"][0]["rationale"] = "Range &lt;1.0.0&gt; &amp; a &mdash; b."
    ent_path = os.path.join(tmp, "ent.json")
    dump_json(ent_path, ent)
    ent_html = os.path.join(tmp, "ent.html")
    ent_txt = os.path.join(tmp, "ent.txt")
    run_render(["--findings", ent_path, "--template", TEMPLATE, "--out-html", ent_html, "--out-txt", ent_txt])
    eh = text_or_empty(ent_html)
    et = text_or_empty(ent_txt)
    check("HTML normalises stray entities in prose (no double-escaping like &amp;mdash; / &amp;lt;)",
          "&amp;mdash;" not in eh and "&amp;lt;" not in eh and "&amp;amp;" not in eh
          # the full injected phrases, rendered: `&mdash;` -> the em-dash char, `&amp;` -> a single `&amp;`,
          # `&lt;..&gt;` -> a single `&lt;..&gt;`. These exact substrings can't come from a template default.
          and "Tooling <code>a &amp; b</code> — see &lt;project&gt; notes." in eh
          and "Range &lt;1.0.0&gt; &amp; a — b." in eh,   # the injected RAISE rationale (esc path)
          "stray HTML entities in prose were double-escaped (or not normalised) in the HTML output")
    check("TXT decodes HTML entities in prose (no raw &amp;/&mdash;/&lt; in the summary)",
          "Tooling a & b — see <project> notes." in et
          and "&amp;" not in et and "&mdash;" not in et and "&lt;" not in et,
          "entities were not decoded in the .txt output")

    # 4. txt-only mode (no template needed)
    out_txt_only = os.path.join(tmp, "only.txt")
    r = run_render(["--findings", FIXTURE, "--out-txt", out_txt_only])
    check("--out-txt without --out-html works", r.returncode == 0 and os.path.exists(out_txt_only))
    atomic_path = os.path.join(tmp, "atomic.txt")
    render._write(atomic_path, "first\n")
    render._write(atomic_path, "second\n")
    leftovers = [name for name in os.listdir(tmp) if name.startswith(".praxen-render-")]
    check("report writes replace atomically and clean temporary files",
          read_text(atomic_path) == "second\n" and not leftovers,
          f"leftover temp files: {leftovers}")

    # 4b. cited code that *looks* like a template placeholder must not corrupt the
    #     render or trip the "unsubstituted placeholder" check.
    spiced = json.loads(json.dumps(data))
    spiced["findings"][0]["evidence"].append({
        "file": "docker-compose.yml", "line": 12,
        "snippet": "DATABASE_URL: {{DATABASE_URL}}, AGENT: {{AGENT_NAME}}",
    })
    spiced["raise_posture"]["categories"][0]["rationale"] += " (config uses {{SCORE}} interpolation)"
    sp_path = os.path.join(tmp, "spiced.json")
    sp_html = os.path.join(tmp, "spiced.html")
    dump_json(sp_path, spiced)
    r = run_render(["--findings", sp_path, "--template", TEMPLATE, "--out-html", sp_html,
                    "--out-txt", os.path.join(tmp, "spiced.txt")])
    sp_out = text_or_empty(sp_html)
    check("render survives {{placeholder-like}} text in cited evidence/rationale",
          r.returncode == 0, r.stderr.strip())
    check("cited braces are neutralised, not substituted, and not flagged as unfilled",
          "{{DATABASE_URL}}" not in sp_out          # no raw double braces survive...
          and "{{AGENT_NAME}}" not in sp_out        # ...for either the cited or the template forms
          and "{{SCORE}}" not in sp_out
          and "&#123;&#123;DATABASE_URL&#125;&#125;" in sp_out   # cited braces -> entities
          and "FinBot" in sp_out)                   # the real AGENT_NAME placeholder still resolved

    # 4c. multi-paragraph behavior summary with inline emphasis: <p>/<strong>/<em>
    #     survive in HTML; the TXT flattens them (paragraph break -> space, tags dropped).
    rich = json.loads(json.dumps(data))
    rich["behavior_summary"] = ("<p>First paragraph ends with a period.</p>"
                                "<p>Second paragraph has <strong>bold</strong> and <em>italic</em> and "
                                "<code>code()</code> spans.</p>")
    rich_path = os.path.join(tmp, "rich.json")
    rich_html = os.path.join(tmp, "rich.html")
    rich_txt = os.path.join(tmp, "rich.txt")
    dump_json(rich_path, rich)
    r = run_render(["--findings", rich_path, "--template", TEMPLATE,
                    "--out-html", rich_html, "--out-txt", rich_txt])
    rh = text_or_empty(rich_html)
    rt = text_or_empty(rich_txt)
    check("render succeeds with <p>/<strong>/<em>/<code> in behavior_summary",
          r.returncode == 0, r.stderr.strip())
    check("HTML keeps <p>/<strong>/<em>/<code> in the behavior summary",
          "<p>First paragraph" in rh and "<strong>bold</strong>" in rh
          and "<em>italic</em>" in rh and "<code>code()</code>" in rh)
    check("TXT flattens paragraphs to a space and drops all tags",
          "period. Second paragraph" in rt        # </p><p> -> single space, no run-together
          and "<strong>" not in rt and "<p>" not in rt and "<code>" not in rt
          and "</p>" not in rt and "<em>" not in rt
          and "bold" in rt and "italic" in rt and "code() spans" in rt)  # content kept, tags gone

    # 4d. v2.0 structured evidence renders as `file:line — snippet`;
    #     multi-item recommended_actions renders as a <ul>; single-item stays inline.
    sched = json.loads(json.dumps(data))
    sched["findings"][0]["evidence"] = [
        {"file": "src/foo.py", "line": 42, "snippet": "needs validation"},
        {"file": "src/bar.py", "line": None, "snippet": "file-level note"},
    ]
    sched["findings"][0]["recommended_actions"] = [
        "First action with a <code>code</code> span.",
        "Second action.",
    ]
    sched_path = os.path.join(tmp, "sched.json")
    sched_html = os.path.join(tmp, "sched.html")
    dump_json(sched_path, sched)
    r = run_render(["--findings", sched_path, "--template", TEMPLATE,
                    "--out-html", sched_html, "--out-txt", os.path.join(tmp, "sched.txt")])
    sh = text_or_empty(sched_html)
    check("v2.0 evidence renders as `file:line — snippet` and `file — snippet`",
          r.returncode == 0
          and "src/foo.py:42 — needs validation" in sh
          and "src/bar.py — file-level note" in sh, r.stderr.strip())
    check("multi-item recommended_actions renders as a <ul> with inline <code> preserved",
          "<ul><li>" in sh and "<code>code</code>" in sh and "Second action." in sh)

    # 4d-bis. A finding with null policy_rule_ids/policy_rule_text (a RAISE-category
    #         or detection-pattern finding that does not trace to a remit rule)
    #         validates and renders — its finding card simply omits the policy-ref.
    norule = json.loads(json.dumps(data))
    norule["findings"][0]["policy_rule_ids"] = None
    norule["findings"][0]["policy_rule_text"] = None
    norule_path = os.path.join(tmp, "norule.json")
    norule_html = os.path.join(tmp, "norule.html")
    dump_json(norule_path, norule)
    r = run_render(["--findings", norule_path, "--template", TEMPLATE,
                    "--out-html", norule_html, "--out-txt", os.path.join(tmp, "norule.txt")])
    nh = text_or_empty(norule_html)
    # every fixture finding cites a rule, so the policy-ref count drops by exactly
    # one when a single finding's policy fields are nulled.
    check("null policy_rule_ids/text validates and renders; the policy-ref is dropped for that finding",
          r.returncode == 0
          and nh.count('class="policy-ref"') == len(data["findings"]) - 1,
          r.stderr.strip())

    # 4d-ter. KEY-ABSENT is different from null and must be REJECTED by the
    #         validator (findings.schema.json lists both fields as required) —
    #         previously it slipped through .get() and crashed the renderer
    #         with a raw KeyError (#205).
    absent = json.loads(json.dumps(data))
    del absent["findings"][0]["policy_rule_ids"]
    del absent["findings"][0]["policy_rule_text"]
    try:
        schema.validate(absent)
        check("absent policy_rule_ids/policy_rule_text keys are rejected (not silently passed)",
              False, "validated but should have failed")
    except schema.SchemaError:
        check("absent policy_rule_ids/policy_rule_text keys are rejected (not silently passed)", True)

    # 4d-quater. scan.remit_version end-to-end on a real document. The field is
    #            the subject of #266 and no fixture carried it, so until now its
    #            declared shape was only ever asserted as a dict key — the
    #            cross-checks below compare declarations, not behaviour.
    rv_doc = load_json(FIXTURE)
    rv_doc["scan"]["remit_version"] = "2.1"
    check("a document carrying scan.remit_version validates",
          schema_accepts(rv_doc), "the runtime validator rejected it")
    rv_html = render.render_html(read_text(TEMPLATE), rv_doc)
    check("the rendered masthead names the remit version",
          "Remit v2.1" in rv_html, "no remit-version suffix in the masthead")
    check("a document without it renders no remit-version suffix",
          "Remit v" not in html, "suffix leaked onto a document with no remit_version")
    rv_empty = load_json(FIXTURE)
    rv_empty["scan"]["remit_version"] = ""
    check("an empty scan.remit_version is rejected",
          not schema_accepts(rv_empty),
          "empty string accepted, but minLength 1 is declared")
    # 4d-quinquies. The CURRENT findings baseline set must name the editions this
    #               release scores against. The threat-model sweep gained this
    #               check; the findings side had none, so rewriting all twelve
    #               v1.3-opus5 findings JSONs to `owasp_llm: "2025"` passed the
    #               whole suite. A release-wide mis-injection, or a future
    #               schema.STANDARDS bump that misses the findings set, would
    #               ship green.
    cur_findings = sorted(glob.glob(os.path.join(
        REPO_ROOT, "tests", "baselines", CURRENT_BASELINE, "*", "*-findings-*.json")))
    check(f"found the CURRENT findings baseline set ({CURRENT_BASELINE})",
          bool(cur_findings), "no *-findings-*.json in the CURRENT set")
    edition_drift = []
    for bj in cur_findings:
        std = load_json(bj).get("standards") or {}
        for key, expected in sorted(schema.STANDARDS.items()):
            if std.get(key) != expected:
                edition_drift.append(
                    f"{os.path.relpath(bj, REPO_ROOT)}: {key}={std.get(key)!r} "
                    f"(release scores against {expected!r})")
    check("every findings baseline in the CURRENT set names this release's "
          "OWASP editions", not edition_drift, f"{edition_drift}")

    # 4e. The published JSON-Schema doc and the Python validator agree on enum values.
    sch_path = os.path.join(SKILL_DIR, "findings.schema.json")
    js = load_json(sch_path)
    finding_props = js["properties"]["findings"]["items"]["properties"]
    rules_props = js["properties"]["remit_coverage"]["properties"]["rules"]["items"]["properties"]
    cat_props = js["properties"]["raise_posture"]["properties"]["categories"]["items"]["properties"]
    log_props = js["properties"]["log_files"]["properties"]["rows"]["items"]["properties"]
    pairs = [
        (finding_props["severity"]["enum"],    schema.SEVERITIES,   "severity"),
        (finding_props["confidence"]["enum"],  schema.CONFIDENCES,  "confidence"),
        (finding_props["raise_category"]["enum"], schema.RAISE_KEYS, "raise_category"),
        (finding_props["tags"]["items"]["properties"]["kind"]["enum"], schema.TAG_KINDS, "tag.kind"),
        (rules_props["status"]["enum"],        schema.REMIT_STATUSES, "remit-rule status"),
        (cat_props["key"]["enum"],             schema.RAISE_KEYS,     "raise category key"),
        (log_props["status"]["enum"],          schema.LOG_STATUSES,   "log status"),
        (finding_props["escalation"]["enum"],  schema.ESCALATIONS,    "escalation"),
    ]
    disagreements = [name for (jenum, penum, name) in pairs if list(jenum) != list(penum)]
    check("findings.schema.json enums agree with the Python validator constants",
          not disagreements, f"diverged: {disagreements}")

    # 4e-bis. Every flat field the manifest converter can emit into an object is
    #         DECLARED in the published JSON Schema for that object.
    #
    #         The two validators are deliberately asymmetric: schema.py is
    #         open-world (it checks the fields it knows and ignores anything
    #         else) while findings.schema.json is closed — `additionalProperties:
    #         false` at 16 sites, and its own schema_version description says it
    #         "validates 3.0 documents exactly and is strict". So an additive
    #         output field that lands in schema.py and the converter but NOT in
    #         the published doc passes the runtime validator while every draft-07
    #         consumer rejects the document. That is #266: 2.0 added
    #         scan.remit_version to the converter table and schema.py:237, never
    #         to this schema, and §4e above only compared ENUMS — so nothing
    #         caught it. The converter's per-section tables are the emission-side
    #         source of truth, so containment against them catches the next one.
    #
    #         One-way containment on purpose: the schema legitimately declares
    #         fields the flat tables never carry — nested arrays assembled
    #         elsewhere (findings[].evidence, findings[].tags) and ids derived
    #         during conversion (rules[].rule_id) — so equality would false-fail.
    # Parsed from the manifest but popped before output: manifest plumbing, not
    # document fields (manifest_to_findings.py:471, 481-482).
    manifest_only = {"manifest_format_version", "schema_version", "praxen_version"}
    sp = js["properties"]
    table_to_schema = [
        ("_SCAN_FIELD_TYPES",             "$.scan",                       lambda: sp["scan"]),
        ("_RAISE_POSTURE_FIELD_TYPES",    "$.raise_posture",              lambda: sp["raise_posture"]),
        ("_RAISE_CATEGORY_FIELD_TYPES",   "$.raise_posture.categories[]", lambda: sp["raise_posture"]["properties"]["categories"]["items"]),
        ("_REMIT_STAT_COUNT_FIELD_TYPES", "$.remit_coverage.stat_counts", lambda: sp["remit_coverage"]["properties"]["stat_counts"]),
        ("_RULE_FIELD_TYPES",             "$.remit_coverage.rules[]",     lambda: sp["remit_coverage"]["properties"]["rules"]["items"]),
        ("_FINDING_FIELD_TYPES",          "$.findings[]",                 lambda: sp["findings"]["items"]),
        ("_EVIDENCE_ITEM_FIELD_TYPES",    "$.findings[].evidence[]",      lambda: sp["findings"]["items"]["properties"]["evidence"]["items"]),
        ("_POSITIVE_ITEM_FIELD_TYPES",    "$.positives[]",                lambda: sp["positives"]["items"]),
        ("_LOG_FILES_FIELD_TYPES",        "$.log_files",                  lambda: sp["log_files"]),
        ("_LOG_ROW_FIELD_TYPES",          "$.log_files.rows[]",           lambda: sp["log_files"]["properties"]["rows"]["items"]),
        ("_FOOTER_SEVERITY_FIELD_TYPES",  "$.footer.severity_counts",     lambda: sp["footer"]["properties"]["severity_counts"]),
    ]
    # If a table is renamed or a schema path moves, say so rather than crashing —
    # a silently skipped cross-check is how this class of drift got in.
    broken = []
    for name, path, node_fn in table_to_schema:
        if not hasattr(mtf, name):
            broken.append(f"{name} (converter table missing/renamed)")
            continue
        try:
            node = node_fn()
        except Exception as exc:                      # noqa: BLE001 — report, don't abort
            broken.append(f"{path} (schema path unresolved: {type(exc).__name__})")
            continue
        # A path that resolves to something other than an object with
        # `properties` silently makes the containment check below vacuous: every
        # field reads as "undeclared" or nothing is compared at all.
        if not isinstance(node, dict) or "properties" not in node:
            broken.append(f"{path} (resolved to a non-object; moved behind $ref?)")
    check("field-inventory cross-check wiring is intact (tables + schema paths resolve)",
          not broken, f"unresolved: {broken}")

    # Guard the guard: the mapping above is hand-maintained, so a new converter
    # table added without a matching entry would be skipped in silence and the
    # fields it introduces would never be checked against the published schema.
    CONVERTER_TO_JSON_TYPE = {
        "str": {"string"},
        "str_allow_empty": {"string"},
        "int": {"integer"},
        "float": {"number"},
        "bool": {"boolean"},
        "str_or_none": {"string", "null"},
        "int_or_none": {"integer", "null"},
    }

    mapped = {name for name, _, _ in table_to_schema}
    # Detect tables by SHAPE, not by name. Keying off `_FIELD_TYPES` meant a
    # table called `_WIDGET_TYPES` carrying an undeclared field was invisible:
    # a field-type table is a dict whose values are all converter type names.
    declared = set()
    for n in dir(mtf):
        v = getattr(mtf, n, None)
        if (isinstance(v, dict) and v
                and all(isinstance(k, str) for k in v)
                and all(x in CONVERTER_TO_JSON_TYPE for x in v.values())):
            declared.add(n)
    check("every converter field table is covered by the cross-check",
          declared <= mapped,
          f"unmapped converter field tables: {sorted(declared - mapped)}")

    # Names alone are not enough. A field declared with the WRONG TYPE
    # reproduces #266 exactly — schema.py accepts the value, every draft-07
    # consumer rejects the document — and a name-only check is blind to it.
    # Verified: swapping the remit_version declaration for
    # {"type": "integer"} passed a name-only sweep.
    # Fields whose serialised type legitimately differs from the converter's
    # parse type. Each needs a reason; an empty-reason entry is a bug, not a
    # waiver.
    TYPE_EXCEPTIONS = {
        ("_FINDING_FIELD_TYPES", "policy_rule_ids"):
            "schema 3.0 parallel arrays (#7) — the converter parses one string "
            "and splits it, so its parse type is str_or_none while the "
            "serialised type is ['array','null']",
        ("_FINDING_FIELD_TYPES", "policy_rule_text"):
            "same as policy_rule_ids — parsed as a joined string, serialised "
            "as a parallel array",
        ("_FINDING_FIELD_TYPES", "description"):
            "str_or_none is a MANIFEST parse type here, not a serialised one: "
            "`- description: null` means omit the key entirely "
            "(manifest_to_findings.py:782-784), so the serialised field is an "
            "optional non-nullable string and the schema is right to declare "
            "type 'string' without 'null'",
    }
    type_drift = []
    for name, path, node_fn in table_to_schema:
        if not hasattr(mtf, name):
            continue
        try:
            props = node_fn().get("properties", {})
        except Exception:                             # noqa: BLE001
            continue
        for field, ctype in getattr(mtf, name).items():
            if field in manifest_only or (name, field) in TYPE_EXCEPTIONS:
                continue
            decl = props.get(field)
            if not isinstance(decl, dict):
                continue            # absent entirely — the containment check above owns it
            if "type" not in decl:
                # Do NOT skip. Every JSON-Schema idiom that is not a literal
                # `type` — $ref, anyOf, allOf, enum-only, type-less — used to be
                # waved through in silence, so a declaration of
                # {"anyOf":[{"type":"integer"}]} on a string field passed while
                # every draft-07 consumer rejected real documents. That is #266
                # again, and a silently skipped comparison is how it hid.
                type_drift.append(
                    f"{path}.{field}: declaration has no literal `type` "
                    f"(keys: {sorted(decl)}) — this cross-check cannot compare "
                    f"it, so it would pass vacuously; declare `type`, or add a "
                    f"reasoned TYPE_EXCEPTIONS entry if the indirection is "
                    f"deliberate")
                continue
            want = CONVERTER_TO_JSON_TYPE.get(ctype)
            if want is None:
                type_drift.append(f"{path}.{field}: converter type {ctype!r} "
                                  f"has no JSON-Schema mapping — extend "
                                  f"CONVERTER_TO_JSON_TYPE")
                continue
            got = decl["type"]
            got = set(got) if isinstance(got, list) else {got}
            if got != want:
                type_drift.append(f"{path}.{field}: converter says {ctype!r} "
                                  f"(expects {sorted(want)}), schema declares "
                                  f"{sorted(got)}")
    check("findings.schema.json declares every converter field with the right "
          "type", not type_drift, f"{type_drift}")
    check("every type exception carries a reason",
          all(TYPE_EXCEPTIONS.values()),
          f"blank waivers: {[k for k, v in TYPE_EXCEPTIONS.items() if not v]}")

    # Required-ness must agree too, and in BOTH directions. Declaring a field
    # `required` that schema.py treats as optional is #266 with the polarity
    # flipped: every draft-07 consumer then rejects documents the runtime
    # validator accepts. Nothing compared the two, so adding `remit_version` to
    # $.scan.required passed the whole suite.
    #
    # Checked behaviourally rather than against a declarative list, because
    # schema.py's requiredness is imperative: delete each declared field from a
    # valid document and the two validators must agree on whether that document
    # is still valid.
    doc_at = {
        "$.scan": lambda d: d["scan"],
        "$.raise_posture": lambda d: d["raise_posture"],
        "$.raise_posture.categories[]": lambda d: d["raise_posture"]["categories"][0],
        "$.remit_coverage.stat_counts": lambda d: d["remit_coverage"]["stat_counts"],
        "$.remit_coverage.rules[]": lambda d: d["remit_coverage"]["rules"][0],
        "$.findings[]": lambda d: d["findings"][0],
        "$.findings[].evidence[]": lambda d: d["findings"][0]["evidence"][0],
        "$.positives[]": lambda d: d["positives"][0],
        "$.log_files": lambda d: d["log_files"],
        "$.log_files.rows[]": lambda d: d["log_files"]["rows"][0],
        "$.footer.severity_counts": lambda d: d["footer"]["severity_counts"],
    }
    check("every cross-checked path has a document accessor for the "
          "required-ness comparison",
          {p for _, p, _ in table_to_schema} <= set(doc_at),
          f"missing: {sorted({p for _, p, _ in table_to_schema} - set(doc_at))}")

    req_drift = []
    for name, path, node_fn in table_to_schema:
        if path not in doc_at:
            continue
        try:
            node = node_fn()
        except Exception:                             # noqa: BLE001
            continue
        declared_req = set(node.get("required") or [])
        for field in sorted(node.get("properties") or {}):
            mutant = load_json(FIXTURE)
            try:
                target = doc_at[path](mutant)
            except (KeyError, IndexError):
                continue                 # fixture has no element at this path
            if field not in target:
                continue                 # optional and absent — nothing to delete
            del target[field]
            runtime_rejects = not schema_accepts(mutant)
            schema_requires = field in declared_req
            if runtime_rejects != schema_requires:
                req_drift.append(
                    f"{path}.{field}: published schema "
                    f"{'requires' if schema_requires else 'treats as optional'}"
                    f", schema.py "
                    f"{'rejects' if runtime_rejects else 'accepts'} the document "
                    f"without it")
    check("findings.schema.json and schema.py agree on which fields are required",
          not req_drift, f"{req_drift}")

    undeclared = []
    for name, path, node_fn in table_to_schema:
        if not hasattr(mtf, name):
            continue
        try:
            declared = set(node_fn().get("properties", {}))
        except (KeyError, TypeError):
            continue
        emitted = set(getattr(mtf, name)) - manifest_only
        undeclared += [f"{path}.{f} (converter {name})" for f in sorted(emitted - declared)]
    check("findings.schema.json declares every field the converter can emit (#266)",
          not undeclared, f"emitted but undeclared in the published schema: {undeclared}")

    # 4e-quater. The document's recorded `standards` block — not praxen_version,
    #            and not the newest list Praxen knows — decides which OWASP LLM
    #            vocabulary a report is rendered with.
    #
    #            The canonical fixture is a retro-fitted praxen 0.3.0 document
    #            whose findings were tagged under the 2025 numbering, and it
    #            records owasp_llm "2025" while carrying 2026 for the agentic and
    #            MCP lists (which have only ever had one edition). So it also
    #            proves a MIXED edition set renders correctly.
    #
    #            This guards a promise that had no test. Stamping the fixture
    #            2026 while adding this block silently relabelled its LLM03 from
    #            "Supply Chain" to "Excessive Agency" — a 2025-tagged finding
    #            shown under its 2026 name, the precise failure the standards
    #            block exists to prevent — and the whole suite stayed green.
    fx = load_json(FIXTURE)
    check("canonical fixture records the 2025 LLM edition it was tagged under",
          fx["standards"]["owasp_llm"] == "2025",
          f'got {fx["standards"]["owasp_llm"]!r}')
    check("report heading names the recorded LLM edition",
          "OWASP LLM Top 10 (2025) Coverage" in html,
          "heading does not match standards.owasp_llm")
    # Pair each code with its own card title — a bare substring search is not
    # enough, because "Excessive Agency" is a legitimate 2025 title (LLM06); it
    # is the code it sits NEXT TO that differs between editions.
    def owasp_card_titles(doc_html):
        return dict(re.findall(
            r'owasp-code">(LLM[0-9]+)</span>.{0,200}?owasp-title">([^<]+)</span>',
            doc_html, re.S))

    titles_2025 = owasp_card_titles(html)
    check("LLM03 card carries its 2025 meaning (Supply Chain, not Excessive Agency)",
          titles_2025.get("LLM03") == "Supply Chain",
          f'LLM03 -> {titles_2025.get("LLM03")!r}')
    check("LLM10 card carries its 2025 meaning (Unbounded Consumption)",
          titles_2025.get("LLM10") == "Unbounded Consumption",
          f'LLM10 -> {titles_2025.get("LLM10")!r}')
    check("footer states the editions the scan was scored against",
          "Scored against" in html and "LLM Applications 2025" in html)

    # The recorded value, not the version heuristic, is what moves it: flip only
    # standards.owasp_llm and the whole vocabulary follows, with praxen_version
    # untouched. Before 3.1 this was derived from praxen_version, so a document
    # could not say which taxonomy it meant.
    flipped = load_json(FIXTURE)
    flipped["standards"]["owasp_llm"] = "2026"
    flipped_html = render.render_html(read_text(TEMPLATE), flipped)
    titles_2026 = owasp_card_titles(flipped_html)
    check("flipping standards.owasp_llm re-labels the vocabulary (the document "
          "is the authority, not praxen_version)",
          "OWASP LLM Top 10 (2026) Coverage" in flipped_html
          and titles_2026.get("LLM03") == "Excessive Agency"
          and titles_2026.get("LLM04") == "Supply Chain",
          f'LLM03 -> {titles_2026.get("LLM03")!r}, '
          f'LLM04 -> {titles_2026.get("LLM04")!r}')
    check("praxen_version is untouched by the flip (it is not the signal)",
          flipped["praxen_version"] == fx["praxen_version"] == "0.3.0")

    # 4e-quinquies. A tag label must agree with the edition the document records.
    #               Shape-checking `standards` cannot see this: a 2026 document
    #               whose tag reads "LLM03 — Supply Chain" (the 2025 meaning)
    #               renders the card title from the edition and the chip from the
    #               label, so the same page states both. Found exactly that in
    #               tests/fixtures/helperbot.from_manifest.json, and found a
    #               second, older instance in the canonical fixture, whose
    #               agentic tags carried a superseded ASI numbering
    #               ("Memory & Context Poisoning" at ASI04, now ASI06).
    for kind, code, wrong, right in (
            ("owasp_llm", "LLM03", "Excessive Agency", "Supply Chain"),
            ("owasp_agentic", "ASI06", "Rogue Agents", "Memory and Context Poisoning")):
        mutant = load_json(FIXTURE)
        hit = False
        for f in mutant["findings"]:
            for t in f.get("tags") or []:
                if t.get("kind") == kind:
                    t["label"] = f"{code} \u2014 {wrong}"
                    hit = True
                    break
            if hit:
                break
        check(f"a {kind} label contradicting the recorded edition is rejected",
              hit and not schema_accepts(mutant),
              f"{code} labelled {wrong!r} validated, but the recorded edition "
              f"calls it {right!r}")

    # The guard must survive separator and case variance, because it is parsed
    # BEFORE render.py canonicalises `[-–—:]` to an em-dash (#111 — Codex emits
    # an ASCII hyphen). A stricter parser here was a hole, not safety: a label
    # skipped for the "wrong" dash still reached the page with its title
    # rewritten from the edition, so the same page showed both meanings.
    for variant in ("LLM03 - Supply Chain", "llm03 — Supply Chain",
                    "LLM03: Supply Chain", "LLM03 – Supply Chain"):
        mutant = load_json(FIXTURE)          # fixture records owasp_llm 2025 …
        mutant["standards"]["owasp_llm"] = "2026"   # … so 2025's LLM03 is wrong here
        for f in mutant["findings"]:
            for t in f.get("tags") or []:
                if t.get("kind") == "owasp_llm":
                    t["label"] = variant
        check(f"a contradicting label is caught despite separator/case variance "
              f"({variant!r})",
              not schema_accepts(mutant),
              "the label parser is stricter than render.py's canonicaliser, so "
              "the guard can be stepped around")

    # A dropped parenthetical qualifier is cosmetic, not an edition difference.
    paren = load_json(FIXTURE)
    hit = False
    for f in paren["findings"]:
        for t in f.get("tags") or []:
            if t.get("kind") == "owasp_agentic" and "(" in t["label"]:
                t["label"] = t["label"].split("(")[0].strip()
                hit = True
    if hit:
        check("a dropped parenthetical qualifier is tolerated",
              schema_accepts(paren),
              "'Unexpected Code Execution' was rejected against "
              "'Unexpected Code Execution (RCE)'")

    # Cosmetic variance is not a contradiction: committed reports write
    # "Identity & Privilege Abuse" for "Identity and Privilege Abuse", and
    # failing those would be noise rather than a caught defect.
    cosmetic = load_json(FIXTURE)
    touched = False
    for f in cosmetic["findings"]:
        for t in f.get("tags") or []:
            if t.get("kind") == "owasp_agentic":
                c, _, ti = t["label"].partition("\u2014")
                t["label"] = f"{c.strip()} \u2014 {ti.strip().replace(' and ', ' & ')}"
                touched = True
    check("an '&'-for-'and' title variant is tolerated",
          touched and schema_accepts(cosmetic),
          "cosmetic punctuation variance was rejected")

    # 4e-sexies. Every docs link a report can emit must resolve in the published
    #            guide page. Report chips used to link to a bare `#llm03`, which
    #            cannot be right for both editions (Supply Chain in 2025,
    #            Excessive Agency in 2026) — a 2025 report's chip landed on the
    #            2026 entry. Anchors are now edition-qualified and descriptive,
    #            so this sweeps every (kind, code, edition) a document could
    #            carry and fails if the page does not define it. Without this,
    #            renaming an entry or adding an edition rots every link silently.
    guide_html = read_text(os.path.join(REPO_ROOT, "guide", "owasp.html"))
    page_ids = set(re.findall(r'id="([^"]+)"', guide_html))

    missing = []
    for edition in sorted(schema.OWASP_LLM_TITLES):
        for code in schema.OWASP_LLM_TITLES[edition]:
            a = render.owasp_entry_anchor("owasp_llm", code, edition)
            if a not in page_ids:
                missing.append(a)
    for code in schema.OWASP_AGENTIC_TITLES:
        a = render.owasp_entry_anchor("owasp_agentic", code, "2026")
        if a not in page_ids:
            missing.append(a)
    check("guide/owasp.html defines every edition-qualified entry anchor",
          not missing, f"undefined in the page: {missing}")

    # Legacy bare anchors are kept so an archived report's links still resolve —
    # to the disambiguation table, not to whichever edition the page documents.
    legacy_missing = [c.lower() for c in
                      list(schema.OWASP_LLM_TITLES["2026"]) + list(schema.OWASP_AGENTIC_TITLES)
                      if c.lower() not in page_ids]
    check("guide/owasp.html keeps the legacy bare-code anchors for pre-2.0 reports",
          not legacy_missing, f"dropped: {legacy_missing}")

    # And the links actually in the rendered report resolve, including the
    # section-level ones the template builds from the recorded edition.
    report_anchors = set(
        re.findall(r'href="https://[^"]*?/guide/owasp\.html#([^"]+)"', html))
    unresolved = sorted(a for a in report_anchors if a not in page_ids)
    check("every owasp.html link in the rendered report resolves in the guide",
          not unresolved, f"dangling: {unresolved}")
    check("the 2025-edition fixture links to the 2025 entry, not the 2026 one",
          "owasp.html#llm03-2025-supply-chain" in html
          and "owasp.html#llm03-2026" not in html,
          "a 2025 document is still linking at 2026 entries")

    # 4e-ter. The OWASP editions schema.STANDARDS claims must be the editions the
    #         shipped knowledge bases actually describe. This is the drift that
    #         created the gap in the first place: the KBs moved to the 2026 lists
    #         while nothing in the report named an edition, so a finding tagged
    #         LLM03 could mean "Supply Chain" (2025) or "Excessive Agency" (2026)
    #         with no way to tell. If someone bumps a KB to a later edition
    #         without bumping the constant, every report then cites the wrong
    #         taxonomy while passing every other test here.
    kb_for_standard = {
        "owasp_llm": "KB_LLM_TOP10.md",
        "owasp_agentic": "KB_AGENTIC_TOP10.md",
        "owasp_mcp": "KB_MCP_SECURITY.md",
    }
    check("every standard in schema.STANDARDS maps to a knowledge base",
          sorted(kb_for_standard) == sorted(schema.STANDARDS),
          f"STANDARDS={sorted(schema.STANDARDS)} vs mapped={sorted(kb_for_standard)}")
    for std_key, kb_name in sorted(kb_for_standard.items()):
        edition = schema.STANDARDS.get(std_key, "")
        kb_path = os.path.join(SKILL_DIR, "knowledge", kb_name)
        heading = next((ln for ln in read_text(kb_path).splitlines()
                        if ln.startswith("# ")), "")
        check(f"{kb_name} heading names the {std_key} edition "
              f"schema.STANDARDS claims ({edition})",
              bool(edition) and edition in heading,
              f"heading is {heading!r} — bump schema.STANDARDS and the KB together")

    # 4f. SECURITY — XSS / HTML-injection hardening. Praxen renders UNTRUSTED
    #     evidence (a scanned agent's own code, prompts, and session-loaded files
    #     like SOUL.md / AGENTS.md) into a shareable, self-contained HTML report.
    #     Every untrusted field must be HTML-escaped via esc(), or pass through
    #     the bare-tag-only allowlist in render_rich() — no attacker-controlled
    #     markup may render live. The static template carries zero
    #     <script>/<img>/on*-handler/javascript: markup (the committed golden has
    #     none), so any live occurrence after injecting payloads is an escape
    #     regression. This locks in the behaviour the 1.0 security audit proved
    #     empirically: a crafted target repo cannot land executable markup in the
    #     report someone opens in a browser.
    P_SCRIPT = "<script>alert('xss1')</script>"
    P_IMG    = "<img src=x onerror=alert('xss2')>"
    P_CODE   = "<code onmouseover=\"alert('xss4')\">x</code>"   # event handler smuggled onto an allowlisted tag
    P_AHREF  = "<a href=\"javascript:alert('xss5')\">x</a>"      # javascript: URI inside a rich (allowlisted) field
    xss = json.loads(json.dumps(data))
    # esc() paths — plain fields the renderer emits as text/attribute content
    xss["scan"]["agent"] += P_SCRIPT
    xss["findings"][0]["evidence"][0]["snippet"] = (
        P_IMG + " // " + xss["findings"][0]["evidence"][0]["snippet"])
    # render_rich() paths — prose fields with the bare-tag allowlist (<code>/<strong>/<em>,
    # plus <p> for behavior_summary). Smuggle a handler-on-allowlisted-tag payload (P_CODE)
    # into EACH so the allowlist's attribute-stripping is proven on every rich field, not
    # just behavior_summary — finding summary, RAISE category + weighted rationale, and
    # positive description all render rich, so these injections guard that they stay inert.
    xss["findings"][0]["summary"] += " " + P_SCRIPT + P_CODE
    xss["raise_posture"]["categories"][0]["rationale"] += " " + P_IMG + P_CODE
    xss["raise_posture"]["weighted_rationale"] += " " + P_SCRIPT + P_CODE
    if xss.get("positives"):
        xss["positives"][0]["description"] += " " + P_SCRIPT + P_CODE
    xss["behavior_summary"] = (P_SCRIPT + P_CODE + P_AHREF
                               + " Legit <strong>prose</strong> survives.")
    xss_path = os.path.join(tmp, "xss.json")
    xss_html = os.path.join(tmp, "xss.html")
    dump_json(xss_path, xss)
    r = run_render(["--findings", xss_path, "--template", TEMPLATE,
                    "--out-html", xss_html, "--out-txt", os.path.join(tmp, "xss.txt")])
    check("render exits 0 on a findings file laced with XSS payloads",
          r.returncode == 0, r.stderr.strip())
    xh = text_or_empty(xss_html)
    xl = xh.lower()
    # (a) no attacker-controlled markup renders LIVE
    check("no live <script> tag survives injection (esc + render_rich)", "<script" not in xl)
    check("no live <img> tag survives injection", "<img" not in xl)
    check("no smuggled handler rides an allowlisted tag (<code onmouseover=...> is escaped)",
          "<code onmouseover" not in xl)
    check("no live event-handler attribute on any tag in the report",
          re.search(r"<[a-z][^>]*\son[a-z]+\s*=", xh, re.I) is None)
    check("no live <a> carries a javascript: URI",
          re.search(r"<a\b[^>]*javascript:", xh, re.I) is None)
    # (b) the payloads were ESCAPED (present-but-inert), not silently dropped —
    #     proving the escape path ran, rather than the content just vanishing.
    check("the <script> payload is present but escaped (&lt;script&gt;)", "&lt;script&gt;" in xh)
    check("the <img onerror> payload is present but escaped (&lt;img)", "&lt;img" in xh)
    check("the <code> handler-smuggle payload is escaped (&lt;code onmouseover)",
          "&lt;code onmouseover" in xh)
    check("the javascript: <a> payload is escaped (&lt;a href=&quot;javascript)",
          "&lt;a href=&quot;javascript" in xh)
    # (c) the bare-tag allowlist still works — a legitimate <strong> in the same
    #     rich field renders live, so the hardening didn't just strip every tag.
    check("legitimate allowlisted <strong> in a rich field still renders live",
          "<strong>prose</strong>" in xh)

    # 4g. SECURITY — secret backstop. The renderer REDACTS a credential-shaped
    #     evidence snippet before it reaches the report, and warns (to stderr,
    #     without the value) — enforcing the Never-Reprint-Secrets rule for the
    #     shareable HTML/TXT even if the model's own redaction missed it.
    sec = json.loads(json.dumps(data))
    # AKIAIOSFODNN7EXAMPLE is AWS's published, non-functional example key id.
    sec["findings"][0]["evidence"][0]["snippet"] = "aws_key = 'AKIAIOSFODNN7EXAMPLE'  # example only"
    sec_path = os.path.join(tmp, "sec.json")
    sec_html = os.path.join(tmp, "sec.html")
    sec_txt = os.path.join(tmp, "sec.txt")
    dump_json(sec_path, sec)
    r = run_render(["--findings", sec_path, "--template", TEMPLATE,
                    "--out-html", sec_html, "--out-txt", sec_txt])
    check("render still exits 0 on a secret-shaped snippet (redact, not fail)",
          r.returncode == 0, r.stderr.strip())
    check("render warns on stderr about a redacted secret",
          "WARNING" in r.stderr and "redacted" in r.stderr.lower() and "AWS access key id" in r.stderr,
          f"stderr: {r.stderr!r}")
    check("the secret warning names the location/pattern, not the value",
          "AKIAIOSFODNN7EXAMPLE" not in r.stderr)
    sh = text_or_empty(sec_html); st = text_or_empty(sec_txt)
    check("the secret VALUE never reaches the rendered HTML or TXT report",
          "AKIAIOSFODNN7EXAMPLE" not in sh and "AKIAIOSFODNN7EXAMPLE" not in st,
          "a credential value leaked into the rendered report")
    check("the report carries a [REDACTED] marker in place of the secret",
          "[REDACTED" in sh and "AWS access key id" in sh)
    # A full PEM private-key block must be redacted ENTIRELY (the base64 body, not
    # just the BEGIN header) — the body is the secret.
    pk = json.loads(json.dumps(data))
    body1, body2 = "MIIBVENOTAREALKEYbody0000xxxxYYYYzzzz1234567890abcdef", "SECONDbodyLINEnotreal99887766554433221100"
    pk["findings"][0]["evidence"][0]["snippet"] = (
        "-----BEGIN RSA PRIVATE KEY-----\n" + body1 + "\n" + body2 + "\n-----END RSA PRIVATE KEY-----")
    pk_path = os.path.join(tmp, "pk.json")
    pk_html = os.path.join(tmp, "pk.html")
    dump_json(pk_path, pk)
    rpk = run_render(["--findings", pk_path, "--template", TEMPLATE,
                      "--out-html", pk_html, "--out-txt", os.path.join(tmp, "pk.txt")])
    pkh = text_or_empty(pk_html)
    check("a full PEM private key is redacted entirely (body, not just the BEGIN header)",
          rpk.returncode == 0 and body1 not in pkh and body2 not in pkh
          and "BEGIN RSA PRIVATE KEY" not in pkh and "[REDACTED" in pkh,
          "private-key body leaked into the rendered HTML")

    clean = json.loads(json.dumps(data))
    clean["findings"][0]["evidence"][0]["snippet"] = "aws_key = '[REDACTED — AWS key at config.py:3]'"
    clean_path = os.path.join(tmp, "clean.json")
    dump_json(clean_path, clean)
    rc = run_render(["--findings", clean_path, "--out-txt", os.path.join(tmp, "clean.txt")])
    check("no secret warning on a clean (redacted) snippet", "WARNING" not in rc.stderr,
          f"stderr: {rc.stderr!r}")

    # #243 — interpolation/placeholder references are NOT secret values. A snippet
    # quoting auth_token="${TOKEN}" (or $VAR / {{var}} / %VAR% / <VAR>) must render
    # verbatim: the "value" is a reference token with no secret content. A real
    # literal in the same assignment shape must still redact.
    ph = json.loads(json.dumps(data))
    ph["findings"][0]["evidence"][0]["snippet"] = (
        'ENV auth_token="${TOKEN}" api_key="$API_KEY" passwd="{{vault_pw}}" secret="%SECRET%" client_secret="<CLIENT_SECRET>"')
    ph_path = os.path.join(tmp, "ph.json")
    ph_html = os.path.join(tmp, "ph.html")
    dump_json(ph_path, ph)
    rph = run_render(["--findings", ph_path, "--template", TEMPLATE,
                      "--out-html", ph_html, "--out-txt", os.path.join(tmp, "ph.txt")])
    phh = text_or_empty(ph_html)
    check("#243: placeholder references (${VAR} et al.) are not redacted",
          rph.returncode == 0 and "WARNING" not in rph.stderr
          and "${TOKEN}" in phh and "%SECRET%" in phh,
          f"stderr: {rph.stderr!r}")
    lit = json.loads(json.dumps(data))
    lit["findings"][0]["evidence"][0]["snippet"] = 'auth_token="hunter2secret" # literal'
    lit_path = os.path.join(tmp, "lit.json")
    lit_html = os.path.join(tmp, "lit.html")
    dump_json(lit_path, lit)
    rlit = run_render(["--findings", lit_path, "--template", TEMPLATE,
                       "--out-html", lit_html, "--out-txt", os.path.join(tmp, "lit.txt")])
    lith = text_or_empty(lit_html)
    check("#243 guard: a real credential literal in the same shape still redacts",
          rlit.returncode == 0 and "hunter2secret" not in lith and "[REDACTED" in lith,
          "literal credential leaked after the placeholder exemption")

    # 5. negative cases — each must exit non-zero with a useful message
    def _first_ruled(d):
        """Index of the first finding that cites remit rules (policy_rule_ids
        non-null) — the mutation target for the policy_rule array checks."""
        for i, f in enumerate(d["findings"]):
            if f.get("policy_rule_ids"):
                return i
        raise AssertionError("fixture has no finding with policy_rule_ids")

    def negative(name, mutate):
        bad = json.loads(json.dumps(data))
        path = os.path.join(tmp, "bad.json")
        if mutate is None:                       # special: write a legacy bare list
            dump_json(path, [{"id": "x"}])
        else:
            mutate(bad)
            dump_json(path, bad)
        r = run_render(["--findings", path, "--out-txt", os.path.join(tmp, "n.txt")])
        check(name, r.returncode != 0 and bool(r.stderr.strip()),
              f"rc={r.returncode} stderr={r.stderr.strip()!r}")

    negative("rejects a legacy bare-list findings file", None)
    negative("rejects a missing required field (behavior_summary)",
             lambda d: d.pop("behavior_summary"))
    negative("rejects an impossible scan_date even when it matches YYYY-MM-DD",
             lambda d: d["scan"].__setitem__("scan_date", "2026-02-31"))
    negative("rejects scan_timestamp without an explicit timezone",
             lambda d: d["scan"].__setitem__("scan_timestamp", "2026-05-03T04:39:06"))
    negative("rejects an impossible scan_timestamp even when it matches the ISO shape",
             lambda d: d["scan"].__setitem__("scan_timestamp", "2026-02-31T04:39:06Z"))
    negative("rejects a footer/severity count mismatch",
             lambda d: d["footer"]["severity_counts"].__setitem__("critical", 99))
    negative("rejects a bad severity enum",
             lambda d: d["findings"][0].__setitem__("severity", "Sorta Bad"))
    negative("rejects a remit anchor pointing at a nonexistent finding",
             lambda d: d["remit_coverage"]["rules"][0].__setitem__("finding_id", "PRAX-9999-99-99-999"))
    negative("rejects fewer than six RAISE categories",
             lambda d: d["raise_posture"]["categories"].pop())
    negative("rejects a weighted_overall that doesn't match the category sum",
             lambda d: d["raise_posture"].__setitem__("weighted_overall", 4.99))
    # NaN passes every range comparison, so _number must reject it outright.
    negative("rejects NaN weighted_overall",
             lambda d: d["raise_posture"].__setitem__("weighted_overall",
                                                      float("nan")))
    negative("rejects NaN category weight",
             lambda d: d["raise_posture"]["categories"][0].__setitem__(
                 "weight", float("nan")))
    negative("rejects an escalation inconsistent with severity (Critical + log_only)",
             lambda d: d["findings"][0].__setitem__("escalation", "log_only"))
    negative("rejects a non-canonical owasp_llm code",
             lambda d: d["findings"][0].__setitem__("owasp_llm", "LLM99"))
    negative("rejects a non-canonical owasp_agentic code",
             lambda d: d["findings"][0].__setitem__("owasp_agentic", "bananas"))
    negative("rejects a finding that lists its own id in related_findings",
             lambda d: d["findings"][0].__setitem__("related_findings", [d["findings"][0]["id"]]))
    negative("rejects policy_rule_ids null while policy_rule_text is set",
             lambda d: d["findings"][0].__setitem__("policy_rule_ids", None))
    negative("rejects a scalar-string policy_rule_ids (must be an array in 3.0)",
             lambda d: d["findings"][0].__setitem__("policy_rule_ids", "R-01"))
    negative("rejects policy_rule_ids / policy_rule_text of unequal length",
             lambda d: d["findings"][_first_ruled(d)].__setitem__(
                 "policy_rule_text",
                 d["findings"][_first_ruled(d)]["policy_rule_text"] + ["extra"]))
    negative("rejects policy_rule_ids referencing a nonexistent remit rule (#5)",
             lambda d: d["findings"][_first_ruled(d)].__setitem__(
                 "policy_rule_ids",
                 d["findings"][_first_ruled(d)]["policy_rule_ids"][:-1] + ["R-9999"]))

    # 6. committed regression baselines under tests/baselines/. The canonical
    #    JSON is the source of truth; the committed HTML/TXT are derived. For the
    #    post-relicense baselines (rendered with the current template) this asserts
    #    they re-render byte-for-byte from their JSON — the regression net that
    #    would have caught a renderer change silently desyncing a committed report.
    #    Pre-relicense baselines (and the schema-1.0 v0.2 set) keep the old report
    #    header by design — see tests/baselines/README.md → "Note on the relicense";
    #    those are validated as far as the current schema/template allow and the
    #    byte-compare is skipped. From praxen_version 0.6.0 on, the baseline must
    #    also quote its remit doc verbatim (tests/remits/<slug>.md): every rule_text
    #    and every `/`-separated policy_rule_text segment must be a substring.
    baselines_root = os.path.join(REPO_ROOT, "tests", "baselines")
    baseline_jsons = sorted(glob.glob(os.path.join(baselines_root, "*", "*", "*-findings-*.json")))
    check("found committed regression baselines under tests/baselines/", len(baseline_jsons) > 0)
    # The legacy-skip below exempts non-current schema_versions from every gate.
    # Guard the guard: every file in the CURRENT set must be AT the current
    # schema version, or a stale-stamped file would silently lose its entire
    # regression net while printing green (#208).
    current_set = [bj for bj in baseline_jsons
                   if os.sep + CURRENT_BASELINE + os.sep in bj]
    stale_current = [os.path.relpath(bj, REPO_ROOT) for bj in current_set
                     if str(load_json(bj).get("schema_version", "")) != schema.SCHEMA_VERSION]
    check(f"every {CURRENT_BASELINE} findings file is at schema {schema.SCHEMA_VERSION} (none legacy-skipped)",
          len(current_set) > 0 and not stale_current,
          f"stale: {stale_current}" if stale_current else "no CURRENT-set files found")
    remit_cache: dict[str, str] = {}                 # slug -> remit text (one remit per target, but cache anyway)
    for bj in baseline_jsons:
        rel = os.path.relpath(bj, REPO_ROOT)
        bdata = load_json(bj)
        sv = str(bdata.get("schema_version", ""))
        # Only the CURRENT schema version is schema/render-checked. Older frozen
        # sets (e.g. 2.0 before the #7 array migration) are kept for diff-history
        # but exempt — they are re-frozen under the current schema at the next
        # re-baseline (Stage 4 → v1.2-claude48 at 3.0).
        if sv != schema.SCHEMA_VERSION:
            check(f"baseline {rel}: schema_version {sv!r} != current {schema.SCHEMA_VERSION!r} — frozen legacy artifact, schema/render checks skipped", True)
            continue
        try:
            schema.validate(bdata)
            check(f"baseline {rel}: validates against schema.py", True)
        except schema.SchemaError as e:
            check(f"baseline {rel}: validates against schema.py", False, str(e))
            continue
        bdir = os.path.dirname(bj)
        c_html = next(iter(glob.glob(os.path.join(bdir, "*-analysis-*.html"))), None)
        c_txt = next(iter(glob.glob(os.path.join(bdir, "*-analysis-*.txt"))), None)
        check(f"baseline {rel}: has a committed .html and .txt alongside it", bool(c_html and c_txt))
        if not (c_html and c_txt):
            continue
        r_html = os.path.join(tmp, "bl.html")
        r_txt = os.path.join(tmp, "bl.txt")
        r = run_render(["--findings", bj, "--template", TEMPLATE, "--out-html", r_html, "--out-txt", r_txt])
        check(f"baseline {rel}: render exits 0", r.returncode == 0, r.stderr.strip())
        committed_html = read_bytes(c_html)
        set_name = os.path.basename(os.path.dirname(bdir))
        post_relicense = b"github.com/open-agent-ai-security/praxen" in committed_html
        if set_name == CURRENT_BASELINE and post_relicense and r.returncode == 0:
            # Only the CURRENT set is byte-gated against the live template. Archival
            # sets are historical snapshots — re-rendering them with an evolved template
            # would rewrite history, so they keep schema validation only (same scoping
            # as the remit-verbatim check below).
            check(f"baseline {rel}: HTML re-renders byte-identical from its JSON",
                  committed_html == read_bytes(r_html),
                  "committed HTML differs from a fresh render of the committed JSON")
            check(f"baseline {rel}: TXT re-renders byte-identical from its JSON",
                  read_bytes(c_txt) == read_bytes(r_txt),
                  "committed TXT differs from a fresh render of the committed JSON")
        elif post_relicense:
            check(f"baseline {rel}: archival set ({set_name}) — byte re-render not gated against the current template (only {CURRENT_BASELINE} is)", True)
        else:
            check(f"baseline {rel}: pre-relicense template — byte re-render comparison skipped", True)
        # remit-quote invariant (praxen_version >= 0.6.0)
        try:
            pv = tuple(int(x) for x in str(bdata.get("praxen_version", "0")).split("."))
        except ValueError:
            pv = (0,)
        slug = bdata.get("scan", {}).get("agent_slug") or os.path.basename(bdir)
        # Prefer the freeze-pinned remit copy in the baseline dir: the invariant
        # is "findings quote the remit they were SCANNED against", and the live
        # tests/remits/<slug>.md may legitimately evolve between freezes
        # (pre-freeze cleanup riders). Fall back to the live remit when no
        # pinned copy exists (pre-1.3 layout).
        remit_path = os.path.join(bdir, f"{slug}-remit.md")
        if not os.path.isfile(remit_path):
            remit_path = os.path.join(REPO_ROOT, "tests", "remits", f"{slug}.md")
        if pv < (0, 6, 0):
            check(f"baseline {rel}: praxen_version < 0.6.0 — remit-quote check skipped", True)
        elif set_name != CURRENT_BASELINE:
            check(f"baseline {rel}: archival set ({set_name}) — remit-verbatim not re-checked against current remits (only {CURRENT_BASELINE} is gated)", True)
        elif not os.path.isfile(remit_path):
            check(f"baseline {rel}: has a matching remit ({slug}-remit.md pinned or tests/remits/{slug}.md)", False)
        else:
            if slug not in remit_cache:
                remit_cache[slug] = read_text(remit_path)
            remit = remit_cache[slug]
            missing = _remit_quote_violations(bdata, remit)
            check(f"baseline {rel}: every rule_text / policy_rule_text is quoted verbatim from {os.path.relpath(remit_path, REPO_ROOT)}",
                  not missing,
                  "; ".join(f"{kind} of {who}: {txt[:60]!r}" for kind, who, txt in missing[:3]))

    # 7. showcase examples under examples/. Same contract as baselines: the
    #    committed *-findings.json is canonical; *-analysis.html / .txt must
    #    re-render byte-identically. Examples use de-timestamped filenames.
    examples_root = os.path.join(REPO_ROOT, "examples")
    example_dirs = sorted(d for d in glob.glob(os.path.join(examples_root, "*")) if os.path.isdir(d))
    check("found showcase examples under examples/", len(example_dirs) > 0)
    for edir in example_dirs:
        slug = os.path.basename(edir)
        rel_dir = os.path.relpath(edir, REPO_ROOT)
        ej = next(iter(glob.glob(os.path.join(edir, "*-findings.json"))), None)
        c_html = next(iter(glob.glob(os.path.join(edir, "*-analysis.html"))), None)
        c_txt = next(iter(glob.glob(os.path.join(edir, "*-analysis.txt"))), None)
        check(f"example {rel_dir}: has *-findings.json, *-analysis.html, and *-analysis.txt",
              bool(ej and c_html and c_txt))
        if not (ej and c_html and c_txt):
            continue
        rel = os.path.relpath(ej, REPO_ROOT)
        edata = load_json(ej)
        sv = str(edata.get("schema_version", ""))
        if sv != schema.SCHEMA_VERSION:
            check(f"example {rel}: schema_version {sv!r} != current {schema.SCHEMA_VERSION!r} — legacy artifact, checks skipped", True)
            continue
        try:
            schema.validate(edata)
            check(f"example {rel}: validates against schema.py", True)
        except schema.SchemaError as e:
            check(f"example {rel}: validates against schema.py", False, str(e))
            continue
        r_html = os.path.join(tmp, "ex.html")
        r_txt = os.path.join(tmp, "ex.txt")
        r = run_render(["--findings", ej, "--template", TEMPLATE, "--out-html", r_html, "--out-txt", r_txt])
        check(f"example {rel}: render exits 0", r.returncode == 0, r.stderr.strip())
        if r.returncode == 0:
            check(f"example {rel}: HTML re-renders byte-identical from its JSON",
                  read_bytes(c_html) == read_bytes(r_html),
                  "committed HTML differs from a fresh render of the committed JSON")
            check(f"example {rel}: TXT re-renders byte-identical from its JSON",
                  read_bytes(c_txt) == read_bytes(r_txt),
                  "committed TXT differs from a fresh render of the committed JSON")

    # 8. N/A (null-score) categories — schema.py all-N/A exclusion.
    #    A vector-scored category may be null (excluded, weights renormalized);
    #    presence-scored categories (Red Team, Monitor) may not; the declared
    #    weighted_overall must use the renormalized formula.
    na_doc = load_json(FIXTURE)
    for c in na_doc["raise_posture"]["categories"]:
        if c["key"] == "limit_your_domain":
            c["score"] = None
    scored = [c for c in na_doc["raise_posture"]["categories"] if c["score"] is not None]
    renorm = sum(c["score"] * c["weight"] for c in scored) / sum(c["weight"] for c in scored)
    na_doc["raise_posture"]["weighted_overall"] = round(renorm, 2)
    try:
        schema.validate(na_doc)
        check("N/A: null score on a vector-scored category + renormalized weighted_overall validates", True)
    except schema.SchemaError as e:
        check("N/A: null score on a vector-scored category + renormalized weighted_overall validates", False, str(e))
    na_path = os.path.join(tmp, "na.json")
    with open(na_path, "w", encoding="utf-8") as fh:
        json.dump(na_doc, fh)
    r = run_render(["--findings", na_path, "--template", TEMPLATE,
                    "--out-html", os.path.join(tmp, "na.html"),
                    "--out-txt", os.path.join(tmp, "na.txt")])
    check("N/A: render exits 0 on an N/A-category document", r.returncode == 0, r.stderr.strip())
    if r.returncode == 0:
        na_txt = read_bytes(os.path.join(tmp, "na.txt")).decode("utf-8")
        check("N/A: TXT shows N/A for the excluded category",
              any("Limit Your Domain" in ln and "N/A" in ln for ln in na_txt.splitlines()))
        na_html = read_bytes(os.path.join(tmp, "na.html")).decode("utf-8")
        check("N/A: HTML shows N/A and the excluded contribution", "N/A" in na_html and "excluded" in na_html)

    bad_mc = load_json(FIXTURE)
    for c in bad_mc["raise_posture"]["categories"]:
        if c["key"] == "monitor_continuously":
            c["score"] = None
    try:
        schema.validate(bad_mc)
        check("N/A: null score on monitor_continuously (presence-scored) is rejected", False,
              "validated but should have failed")
    except schema.SchemaError:
        check("N/A: null score on monitor_continuously (presence-scored) is rejected", True)

    bad_wo = load_json(FIXTURE)
    for c in bad_wo["raise_posture"]["categories"]:
        if c["key"] == "limit_your_domain":
            c["score"] = None
    bad_wo["raise_posture"]["weighted_overall"] = round(min(5.0, renorm + 0.3), 2)
    try:
        schema.validate(bad_wo)
        check("N/A: non-renormalized weighted_overall with an N/A category is rejected", False,
              "validated but should have failed")
    except schema.SchemaError:
        check("N/A: non-renormalized weighted_overall with an N/A category is rejected", True)

    # ── pretty-remit freshness ────────────────────────────────────────────────
    # Every WORKER_REMIT.html (examples) and <slug>-remit.html (current baseline)
    # is a deterministic render of its source Markdown. render_all_remits.py --check
    # re-renders each and fails on any drift, so an edited remit whose HTML wasn't
    # regenerated is caught here. Delegating keeps the source→dest map in one place.
    rar = os.path.join(REPO_ROOT, "tests", "render", "render_all_remits.py")
    r = subprocess.run([sys.executable, rar, "--check"], capture_output=True, text=True)
    check("pretty-remit HTML is in sync with its remit (render_all_remits.py --check)",
          r.returncode == 0, (r.stdout + r.stderr).strip())

    print(f"\n{_passed} passed, {_failed} failed")
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main())
