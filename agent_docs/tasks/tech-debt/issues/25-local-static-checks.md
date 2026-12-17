# 25. Восстановить локальные статические проверки проекта

Type: task
Status: resolved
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

- [x] `make lint` проходит с обычной настройкой среды разработки. Не добавлять
  обязательные зависимости пакета и не ослаблять проверку публичных типов.
- [x] Корневые и отдельные проверки rustfmt и Clippy проходят без подавлений.
  Проверить тесты затронутых crates. Публичный Python API не меняется.
- [x] Документировать команду подготовки, если она изменилась. Отдельно
  проверить типизацию новых примеров. Не применять строгий mypy к специально
  неверным вызовам, исключённым из штатной проверки тестов.

## Контекст

См. [предыдущее исправление lint](12-fix-make-lint.md), [проверки внутренних crates](20-run-all-rust-tests-in-common-gate.md)
и [локальную проверку релиза](../../excel-engine/issues/41-prepare-pypi-release.md).
Код и методику бенчмарков не менять, замеры не запускать.

## Comments

## Answer

На `b25a710` mypy в отдельной dev-среде CPython 3.14 без extras воспроизвёл
`import-not-found` для `polars` в `ruxcel.pyi:11` при проверке пяти примеров.
В группу `dev` добавлен `polars>=1.20`. В `uv.lock` изменены только две записи
для группы `dev`, версия осталась 1.44.2. В метаданных установленного пакета
Polars по-прежнему требуется только для extra `polars`. Подготовка через
`uv sync` и настройки mypy не изменились.

В `application` применён rustfmt и удалено лишнее преобразование ошибки в
тестовом BatchReader. В `adapters` удалены два преобразования String в String
при чтении Pivot. На этой ревизии в `domain` диагностики уже не было.

### Проверки после исправления

- В отдельной среде `UV_PROJECT_ENVIRONMENT=target/t25-dev` прошли
  `uv lock --check --offline`, `uv sync --locked`, `make lint` со всеми hooks
  и `uv run mypy examples/*.py` (5 файлов). После `uv sync --locked --group docs`
  прошёл `make docs` с проверкой docstrings, запуском 5 примеров и строгой сборкой.
- Для корня и отдельно для каждого внутреннего Cargo.toml с `--manifest-path`
  прошли `cargo fmt -- --check` и `cargo clippy --locked --all-targets -- -D warnings`.
  `cargo test --lib --locked` в корне и `cargo test --locked` для внутренних
  crates прошли во всех четырёх случаях (корень 6, domain 27, application 2,
  adapters 20).
- На пересобранном wheel прошёл 41 тест
  `python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or scan_batches'`.
