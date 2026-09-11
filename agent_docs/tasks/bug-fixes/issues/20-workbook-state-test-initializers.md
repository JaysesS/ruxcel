# 20: Unit-тесты не собираются после расширения WorkbookState

Type: task
Status: resolved

## Reproduction

Запустить `cargo test --lib --no-run`.

## Expected result

Unit-тесты компилируются вместе с библиотекой.

## Actual result

Три литерала `WorkbookState` в unit-тестах не задают поля `pivot_sources`,
`pivot_renames` и `defaults`, поэтому rustc выдаёт E0063.

## Acceptance criteria

- [ ] Все три test-only инициализатора соответствуют текущей структуре
  `WorkbookState`.
- [ ] `cargo test --lib` проходит без E0063.

## Comments

Создано при исправлении диагностик 2026-09-11.

## Answer

Во все три test-only литерала добавлены `pivot_sources`, `pivot_renames` и
`defaults`; E0063 больше не возникает при компиляции crate. В этом окружении
сборка test binary останавливается только на отсутствии Python development
library при линковке PyO3.
