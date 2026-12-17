# 25. Восстановить локальные статические проверки проекта

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Обеспечить воспроизводимый запуск `make lint` в среде разработки и устранить
диагностику отдельных Rust crates на проверяемом коде. Сохранить optional
extras библиотеки и строгость проверок.

## Проблема и воспроизведение

На `9195508` после обычной установки dev-зависимостей mypy в `make lint`
не находит `polars`, импортируемый в `ruxcel.pyi`. С установленным extra
проверка скриптов проходит. Корневые Cargo hooks не проверяют по отдельности
внутренние crates. Для каждого `src/{domain,application,adapters}/Cargo.toml`
выполнить `cargo fmt --manifest-path <manifest> -- --check` и
`cargo clippy --manifest-path <manifest> --locked --all-targets -- -D warnings`.
На `8874e83` есть расхождения rustfmt в application, лишние конверсии String и
замечания type_complexity в domain и adapters.

## Ожидаемое поведение и Acceptance criteria

- [ ] `make lint` проходит с обычной настройкой среды разработки. Не добавлять
  обязательные зависимости пакета и не ослаблять проверку публичных типов.
- [ ] Корневые и отдельные проверки rustfmt и Clippy проходят без подавлений.
  Проверить тесты затронутых crates. Публичный Python API не меняется.
- [ ] Документировать команду подготовки, если она изменилась. Отдельно
  проверить типизацию новых примеров. Не применять строгий mypy к специально
  неверным вызовам, исключённым из штатной проверки тестов.

## Контекст

См. [предыдущее исправление lint](12-fix-make-lint.md), [проверки внутренних crates](20-run-all-rust-tests-in-common-gate.md)
и [локальную проверку релиза](../../excel-engine/issues/41-prepare-pypi-release.md).
Код и методику бенчмарков не менять, замеры не запускать.

## Comments
