#!/usr/bin/env python3
# Copyright 2026 Exabeam, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Check that .claude-plugin/marketplace.json mirrors the canonical community index.

The canonical Claude Code marketplace for the org lives in
https://github.com/open-agent-ai-security/plugins; this repo keeps an in-repo
mirror so installs added from the legacy path (open-agent-ai-security/praxen)
keep updating. The two files may differ in exactly four places:

  - the praxen entry's ``source`` ("./" here vs the vendored "./praxen"
    payload directory there — since 2.0.0 the catalog serves a reviewed copy
    of each release rather than cloning this repo's main);
  - the praxen entry's ``version`` (required here by build.sh's version guard;
    absent there, where each plugin repo's plugin.json is the version
    authority);
  - ``metadata`` prose (the mirror says it is a mirror);
  - the mirror may OMIT canonical entries other than praxen (#235): the mirror
    exists for legacy-praxen continuity only, and carrying sibling plugins
    would acquire new users onto a deprecated channel — and couple this repo
    to every sibling's layout changes. The praxen entry is REQUIRED here, and
    an entry the mirror carries that the canonical index lacks is still drift.

Everything else fails closed: entries are compared by FULL equality after
excluding only those exemptions, and the top level likewise (full equality
minus ``metadata`` and the per-entry-compared ``plugins``), so a field the
canonical index grows later (a version, a homepage, a new top-level key)
surfaces as drift instead of slipping through an allow-list. The praxen
``source`` exemption is asymmetric: the mirror's ``./`` is ignored, but the
CANONICAL praxen source — where users' installs actually clone from — must
equal the expected pin exactly.

Usage: check_marketplace_mirror.py [--canonical PATH_OR_URL]
Exit 0 in sync, 1 on drift, 2 on fetch/parse/structure failure.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

CANONICAL_URL = (
    "https://raw.githubusercontent.com/open-agent-ai-security/plugins/"
    "main/.claude-plugin/marketplace.json"
)
MIRROR_PATH = Path(__file__).resolve().parents[2] / ".claude-plugin" / "marketplace.json"
# The one canonical field exempted from mirror comparison is also the most
# security-relevant one for this repo's own plugin — pin it explicitly.
# Since 2.0.0 the catalog vendors praxen (a payload staged by
# scripts/release/stage_plugin_payload.sh and reviewed as a diff in the
# plugins repo) instead of cloning this repo's main. Anything else — notably
# a revert to a git source — is drift.
EXPECTED_CANONICAL_PRAXEN_SOURCE = "./praxen"


def load_canonical(ref: str, attempts: int = 3, backoff: float = 2.0):
    """Fetch the canonical index (or read a local path).

    Network fetches are retried: a transient raw.githubusercontent.com blip
    would otherwise red every PR touching .claude-plugin/**. Retries only
    widen the transient-failure window — a genuine fetch failure still exits
    2, and drift detection is unaffected.
    """
    if not ref.startswith(("http://", "https://")):
        return json.loads(Path(ref).read_text())
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(ref, timeout=30) as resp:
                return json.load(resp)
        except Exception as e:  # network flake, 5xx, truncated body
            last = e
            if attempt < attempts - 1:
                print(
                    f"canonical fetch failed ({e}); retrying "
                    f"{attempt + 2}/{attempts}…",
                    file=sys.stderr,
                )
                time.sleep(backoff * (attempt + 1))
    raise last


def entries_by_name(manifest, label: str):
    """Index plugins by name, or raise ValueError on structural problems."""
    plugins = manifest.get("plugins")
    if not isinstance(plugins, list):
        raise ValueError(f"{label}: 'plugins' is not a list")
    by_name = {}
    for i, e in enumerate(plugins):
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not e["name"]:
            raise ValueError(f"{label}: plugins[{i}] lacks a non-empty string 'name'")
        if e["name"] in by_name:
            raise ValueError(f"{label}: duplicate plugin name {e['name']!r}")
        by_name[e["name"]] = e
    return by_name


def normalized(name: str, entry: dict, is_mirror: bool) -> dict:
    """Strip exactly the documented mirror exemptions before comparing."""
    e = dict(entry)
    if name == "praxen":
        e.pop("source", None)  # './' here vs './praxen' there — by design
        if is_mirror:
            e.pop("version", None)  # required here (build.sh guard), absent there
    return e


def main() -> int:
    ref = CANONICAL_URL
    if len(sys.argv) == 3 and sys.argv[1] == "--canonical":
        ref = sys.argv[2]
    elif len(sys.argv) != 1:
        print(__doc__)
        return 2

    try:
        canonical = load_canonical(ref)
        mirror = json.loads(MIRROR_PATH.read_text())
        c_by_name = entries_by_name(canonical, "canonical")
        m_by_name = entries_by_name(mirror, "mirror")
    except Exception as e:  # fetch/parse/structure problems are not "drift"
        print(f"error: could not load manifests: {e}", file=sys.stderr)
        return 2

    drift = []
    c_top = {k: v for k, v in canonical.items() if k not in ("metadata", "plugins")}
    m_top = {k: v for k, v in mirror.items() if k not in ("metadata", "plugins")}
    for field in sorted(set(c_top) | set(m_top)):
        if c_top.get(field) != m_top.get(field):
            drift.append(
                f"marketplace {field}: canonical {c_top.get(field)!r} "
                f"vs mirror {m_top.get(field)!r}"
            )

    # Fails CLOSED: a missing or null canonical praxen source is drift, not a pass.
    # (It is exempt from the entry comparison below, so nothing else would catch it.)
    if "praxen" in c_by_name:
        c_praxen_src = c_by_name["praxen"].get("source")
        if c_praxen_src != EXPECTED_CANONICAL_PRAXEN_SOURCE:
            drift.append(
                f"canonical praxen source deviates from the expected pin: "
                f"{c_praxen_src!r} != {EXPECTED_CANONICAL_PRAXEN_SOURCE!r}"
            )
    # The MIRROR praxen source is likewise exempt from the entry comparison
    # (normalized() pops it), so pin it too: it must be exactly "./" — this
    # repo serving its own plugin. (#236 review finding; previously only
    # test_plugin_manifests.py caught a tampered mirror source.)
    if "praxen" in m_by_name and m_by_name["praxen"].get("source") != "./":
        drift.append(
            f"mirror praxen source must be './' (this repo), "
            f"got {m_by_name['praxen'].get('source')!r}"
        )

    # Set comparison is asymmetric by design (#235): the mirror serves legacy
    # praxen installs only, so it may omit sibling plugins the canonical index
    # carries — but it must always carry praxen, and it must never carry an
    # entry the canonical index lacks (a mirror-only plugin would be a
    # distribution channel nothing validates).
    if "praxen" not in m_by_name:
        drift.append("mirror has no praxen entry — the one plugin it exists to serve")
    mirror_only = sorted(set(m_by_name) - set(c_by_name))
    if mirror_only:
        drift.append(
            f"mirror carries entries absent from the canonical index: {mirror_only}"
        )

    for name in sorted(set(c_by_name) & set(m_by_name)):
        c = normalized(name, c_by_name[name], is_mirror=False)
        m = normalized(name, m_by_name[name], is_mirror=True)
        if c == m:
            continue
        for field in sorted(set(c) | set(m)):
            if c.get(field) != m.get(field):
                drift.append(
                    f"{name}.{field}: canonical {c.get(field)!r} vs mirror {m.get(field)!r}"
                )

    if drift:
        print("marketplace mirror has drifted from the canonical index:")
        for d in drift:
            print(f"  - {d}")
        print(
            "\nfix: align .claude-plugin/marketplace.json with "
            "https://github.com/open-agent-ai-security/plugins (or update the "
            "canonical index first if this repo is the intended change)."
        )
        return 1

    print("marketplace mirror is in sync with the canonical index.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
