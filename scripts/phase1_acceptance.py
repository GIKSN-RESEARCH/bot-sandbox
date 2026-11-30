#!/usr/bin/env python3
"""Live tests for GIKSN-RESEARCH/bot-sandbox. Run commands in order with --help.

Use the second test account for start, repair and unsigned, and the maintainer for
assign, verify-* and close. A contributor can run start on their own machine and
share the generated state JSON (only public identifiers). Use an existing fork
or authorize `gh repo fork GIKSN-RESEARCH/bot-sandbox --clone=false` first.
Only temporary PR branches are written. No default branch is updated.
"""

import argparse
import base64
import datetime
import json
import pathlib
import re
import subprocess

REPO = "GIKSN-RESEARCH/bot-sandbox"
META = "metadata / "
VALID = "validation / "
TITLE = "test: exercise Phase 1 governance checks"
TESTING = "## How it was tested\n\nSynthetic governance fixture. The expected failures are checked against the Actions job results.\n"
RFC = """# RFC 9901: Acceptance fixture\n\n- Status: Accepted\n\n## Summary\nA synthetic governance check.\n## Motivation\nExercise RFC validation.\n## Design\nUse a disposable draft.\n## Alternatives\nUnit fixtures.\n## How it will be verified\nCheck the live research job.\n## Open questions\nNone.\n"""
RFC_PATH = "rfcs/9901-phase-one-acceptance.md"
KERNEL_PATH = "crates/kernels/src/lib.rs"


def gh(*args, payload=None):
    cmd = ["gh", *args]
    if payload is not None:
        cmd += ["--input", "-"]
    return subprocess.check_output(
        cmd, input=None if payload is None else json.dumps(payload), text=True, timeout=60
    ).strip()


def api(path, method="GET", payload=None):
    return json.loads(gh("api", "--method", method, path, payload=payload))


def repo_api(repo, path, method="GET", payload=None):
    return api(f"repos/{repo}" + ("/" + path if path else ""), method, payload)


def save():
    tmp = opt.state.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(opt.state)


def fixture_commit(branch, parent, files, message, signed):
    actor = state["actor"]
    fork = state["fork"]
    if not re.fullmatch(r"phase1-fixture-[0-9]{14}(?:-unsigned|-corrected)?", branch):
        raise ValueError("Fixture branches only")
    if fork not in [REPO, actor + "/bot-sandbox"]:
        raise ValueError("Fixture fork is outside the sandbox")
    tree = repo_api(fork, f"git/commits/{parent}")["tree"]["sha"]
    entries = [
        {"path": path, "mode": "100644", "type": "blob", "content": content}
        for path, content in files.items()
    ]
    tree = repo_api(fork, "git/trees", "POST", {"base_tree": tree, "tree": entries})["sha"]
    email = state["email"]
    if signed:
        message += f"\n\nSigned-off-by: {actor} <{email}>"
    commit = repo_api(
        fork,
        "git/commits",
        "POST",
        {
            "message": message,
            "tree": tree,
            "parents": [parent],
            "author": {"name": actor, "email": email},
        },
    )["sha"]
    if branch in state["branches"]:
        if repo_api(fork, f"git/ref/heads/{branch}")["object"]["sha"] != parent:
            raise ValueError("Fixture branch moved; inspect the recorded state before retrying")
        repo_api(fork, f"git/refs/heads/{branch}", "PATCH", {"sha": commit, "force": False})
    else:
        repo_api(fork, "git/refs", "POST", {"ref": "refs/heads/" + branch, "sha": commit})
        state["branches"].append(branch)
        save()
    return commit


def create_pr(branch, body):
    head = state["actor"] + ":" + branch if state["fork"] != REPO else branch
    return repo_api(
        REPO,
        "pulls",
        "POST",
        {"title": TITLE, "head": head, "base": "main", "body": body, "draft": True},
    )["number"]


def pull_checks(n):
    pr = json.loads(
        gh(
            "pr",
            "view",
            str(n),
            "-R",
            REPO,
            "--json",
            "headRefOid,statusCheckRollup,url,headRefName,author",
        )
    )
    named = {}
    for row in pr["statusCheckRollup"]:
        if row.get("name") and row.get("detailsUrl"):
            last = named.get(row["name"])
            if (
                last is None
                or row["detailsUrl"].split("/job/")[-1].isdigit()
                and int(row["detailsUrl"].split("/job/")[-1])
                > int(last["detailsUrl"].split("/job/")[-1])
            ):
                named[row["name"]] = row
    return pr, named


def assert_checks(n, expected, phrases, statekey):
    pr, checks = pull_checks(n)
    expected_head = state[
        {
            "negative": "negative_sha",
            "repaired": "positive_sha",
            "unsigned": "unsigned_sha",
            "corrected": "corrected_sha",
        }[statekey]
    ]
    if pr["headRefOid"] != expected_head:
        raise ValueError("Fixture head changed; expected " + expected_head)
    if (
        pr["author"]["login"].lower() != state["actor"].lower()
        or pr["headRefName"] not in state["branches"]
    ):
        raise ValueError("PR does not match recorded fixture actor and branch")
    for name, conclusion in expected.items():
        result = checks.get(name, {})
        if result.get("conclusion") != conclusion:
            raise SystemExit(
                f"{name}: expected {conclusion}, observed {result.get('conclusion') or result.get('status') or 'missing'}. Recheck once the run completes."
            )
    comments = [
        c
        for c in repo_api(REPO, f"issues/{n}/comments?per_page=100")
        if c["user"]["type"] == "Bot"
        and c["user"]["login"] == "github-actions[bot]"
        and c["body"].startswith("<!-- giksn:guidance -->")
    ]
    if len(comments) != 1 or not all(x.lower() in comments[0]["body"].lower() for x in phrases):
        raise SystemExit(
            "Expected a single Actions-owned guidance comment containing " + repr(phrases)
        )
    ev = {
        "pr": pr["url"],
        "sha": pr["headRefOid"],
        "comment": comments[0]["html_url"],
        "comment_id": comments[0]["id"],
        "guidance": comments[0]["body"],
        "jobs": {n: checks[n]["detailsUrl"] for n in expected},
    }
    if statekey == "repaired" and ev["comment_id"] != state["negative"]["comment_id"]:
        raise SystemExit("Resolved guidance is not the same comment")
    if statekey == "negative":
        log = job_log(ev["jobs"][VALID + "research"])
        if "needs a recorded Decision." not in log:
            raise SystemExit("Research failure did not report missing Decision")
    state[statekey] = ev
    save()
    print(json.dumps(ev, indent=2))


def job_log(url):
    match = re.fullmatch(
        re.escape("https://github.com/" + REPO + "/actions/runs/") + r"(\d+)/job/(\d+)", url
    )
    if not match:
        raise ValueError("Expected a sandbox Actions job URL")
    return gh("run", "view", match[1], "-R", REPO, "--job", match[2], "--log")


def require_actor():
    actor = api("user")["login"]
    if actor.lower() != state["actor"].lower():
        raise SystemExit("Use the fixture contributor gh identity for this command")


def start():
    if state and opt.maintainer_probe != (state["mode"] == "maintainer-probe"):
        raise SystemExit("Use the same test mode as the existing run")
    if state and "pr" in state:
        print("Existing fixture PR", state["pr"])
        return
    user = api("user")
    actor = user["login"]
    role = (
        repo_api(REPO, "collaborators/" + actor + "/permission")["permission"]
        if actor == "SiddharthManjul"
        else None
    )
    if actor.casefold() == "siddharthmanjul" and not opt.maintainer_probe:
        raise SystemExit(
            "Use the second test identity for acceptance. --maintainer-probe allows an explicitly marked supplemental run."
        )
    fork = REPO if role == "admin" and opt.maintainer_probe else actor + "/bot-sandbox"
    if (
        fork != REPO
        and repo_api(fork, "").get("parent", {}).get("full_name", "").lower() != REPO.lower()
    ):
        raise SystemExit("Use a fork of " + REPO + " owned by the authenticated contributor.")
    if not state:
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S")
        initial = repo_api(REPO, "git/ref/heads/main")["object"]["sha"]
        state.update(
            actor=actor,
            email=str(user["id"]) + "+" + actor + "@users.noreply.github.com",
            fork=fork,
            tag="phase1-fixture-" + stamp,
            branches=[],
            base=initial,
            mode="maintainer-probe" if opt.maintainer_probe else "second-account",
        )
        save()
    require_actor()
    stamp = state["tag"].removeprefix("phase1-fixture-")
    initial = state["base"]
    if "issue" not in state:
        issue = repo_api(
            REPO,
            "issues",
            "POST",
            {
                "title": "Phase 1 synthetic acceptance fixture " + stamp,
                "body": "Disposable tracking issue for governance acceptance. The test PR will link this issue after its initial negative checks.",
            },
        )
        state["issue"] = issue["number"]
        save()
    if "negative_sha" not in state:
        kernel = repo_api(REPO, f"contents/{KERNEL_PATH}?ref={initial}")
        kernel = (
            base64.b64decode(kernel["content"])
            .decode()
            .replace("//! Synthetic CPU-only fixture", "//! Synthetic acceptance fixture")
        )
        commit = fixture_commit(
            state["tag"],
            initial,
            {KERNEL_PATH: kernel, RFC_PATH: RFC},
            "test: add synthetic policy and research fixtures",
            True,
        )
        state["negative_sha"] = commit
        save()
    state["pr"] = create_pr(state["tag"], TESTING)
    save()
    print(json.dumps(state, indent=2))


def assign():
    pr = repo_api(REPO, "pulls/" + str(state["pr"]))
    issue = repo_api(REPO, "issues/" + str(state["issue"]))
    if pr["user"]["login"] != state["actor"] or issue["user"]["login"] != state["actor"]:
        raise SystemExit("Invalid recorded author")
    result = repo_api(
        REPO,
        f"issues/{state['issue']}/assignees",
        "POST",
        {"assignees": [state["actor"]]},
    )
    if not any(a["login"] == state["actor"] for a in result["assignees"]):
        raise SystemExit("Fixture author was not assigned")
    print(result["html_url"])


def repair():
    require_actor()
    if "negative" not in state:
        raise SystemExit("Verify and save the negative evidence before repairing")
    # Reverting the synthetic kernel edit removes the GPU evidence requirement.
    original = repo_api(REPO, f"contents/{KERNEL_PATH}?ref={state['base']}")
    kernel = base64.b64decode(original["content"]).decode()
    body = TESTING + f"\nRefs #{state['issue']}\n"
    state["positive_sha"] = state.get("positive_sha") or fixture_commit(
        state["tag"],
        state["negative_sha"],
        {
            KERNEL_PATH: kernel,
            RFC_PATH: RFC.replace("Status: Accepted", "Status: Draft"),
        },
        "test: restore kernel fixture and mark RFC draft",
        True,
    )
    save()
    repo_api(REPO, f"pulls/{state['pr']}", "PATCH", {"body": body})
    print("Repaired PR", state["pr"])


def dco_fixture(signed=False):
    require_actor()
    if signed and "unsigned" not in state:
        raise SystemExit("Capture unsigned failure before publishing a signed correction")
    kind = "corrected" if signed else "unsigned"
    branch = state["tag"] + "-" + kind
    if kind + "_pr" in state:
        print("Existing", kind, "PR", state[kind + "_pr"])
        return
    state[kind + "_sha"] = state.get(kind + "_sha") or fixture_commit(
        branch,
        state["base"],
        {"fixtures/unsigned-test.txt": "Synthetic DCO acceptance fixture.\n"},
        "test: exercise commit sign-off",
        signed,
    )
    save()
    state[kind + "_pr"] = create_pr(branch, TESTING + f"\nRefs #{state['issue']}\n")
    save()
    print("DCO " + kind + " PR", state[kind + "_pr"])


def main():
    action = opt.command
    if action == "start":
        return start()
    if not state:
        raise SystemExit("Run start to initialize state first")
    if action == "assign":
        return assign()
    if action == "repair":
        return repair()
    if action == "unsigned":
        return dco_fixture()
    if action == "correction":
        return dco_fixture(True)
    if action == "verify-correction":
        return assert_checks(
            state["corrected_pr"],
            {
                VALID + "dco": "SUCCESS",
                META + "policy": "SUCCESS",
                META + "title": "SUCCESS",
            },
            ["All contribution checks pass."],
            "corrected",
        )
    if action == "verify-negative":
        assert_checks(
            state["pr"],
            {
                VALID + "dco": "SUCCESS",
                VALID + "research": "FAILURE",
                META + "policy": "FAILURE",
                META + "title": "SUCCESS",
            },
            (
                ["Link an issue assigned to you", "GPU results"]
                if state["mode"] == "second-account"
                else ["GPU results"]
            ),
            "negative",
        )
        return
    if action == "verify-repair":
        return assert_checks(
            state["pr"],
            {
                VALID + "dco": "SUCCESS",
                VALID + "research": "SUCCESS",
                META + "policy": "SUCCESS",
                META + "title": "SUCCESS",
            },
            ["All contribution checks pass."],
            "repaired",
        )
    if action == "verify-unsigned":
        return assert_checks(
            state["unsigned_pr"],
            {
                VALID + "dco": "FAILURE",
                META + "policy": "SUCCESS",
                META + "title": "SUCCESS",
            },
            ["git rebase --signoff"],
            "unsigned",
        )
    if action == "verify-identity":
        if not opt.label_run:
            raise SystemExit("Pass the ID of a completed sandbox label sync with --label-run")
        job = gh(
            "run",
            "view",
            opt.label_run,
            "-R",
            REPO,
            "--json",
            "status,conclusion,event,workflowName,url,jobs",
        )
        result = json.loads(job)
        if result["conclusion"] != "success" or result["workflowName"] != "governance-labels":
            raise SystemExit("Supply a successful sandbox governance-labels run")
        logs = [
            gh(
                "run",
                "view",
                opt.label_run,
                "-R",
                REPO,
                "--job",
                str(j["databaseId"]),
                "--log",
            )
            for j in result["jobs"]
            if j.get("conclusion") == "success"
        ]
        if not any("Interim identity: repository workflow token" in log for log in logs):
            raise SystemExit("Label run has no interim mode evidence")
        pr, checks = pull_checks(state["pr"])
        cases = {}
        for name in [
            VALID + "dco",
            VALID + "research",
            VALID + "unsafe-scope",
            META + "assessment",
        ]:
            item = checks[name]
            url = item["detailsUrl"]
            if item[
                "conclusion"
            ] != "SUCCESS" or "Interim identity: repository workflow token" not in job_log(url):
                raise SystemExit("No positive interim identity proof for " + name)
            cases[name] = url
        state["interim_evidence"] = {"labels": result["url"], "jobs": cases}
        save()
        print(json.dumps(state["interim_evidence"], indent=2))
        return
    if action == "close":
        if not all(k in state for k in ["negative", "repaired", "unsigned", "corrected"]):
            raise SystemExit("Capture all evidence before closing the synthetic fixtures")
        for key in ["pr", "unsigned_pr", "corrected_pr"]:
            pr = repo_api(REPO, "pulls/" + str(state[key]))
            if pr["head"]["ref"] not in state["branches"] or pr["user"]["login"] != state["actor"]:
                raise SystemExit("Fixture PR identity mismatch")
            repo_api(REPO, "pulls/" + str(state[key]), "PATCH", {"state": "closed"})
        issue = repo_api(REPO, "issues/" + str(state["issue"]))
        if issue["user"]["login"] != state["actor"] or not issue["title"].startswith(
            "Phase 1 synthetic acceptance fixture "
        ):
            raise SystemExit("Fixture issue identity mismatch")
        repo_api(
            REPO,
            "issues/" + str(state["issue"]),
            "PATCH",
            {"state": "closed", "state_reason": "completed"},
        )
        print("Closed synthetic fixtures")


parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument(
    "command",
    choices=[
        "start",
        "verify-negative",
        "assign",
        "repair",
        "verify-repair",
        "unsigned",
        "verify-unsigned",
        "correction",
        "verify-correction",
        "verify-identity",
        "close",
    ],
)
parser.add_argument(
    "--state",
    type=pathlib.Path,
    required=True,
    help="Path to fixture state JSON, shared between the two consenting operators",
)
parser.add_argument(
    "--label-run", help="Completed live label sync run for the interim identity check"
)
parser.add_argument(
    "--maintainer-probe",
    action="store_true",
    help="Mark supplemental single-identity evidence explicitly. The maintainer probe verifies GPU policy and skips its contributor-only S4 assertion.",
)
opt = parser.parse_args()
state = json.loads(opt.state.read_text()) if opt.state.exists() else {}
main()
