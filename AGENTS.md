## Commits

Only the user creates commits. When you finish, suggest one Conventional Commits title using a prefix such as `feat:`, `fix:` or `docs:`.

## Agent skills

### Issue tracker

Track local issues in `agent_docs/tasks/`. See `agent_docs/issue-tracker.md`.
Set `Status: resolved` in the local tracker when you complete an issue.

### Assigning issues to features

Before creating or starting an issue, choose an existing feature, read its
`spec.md` and `map.md`, and check whether an open issue already covers the work.
Record new issues under that feature.

Choose the first matching feature in this order.

1. `bug-fixes` — a reproducible deviation from the public API, specification or expected result.
2. `optimization` — a measurable improvement in time, memory use or XLSX size that preserves observable behavior. Benchmark before implementation.
3. `benchmarks` — methodology, runners or results for comparisons between Ruxcel and other libraries.
4. `excel-engine` — a new user-facing capability or a change to the Workbook, Worksheet, Cell or XLSX behavior contract that does not result from a regression.
5. `tech-debt` — internal simplification, documentation or maintenance without an observable bug or a separate measurable target.

A reproducible bug takes priority over an optimization. Comparative benchmarks
belong in `benchmarks`. If no feature fits, ask the user to decide before creating
a new directory.

### Triage labels

Use the five standard triage statuses in `agent_docs/triage-labels.md`.

### Domain docs

This repository uses a single domain context documented in `agent_docs/`.
See `agent_docs/domain.md`.
