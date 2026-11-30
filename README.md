# Governance bot sandbox

Public synthetic fixtures for GIKSN Research governance automation. No customer data, credentials or private research belongs here.

The `core` and `kernels` crates contain CPU-only fixture functions. They are not implementations of the research projects. The `kernels` directory exists to exercise GPU evidence and unsafe scope policy. Hosted CI never enables a GPU feature or executes GPU code.

The metadata, label sync and validation workflows use the same immutable commit from the organization’s governance repository. Metadata guidance and scheduled label sync use the repository workflow token. A manual label sync previews its changes by default. To apply them, set `apply` to true. Follow the [Phase 1 runbook](https://github.com/GIKSN-RESEARCH/.github/blob/main/docs/governance/phase-1-runbook.md) and record live scenario evidence before production rollout.

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
RUSTDOCFLAGS="-D warnings" cargo doc --workspace --no-deps
cargo +1.85.0 test --workspace --locked
cargo deny check
```

For contributor policy tests, use an issue assigned to the PR author. The sandbox applies the linked-issue check to maintainers and has no bootstrap exemptions. To test rejection, open a disposable draft PR without an assigned issue.

While the organization has one maintainer, sandbox PRs can enter the merge queue without a second approval. Required checks and conversation resolution still apply. Restore independent review when a second maintainer joins. Run destructive protection and label tests only in this synthetic repository.

The [live acceptance guide](ACCEPTANCE.md) covers the single-account test, the separate fork-author scenario and the evidence required for each fixture.

## Verify label restoration

Use a recent GitHub CLI that returns the run URL for `gh workflow run`. From a maintainer account, run this while `main` is stable and sandbox writers are enabled.

```sh
python3 scripts/acceptance/label_restoration.py --apply --evidence-dir /tmp/giksn-s14-run
```

The fixture applies the label sync, creates a synthetic issue with `documentation` and checks that `area/kernels` is unused before deleting that definition. It verifies the bot reports and restores the definition with matching fields. A second run checks that the same drift issue drops the resolved difference and the sentinel issue keeps its label. Four GitHub default labels remain available for manual review. The script records run IDs and before/after evidence in the chosen directory. Use a new directory for each independent run. Reuse the same directory to resume an interrupted run.
