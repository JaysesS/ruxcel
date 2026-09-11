# 12: Make lint не проходит

Type: task
Status: resolved

## Goal

Восстановить прохождение `make lint` без ослабления действующих проверок.

## Scope

- Исправить эквивалентные замечания Ruff в `ruxcel.pyi`.
- Исправить эквивалентные замечания Clippy в `src/lib.rs`.

## Exit criteria

- `make lint` завершается успешно.

## Answer

`BatchScanner.__enter__` использует `Self`; пять замечаний Clippy устранены
эквивалентными выражениями. `make lint` проходит полностью.
