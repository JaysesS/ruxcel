# 20: Unit-тесты не собираются после расширения WorkbookState

Type: task
Status: resolved

## Reproduction

Запустить `cargo test --lib --no-default-features --no-run`.

## Expected result

Unit-тесты компилируются вместе с библиотекой.

## Actual result

Три литерала `WorkbookState` в unit-тестах не задают поля `pivot_sources`,
`pivot_renames` и `defaults`, поэтому rustc выдаёт E0063.

## Acceptance criteria

- [x] Все три test-only инициализатора соответствуют текущей структуре
  `WorkbookState`.
- [x] `cargo test --lib --no-default-features` проходит без E0063.

## Comments

Создано при исправлении диагностик 2026-09-11.

## Answer

Во все три test-only литерала добавлены `pivot_sources`, `pivot_renames` и
`defaults`; E0063 больше не возникает при компиляции crate. PyO3
`extension-module` вынесен в feature для сборки Python extension; unit tests
запускаются без него и линкуются с Python корректно.

## Checks

- `cargo check --tests`
- `cargo test --lib --no-default-features`
