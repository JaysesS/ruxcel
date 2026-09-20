# 13: Синхронизировать документацию после исправлений bug-fixes

Type: task
Status: resolved

## Goal

Устранить расхождения между закрытыми bug-fixes, их критериями приёмки,
зависимостями открытых задач и сводкой готовности релиза.

## Acceptance criteria

- [x] Закрытые bug-fixes не содержат незавершённых критериев приёмки.
- [x] Открытые задачи не блокируются решённой bug-fixes/19.
- [x] Сводка релиза отражает текущий typing contract и число задач.
- [x] Rust unit tests запускаются без PyO3 `extension-module`.

## Comments

Создано после аудита 2026-09-13.

## Answer

Критерии закрытых bug-fixes, активные зависимости, README и release-readiness
синхронизированы. `extension-module` включается только для Python extension;
Rust unit tests используют `--no-default-features`; perpetual-каталог
bug-fixes остаётся ready-for-agent.

## Checks

- `cargo check --tests`
- `cargo test --lib --no-default-features` — 5 passed
- `cargo build`
- `uv run pytest tests/e2e/test_installed_typing.py` — passed
