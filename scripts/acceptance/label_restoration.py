#!/usr/bin/env python3
"""Run Phase 1 label restoration in the public synthetic sandbox using the GitHub CLI."""

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

REPOSITORY = "GIKSN-RESEARCH/bot-sandbox"
API = "repos/" + REPOSITORY
CANDIDATE = "area/kernels"
SENTINEL = "documentation"
MARKER = "<!-- giksn:drift:labels -->"


def gh(*args, payload=None):
    command = ["gh", *args]
    body = None
    if payload is not None:
        command += ["--input", "-"]
        body = json.dumps(payload)
    return subprocess.check_output(command, text=True, input=body).strip()


def api(path, method="GET", payload=None):
    raw = gh("api", "--method", method, (API + "/" + path).rstrip("/"), payload=payload)
    return json.loads(raw) if raw else None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_acceptance(directory):
    directory.mkdir(parents=True, exist_ok=True)
    evidence = directory / "label-restoration.json"
    state = json.loads(evidence.read_text()) if evidence.exists() else {}

    def record(key, value):
        state[key] = value
        temp = evidence.with_suffix(".tmp")
        temp.write_text(json.dumps(state, indent=2) + "\n")
        temp.replace(evidence)

    def sync(name):
        key = name + "_run"
        if key not in state:
            url = gh("workflow", "run", "labels.yml", "--repo", REPOSITORY,
                     "--ref", "main", "-f", "apply=true")
            match = re.search(r"/actions/runs/(\d+)", url)
            require(match, "A recent gh release that returns the workflow run URL is required")
            record(key, match[1])
        run_id = state[key]
        print(f"{name}: https://github.com/{REPOSITORY}/actions/runs/{run_id}", flush=True)
        gh("run", "watch", run_id, "--repo", REPOSITORY, "--exit-status", "--interval", "5")
        require(api("actions/runs/" + run_id)["head_sha"] == state["base"],
                "Sandbox main changed during the fixture. Inspect the evidence before continuing")

    def drift_issues():
        raw = gh("api", "--paginate", "--slurp", API + "/issues?state=all&per_page=100")
        return [i for page in json.loads(raw) for i in page
                if not i.get("pull_request") and i["user"]["login"] == "github-actions[bot]"
                and (i["body"] or "").startswith(MARKER)]

    if state.get("verified"):
        print(f"Already verified. Evidence: {evidence}")
        return
    repo = api("")
    require(repo["full_name"] == REPOSITORY and repo["visibility"] == "public"
            and repo["default_branch"] == "main", "Unexpected sandbox identity")
    sha = api("commits/main")["sha"]
    require(state.get("base", sha) == sha, "Sandbox main changed since this fixture started")
    record("base", sha)
    config = base64.b64decode(api("contents/.github/giksn.yml?ref=" + sha)["content"]).decode()
    require(re.search(r"^dry_run:\s*false\s*$", config, re.MULTILINE), "Sandbox writers must be enabled")
    sync("baseline")
    definition = "labels/" + quote(CANDIDATE, safe="")
    if "before" not in state:
        record("before", api(definition))
    if "sentinel_issue" not in state:
        issue = api("issues", "POST", {"title": "test: preserve a human-applied label during S14",
                    "body": "Synthetic acceptance fixture. This label must survive the sync.",
                    "labels": [SENTINEL]})
        record("sentinel_issue", issue["number"])
    sentinel_path = "issues/" + str(state["sentinel_issue"])
    require([l["name"] for l in api(sentinel_path)["labels"]] == [SENTINEL], "Unexpected fixture labels")
    if not state.get("deleted"):
        uses = api("issues?state=all&labels=" + quote(CANDIDATE, safe="") + "&per_page=1")
        require(not uses, "Fixture label is in use on an issue or PR")
        current = api(definition)
        require(current["id"] == state["before"]["id"] and not current["default"], "Candidate label changed")
        api(definition, "DELETE")
        record("deleted", True)
    sync("restore")
    restored = api(definition)
    require(restored["id"] != state["before"]["id"], "Expected a new label definition")
    for field in ("name", "color", "description"):
        require(restored[field] == state["before"][field], f"Restored label differs in {field}")
    record("after", restored)
    missing = "- Missing definition: " + CANDIDATE
    if "drift_issue" not in state:
        reports = [i for i in drift_issues() if i["state"] == "open" and missing in i["body"].splitlines()]
        require(len(reports) == 1, "Expected one open bot-owned issue reporting the missing definition")
        record("restoration_report", reports[0]["body"])
        record("drift_issue", reports[0]["number"])
    sync("replay")
    report = api("issues/" + str(state["drift_issue"]))
    require(missing not in report["body"].splitlines(), "Resolved difference still reported")
    require(len([i for i in drift_issues() if i["state"] == "open"]) <= 1, "Duplicate drift issue")
    require([l["name"] for l in api(sentinel_path)["labels"]] == [SENTINEL], "Human-applied labels changed")
    record("replay_report", report["body"])
    api(sentinel_path, "PATCH", {"state": "closed"})
    record("verified", True)
    print(f"S14 passed. Evidence: {evidence}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", required=True, action="store_true",
                        help="run the live drift and restoration fixture")
    parser.add_argument("--evidence-dir", type=Path, required=True,
                        help="new directory outside the checkout, reused when resuming")
    run_acceptance(parser.parse_args().evidence_dir)
