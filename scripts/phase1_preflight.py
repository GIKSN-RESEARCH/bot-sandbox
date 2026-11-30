#!/usr/bin/env python3
"""Read-only readiness for sandbox validation and metadata writes."""

import json
import subprocess
from base64 import b64decode

REPO = "GIKSN-RESEARCH/bot-sandbox"


def get(path, jq=None):
    options = ["gh", "api", "repos/" + REPO + ("/" + path if path else "")]
    if jq:
        options += ["-q", jq]
    return subprocess.check_output(options, text=True).strip()


def contents(path):
    return b64decode(get("contents/" + path + "?ref=main", ".content")).decode()


repo = json.loads(get(""))
print("Full name", repo["full_name"])
print("Default branch", repo["default_branch"])
print("Latest commit", get("git/ref/heads/main", ".object.sha"))
try:
    config = contents(".github/giksn.yml")
    print(
        "Repo config lines",
        [
            s.strip()
            for s in config.splitlines()
            if s.strip().startswith(("dry_run:", "profile:", "enabled:"))
        ],
    )
    metadata = contents(".github/workflows/metadata.yml")
    print(
        "Metadata input",
        [s.strip() for s in metadata.splitlines() if s.strip().startswith("dry-run:")],
    )
    labels = contents(".github/workflows/labels.yml")
    print(
        "Labels input",
        [s.strip() for s in labels.splitlines() if s.strip().startswith("dry-run:")],
    )
except subprocess.CalledProcessError:
    print("Foundation not present on main or read permission unavailable")
    raise SystemExit(2)
print(
    "Sandbox App ID variable",
    get(
        "actions/variables?per_page=100",
        '[.variables[].name] | index("GIKSN_BOT_APP_ID") != null',
    ),
)
print(
    "Sandbox App key secret",
    get(
        "actions/secrets?per_page=100",
        '[.secrets[].name] | index("GIKSN_BOT_APP_PRIVATE_KEY") != null',
    ),
)
