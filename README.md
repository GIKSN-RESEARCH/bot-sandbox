# Governance bot sandbox

Public synthetic fixtures for GIKSN Research governance automation. No customer data, credentials or private research belongs here.

The `core` and `kernels` crates contain CPU-only fixture functions. They are not implementations of the research projects. The `kernels` directory exists to exercise GPU evidence and unsafe scope policy. Hosted CI never enables a GPU feature or executes GPU code.

The foundation callers will use an immutable central commit. Metadata guidance and scheduled label sync use the repository workflow token. A manual label sync previews its changes by default. To apply them, set `apply` to true. Follow the [Phase 1 runbook](https://github.com/GIKSN-RESEARCH/.github/blob/main/docs/governance/phase-1-runbook.md) and record live scenario evidence before production rollout.

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
RUSTDOCFLAGS="-D warnings" cargo doc --workspace --no-deps
cargo +1.85.0 test --workspace --locked
cargo deny check
```

The sandbox requires an assigned issue for maintainer and contributor PRs. The Phase 1 acceptance runner supports the approved single-account test and a consenting separate fork author. Keep destructive protection and label tests in this repository.

See [live acceptance](ACCEPTANCE.md) for the operator commands and the evidence required for each Phase 1 fixture.
