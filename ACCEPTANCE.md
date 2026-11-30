# Live Phase 1 acceptance

Use Python 3.9+ and GitHub CLI. A consenting contributor uses their own GitHub login and a personal fork of `GIKSN-RESEARCH/bot-sandbox`. A maintainer uses their own login for assigning the issue, inspecting Actions runs and verifying the result. Both can work from separate machines. Exchange only the latest state JSON, which records public issue numbers, PR numbers, branch names and evidence. Use a state file outside the repository.

Before each run, use `gh api user -q .login` to check the active identity. A contributor who needs a fork can use `gh repo fork GIKSN-RESEARCH/bot-sandbox --clone=false`. The contribution commands create commits with that account's public GitHub noreply email. The `start`, `repair` and `correction` commands add that contributor's DCO sign-off. The `unsigned` command intentionally omits it. Every fixture PR starts as a draft and stays a draft through closure.

Run the following steps on a bot release. The maintainer first runs `python3 scripts/phase1_preflight.py` and checks that the metadata and label writers are enabled and the App credentials are absent. If GitHub requests approval to run a fork workflow, review its diff and approve the read-only run. Set `evidence=/tmp/giksn-sandbox-phase1.json` on each participating machine. For each command below use `python3 scripts/phase1_acceptance.py COMMAND --state "$evidence"`. Wait until the listed checks reach their expected conclusions before continuing. If a check is pending, repeat the verification command with the same state file.

| Operator | Command | What it does |
| --- | --- | --- |
| Contributor | `start` | Opens an issue and an unlinked signed PR that changes the synthetic kernel and marks a Request for Proposal (RFP) Accepted without a decision |
| Maintainer | `verify-negative` | Requires failed policy and research checks, a successful DCO check, the missing Decision diagnostic and one bot comment naming both the issue fix and GPU evidence fix. Covers S4, S6 and S13 |
| Maintainer | `assign` | Assigns the fixture issue to its contributor |
| Contributor | `repair` | Links the assigned issue, marks the RFP Draft and restores the synthetic kernel to its base content |
| Maintainer | `verify-repair` | Requires successful checks on the new head and verifies that the original bot comment was updated in place |
| Contributor | `unsigned` | Opens a second draft containing an unsigned commit |
| Maintainer | `verify-unsigned` | Requires DCO failure and the sign-off recovery command in the bot comment. Covers S5 |
| Contributor | `correction` | Publishes a signed replacement with the same content on a fresh branch |
| Maintainer | `verify-correction` | Requires successful DCO, title and policy checks on the replacement SHA |
| Maintainer | `verify-identity --label-run RUN_ID` | Reads successful validation, metadata and label job logs and requires repository workflow token identity. Use a completed `governance-labels` run from this sandbox. Covers the PR side of S21 alongside the live label scenario |
| Maintainer | `close` | Closes the three fixture PRs and tracking issue after the assertions pass. The state file retains the public evidence links |

For the approved single-account run, the maintainer uses `start --same-account` on the upstream sandbox. Its local policy requires an assigned issue for the maintainer as well. The runner labels this evidence `single-account` and checks the same issue, sign-off, GPU and RFP outcomes. Independent fork-author verification is deferred. Use the [central rollout runbook](https://github.com/GIKSN-RESEARCH/.github/blob/main/docs/governance/phase-1-runbook.md) for direct-push refusal, merge queue proof and label recovery.
