# Local Markdown issue tracker

Keep issues and specifications in `agent_docs/tasks/`.

## File layout

- Use one directory per feature, `agent_docs/tasks/<feature-slug>/`.
- Keep the specification in `spec.md` and the issue map in `map.md`.
- Store each issue in `issues/<NN>-<slug>.md`. Start at `01`. Use the last
  number issued in the map even if closed issues have been removed.
- During cleanup, remove completed dependencies from `Blocked by` and keep
  decisions that still apply in the specification or an ADR.

## Publishing and retrieving issues

When a skill asks you to publish an issue, create its file under the feature's
`issues/` directory. When asked to retrieve an issue, read the supplied path
or look up the issue number in its feature.

## Status and dependencies

- Set `Type:` to `research`, `prototype`, `grilling` or `task`.
- Place `Status:` near the top of the file. Start with a [triage status](triage-labels.md).
  Use `claimed` for work in progress and `resolved` once the work meets the
  acceptance criteria for its scope.
- List dependencies as `Blocked by: NN, NN` within a feature or `feature/NN` across features.
- If the owner's answer blocks implementation, use `needs-info` and link to
  the question. Record technical dependencies in `Blocked by` even when
  no information is missing.
- Reopening an issue leaves completed dependents closed unless their own
  acceptance results are invalidated. Historical dependencies alone cannot
  establish release readiness.
- Append discussion to `## Comments` at the bottom of the issue.

## Working on an issue

Choose the lowest-numbered open issue that is unblocked and unclaimed.
Set `Status: claimed` before starting. On completion, add an `## Answer`
section, set `Status: resolved` and link to the answer from `map.md`.
