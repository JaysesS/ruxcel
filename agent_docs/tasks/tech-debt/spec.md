# Ruxcel technical debt

Status: resolved

## Problem Statement

Python users need examples that work with the installed library. Maintainers
need current information on code readiness and verification. Outdated statuses
or dependencies can lead to repeating completed work or benchmarking an
unverified version.

## Solution

Maintain documentation, examples and the issue tracker alongside the public
contract. For each issue, identify a verifiable outcome, required decisions
and technical dependencies. Distinguish audit findings from recommendations.

## User Stories

1. As a Python user, I want to go from installation to my first XLSX file so I can check the library on my machine.
2. As a report author, I want runnable examples of creation, reading, editing and rendering so I can use the supported API.
3. As a reader, I want to follow a link from an example to a method description to check valid arguments and errors.
4. As a maintainer, I want the build to run the exact example readers see so I can catch outdated calls.
5. As a developer, I want to see open issues and direct dependencies so I can choose available work.
6. As the owner, I want to distinguish reproduced bugs from hypotheses based on reading code so I can assess release risks.
7. As a reviewer, I want to match requirements to checks and results so I can assess a specific revision.
8. As a maintainer, I want decisions from discussions recorded with their issues so I can reuse existing answers.

## Implementation Decisions

- English guides cover the implemented API. Generate the reference from
  documented signatures. Display and run each example from the same source.
- Keep the Workbook IR and public model independent of Python bindings,
  backend implementations and file I/O during internal changes.
- Each issue has its own acceptance criteria. Owner decisions, implementation,
  measurement and publication have distinct outcomes. Verify each stage
  independently.

## Testing Decisions

- Use the existing docstring checks and strict site build. Run guide examples
  against the installed package in a temporary directory and verify observable
  results through the public API.
- Check tracker links, statuses, dependency targets, cycles and consistency
  between maps and issues. Ensure the acceptance criteria for a stage never
  require results from a later stage.

## Out of Scope

Site deployment, PyPI publication and changes to the Excel Engine contract.
Track regressions and performance experiments under their own features.

## Review recommendations

When changing range operations, consider preparing the Formula group index
in a single Workbook mutation path shared by the Python API methods.
Operations must enforce the same protections and preserve the remaining
formulas even if the user has never read `Cell.formula`.
See the [open issue](issues/31-architecture-refactoring.md) for details
and verification criteria.

The [Python API](../../../src/lib.rs) handles totals, styles and column
formats similarly when creating and changing a Table. Before extracting
shared code, compare the rules for new and existing Tables, including when
inputs are validated and how errors trigger rollback. These are maintenance
recommendations. Acceptance requires behavioral checks. The layer structure
can stay as it is.

When extending Formula cache type coverage, put the input, expected Python
value and expected XML in a single table of test cases. Currently each change
requires three edits to `test_formula_cache_accepts_scalar_subclasses`.
Check both representations for every new address.
