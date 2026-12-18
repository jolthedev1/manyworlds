"""The repo is public: no personal emails, home-directory paths, credentials, voice IDs or Notion workspace IDs
in any tracked file. Scans `git ls-files` (the working-tree copy of each tracked file).

Allowlists are deliberately tight. Before adding to one, ask whether the value should be in the repo at all:
cassettes scrub emails when recording (studio.sourcing.http.scrub_emails); paths should be repo-relative;
IDs and keys belong in the environment (.env.example lists the names, never the values).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from studio.sourcing.http import REDACTED_EMAIL, scrub_emails

ROOT = Path(__file__).resolve().parent.parent
SELF = "tests/test_repo_hygiene.py"

EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
# Public role addresses of organisations (API docs, licence contacts, error messages), not people.
EMAIL_OK = {
    "noc@wikimedia.org", "catalog_api@nara.gov", "stockapis@adobe.com", "info@pexels.com", "licensing@jamendo.com",
    "enterprise@storyblocks.com", "licensing@cnbc.com", "distribution@cnbc.com", "comm-gestion-av@ec.europa.eu",
    "noreply@anthropic.com", REDACTED_EMAIL,
}
EMAIL_OK_DOMAINS = (".example", "example.com", "example.org", "example.net", ".invalid", ".test")
EMAIL_OK_FILES = {"renderer/public/fonts/patrick-hand.LICENSE.txt"}  # the OFL font licence names its author

HOME_PATH = re.compile(r"(?<![\w.])/(?:(?:home|Users)/[A-Za-z0-9_.-]+|root)/")
HOME_PATH_OK_FILES = {"docs/audit/CODE_AUDIT.md"}  # quotes the paths it found (now removed)

SECRET = re.compile(
    r"\bsk-(?:ant-|or-(?:v1-)?)?[A-Za-z0-9_-]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\bAIza[0-9A-Za-z_-]{35}"
    r"|\bntn_[A-Za-z0-9]{20,}"
    r"|\bsecret_[A-Za-z0-9]{30,}"
    r"|\bhf_[A-Za-z0-9]{30,}"
    r"|\br8_[A-Za-z0-9]{30,}"
    r"|Bearer\s+[A-Za-z0-9._~+/-]{24,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")
HEX_ID = r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}"
VOICE_ID = re.compile(r"(?i)(?:voice|reference_id|speaker)[\w\"']*\s*[:=]\s*[\"']?[0-9a-f]{32}\b")
NOTION_ID = re.compile(rf"(?i)(?:notion\.(?:so|site)/\S*?|(?:data_source|database|notion)[\w\"']*\s*[:=]\s*[\"']?){HEX_ID}\b")

# Any UUID-shaped ID in code, config or docs (Notion data sources and pages, workspace IDs). Recorded API
# responses under fixtures/ and pipeline-run cassettes carry public content IDs, so they are exempt.
UUID = re.compile(r"(?<![\w-])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![\w-])")
UUID_EXEMPT = re.compile(r"^fixtures/|^examples/pipeline_runs/")
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".mjs", ".js", ".json", ".toml", ".yaml", ".yml", ".md", ".example", ".cfg"}

FORBIDDEN_PATHS = re.compile(r"^data/|(^|/)preflight\.jsonl$|(^|/)\.env$|\.pem$|(^|/)\.env\.(?!example$)[\w.-]+$"
                             r"|(^|/)(?:balance|credits?)[\w.-]*\.(?:json|jsonl|log|txt)$|\.(?:key|p12|pfx)$")
# A provider account's balance (the preflight credit check: OpenRouter /credits and /key) in any tracked file.
# Test files are exempt: they feed made-up balances to the check.
BALANCE = re.compile(r"[\"']?(?:credits_remaining|key_remaining|total_credits|total_usage|limit_remaining)[\"']?\s*[:=]\s*"
                     r"\d+(?:\.\d+)?")


def _tracked() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [p for p in out.decode().split("\0") if p]


def _texts():
    for rel in _tracked():
        p = ROOT / rel
        if rel == SELF or not p.is_file() or p.stat().st_size > 8_000_000:
            continue
        data = p.read_bytes()
        if b"\0" in data[:8192]:
            continue  # binary
        yield rel, data.decode("utf-8", "replace")


def _hits(pattern: re.Pattern, ok=lambda rel, m: False) -> list[str]:
    out = []
    for rel, text in _texts():
        for m in pattern.finditer(text):
            if not ok(rel, m.group(0)):
                line = text.count("\n", 0, m.start()) + 1
                out.append(f"{rel}:{line}: {m.group(0)[:80]}")
    return out


def test_no_forbidden_files_are_tracked():
    assert [p for p in _tracked() if FORBIDDEN_PATHS.search(p)] == []


def test_no_personal_email_addresses():
    def ok(rel, email):
        e = email.lower()
        return rel in EMAIL_OK_FILES or e in EMAIL_OK or e.endswith(EMAIL_OK_DOMAINS)
    assert _hits(EMAIL, ok) == []


def test_no_home_directory_paths():
    assert _hits(HOME_PATH, lambda rel, m: rel in HOME_PATH_OK_FILES) == []


def test_no_credentials():
    assert _hits(SECRET) == []


def test_no_provider_balance_logs():
    assert _hits(BALANCE, lambda rel, m: rel.startswith("tests/")) == []


def test_no_voice_or_notion_ids():
    assert _hits(VOICE_ID) == [] and _hits(NOTION_ID) == []


def test_no_uuid_ids_in_code_config_or_docs():
    def ok(rel, m):
        return bool(UUID_EXEMPT.search(rel)) or Path(rel).suffix not in CODE_SUFFIXES
    assert _hits(UUID, ok) == []


def test_patterns_catch_what_they_should():
    assert EMAIL.search("uploader: someone.real99@gmail.com") and not EMAIL.search("@pytest.mark.render")
    assert HOME_PATH.search('"asset_uri": "/home/alice/runs/x.mp4"') and not HOME_PATH.search("~/home/x")
    assert HOME_PATH.search('cafile = "/root/.ssh/ca.crt"') and not HOME_PATH.search("site/root/x")
    assert BALANCE.search('"credits_remaining": 12.8687,') and not BALANCE.search('"credits_remaining": null')
    assert all(FORBIDDEN_PATHS.search(p) for p in ("runs/x/preflight.jsonl", "a/.env", "a/.env.local", "logs/balance-2026-12.json"))
    assert not any(FORBIDDEN_PATHS.search(p) for p in (".env.example", "studio/ledger.py", "docs/credits.md"))
    assert SECRET.search("OPENROUTER_API_KEY=sk-or-v1-" + "a" * 40) and not SECRET.search("risk-termination-old-ch")
    assert VOICE_ID.search('FISH_VOICE_ID="' + "0123456789abcdef" * 2 + '"')
    assert NOTION_ID.search('"knowledge": "x"') is None
    fake = "-".join(["0f1e2d3c", "4b5a", "6978", "8a9b", "0c1d2e3f4a5b"])
    assert NOTION_ID.search(f'notion_ds = "{fake}"') and UUID.search(f'"knowledge": "{fake}",')


def test_recordings_scrub_email_addresses():
    data = {"metadata": {"uploader": "someone@gmail.com", "n": 3},
            "files": [{"description": "mail\u00a0info@shop.co.uk or call"}]}
    out = scrub_emails(data)
    assert out["metadata"] == {"uploader": REDACTED_EMAIL, "n": 3}
    assert out["files"][0]["description"] == f"mail\u00a0{REDACTED_EMAIL} or call"
    assert data["metadata"]["uploader"] == "someone@gmail.com"  # the input is not modified
