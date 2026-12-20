# Ruxcel

Ruxcel — Python-библиотека с Rust-core для создания, чтения и best-effort
редактирования Excel-книг. Публичный API предоставляет `Workbook`,
`ReadWorkbook`, `Worksheet`, `Range` и `Cell`; он не зависит от reader- или
writer-backend-а.

```python
from ruxcel import Workbook

workbook = Workbook.new()
worksheet = workbook.add_worksheet("Report")
worksheet.write("A1", text="Hello, Ruxcel!")
workbook.save("report.xlsx")
```

## Скорость и память

При массовой записи мы сделали упор на скорость создания XLSX.
Ruxcel хранит данные книги в памяти, чтобы после `write_matrix` можно
было прочитать или изменить любую ранее записанную строку и снова
сохранить книгу. Запись порциями сохраняет эту возможность. Потребление
памяти растёт вместе с объёмом данных.

На больших листах пик памяти может быть выше, чем у потоковых режимов
openpyxl `write_only` и XlsxWriter `constant_memory`. Для оценки нагрузки
см. [время записи и пик памяти на одних и тех же входах](benchmarks/results/o20/report.md)
и [условия парного сравнения](benchmarks/results/w1-o20.md).

## Внепроцессные зависимости

Ruxcel работает в процессе Python и не требует БД, брокера или внешнего
сервиса.

| Зависимость | Назначение | Локальный адрес/ресурс | Обязательна | Где настроено |
|-------------|------------|------------------------|-------------|---------------|
| — | Не используется | — | Нет | — |

## Конфигурация

Runtime-параметры и переменные окружения не используются.

| Параметр | Назначение | Обязательный | Значение по умолчанию | Пример |
|----------|------------|--------------|-----------------------|--------|
| — | Не используется | Нет | — | — |

## Локальная разработка

Рабочая директория всех команд — корень репозитория. Нужны Python 3.12+,
Rust 1.83+ и [uv](https://docs.astral.sh/uv/).

### Подготовка

Для проверок нужны компоненты rustfmt и Clippy, а также Node.js для Pyright.
В CI используются Rust 1.88.0, Python 3.14, Node.js 24 и uv 0.8.14.

```bash
rustup component add rustfmt clippy
uv sync --locked --group docs
uv run --no-sync pre-commit install
```

Устанавливаются оба Git hooks, для commit и push. Ruff, mypy, Pyright,
stubs и библиотеки для проверки DataFrame входят в группу `dev`.
При установке Ruxcel пользователям по-прежнему доступны отдельные extras
`arrow`, `pandas` и `polars`.

### Локальная сборка и установка

Собрать текущую версию в wheel и sdist:

```bash
uv build
```

Артефакты появятся в `dist/`. Чтобы проверить установку wheel изолированно
(macOS/Linux):

```bash
uv venv .venv-install
uv pip install --python .venv-install/bin/python dist/ruxcel-*.whl
.venv-install/bin/python -c "import ruxcel; print(ruxcel.__version__)"
```

### Платформенные wheel

Для выпуска 0.1.0 предусмотрены девять сочетаний CPython 3.12, 3.13
и 3.14 с тремя платформами. Для каждой версии Python нужен отдельный wheel.

| Платформа | Архитектура | Тег платформы для публикации |
| --- | --- | --- |
| Linux | x86_64 | `manylinux_<версия>_x86_64` |
| macOS | arm64 | `macosx_<версия>_arm64` |
| Windows | x86_64 | `win_amd64` |

Для локальной установки на Linux x86_64 с CPython 3.14 можно собрать
нативный wheel и задать номер сборки.

```bash
uv tool run --from 'maturin>=1.9.4,<2' maturin build --release \
  --interpreter python3.14 --compatibility linux --out dist/linux-x86_64
uv tool run --from wheel wheel tags --remove --build 20260908 \
  dist/linux-x86_64/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
```

В имени `ruxcel-0.1.0-20260908-cp314-cp314-linux_x86_64.whl`
версия пакета — `0.1.0`, номер сборки — `20260908`. Теги `cp314-cp314`
обозначают интерпретатор и ABI. Команда `wheel tags` записывает номер сборки
также в метаданные `WHEEL`. Не переименовывайте архив вручную.

Собирайте wheel в окружении целевой платформы. Для Linux в наборе
публикации используйте `--compatibility pypi --auditwheel check` и проверьте
тег manylinux. Для Windows и macOS опустите `--compatibility linux`.
Укажите путь к нужному интерпретатору в `--interpreter` и отдельный
выходной каталог в `--out`.

### Тесты

```bash
make test
```

`make test` запускает Rust unit-тесты корневого crate, `domain`, `application`
и `adapters`, затем Python e2e-тесты, включая сборку и установку wheel/sdist
в чистое окружение.

### Документация

```bash
uv sync --locked --group docs
make docs
```

`uv sync` устанавливает проект с Rust-extension и зависимости документации.
После изменения Rust-кода обновите сборку командой
`uv sync --locked --group docs --reinstall-package ruxcel`.

`make docs` проверяет docstrings публичного API, запускает каждый пример из
`examples/` с установленным пакетом в отдельном временном каталоге и собирает
статический сайт в `site/`. Код на страницах берётся из тех же файлов.
Для локального просмотра используйте `uv run --no-sync mkdocs serve`.

### Статические проверки

```bash
uv run --no-sync pre-commit validate-config
uv run --no-sync pre-commit run --files src/domain/limits.rs
uv run --no-sync pre-commit run --all-files --show-diff-on-failure
make lint
```

При commit Ruff проверяет код и форматирование `.py` и `.pyi`, mypy
проверяет типы в строгом режиме. Для Rust запускаются rustfmt и Clippy
с `--locked --all-targets -- -D warnings` для затронутого crate и зависящих
от него crates. У каждого собственный манифест и lock-файл.
Для проверки одного crate выполните, например,
`make lint-rust MANIFEST=src/adapters/Cargo.toml`.

Перед push и в GitHub Actions выполняется полная проверка. Локальный
эквивалент — `make lint`. Она включает все четыре crates, Pyright strict
и `make lint-api`. Последняя команда принудительно пересобирает и устанавливает
расширение, сверяет установленный stub с исходником, запускает mypy.stubtest
из `tests/e2e` вне каталога исходного stub и проверяет поведение значений
по умолчанию. Единственная запись allowlist относится к внутреннему бинарному
модулю maturin `ruxcel.ruxcel`. Его экспорты проверяются через пакет `ruxcel`.
В публичном stub Ruff сохраняет docstrings и явные значения по умолчанию
для генерации справочника (PYI021 и PYI054).

В `tests/e2e/typecheck` каждый отдельный вызов в `invalid.py` должен дать
ошибку на своей строке у обоих анализаторов. В `valid.py` ошибок быть
не должно. Эту пару проверяем на установленном пакете в отдельном каталоге.
Для запуска unit-тестов скриптов и проверок данных без измерений используйте
`PYTHONPATH=benchmarks uv run --no-sync python -m pytest benchmarks/tests scripts/test_check_release.py`.

### Редактор

Для VS Code выберите интерпретатор из `.venv` и расширения Ruff, Pylance и
rust-analyzer. Pyright и Ruff читают `pyproject.toml`. Локальные настройки
`.vscode/settings.json` исключены из Git. Включите `editor.formatOnSave` для
Python и Rust, выберите форматтеры `charliermarsh.ruff` и `rust-lang.rust-analyzer`.
Для диагностики при вводе задайте `ruff.lint.run` равным `onType`. В
`rust-analyzer.linkedProjects` перечислите `Cargo.toml`, `src/domain/Cargo.toml`,
`src/application/Cargo.toml` и `src/adapters/Cargo.toml`. Для проверки при
сохранении задайте `rust-analyzer.check.command` равным `clippy`,
`rust-analyzer.check.allTargets` равным `true` и
`rust-analyzer.check.extraArgs` равным `["--locked", "--", "-D", "warnings"]`.
Исключите из фонового анализа `**/target`, `**/.venv`, `site`, `dist` и `_docs_stubs`.

## Краткая документация

### Entrypoint

- `src/lib.rs`: PyO3-модуль `ruxcel`, реализующий Python API и Rust-core.

### Интерфейсы и контракты

- `ruxcel`: Python-модуль с API для создания, чтения и редактирования XLSX.
- `ruxcel.pyi`: type stubs публичного Python API.
- `py.typed`: маркер встроенной типизации пакета.

### Поток обработки

1. Создайте `Workbook` через `Workbook.new()` или откройте XLSX через
   `Workbook.open_read()` / `Workbook.open_edit()`.
2. Получите `Worksheet`, затем читайте или изменяйте ячейки и диапазоны.
3. Сохраните редактируемый `Workbook` методом `save()` или получите bytes через
   `to_bytes()`.

### Кодовая структура

| Путь | Назначение |
|------|------------|
| `src/lib.rs` | Rust-core и PyO3 bindings |
| `ruxcel.pyi` | Публичные Python type stubs |
| `tests/e2e/` | E2E-проверки пакета, API и установленных дистрибутивов |
| `pyproject.toml` | Python metadata, build backend и зависимости |
| `Cargo.toml` | Rust crate и зависимости |
| `agent_docs/` | Доменная документация, ADR и локальный трекер задач |

### Ограничения и особенности

- Wheel содержит Rust-extension и собирается для конкретной платформы и версии
  Python.
- Редактирование открытых XLSX выполняется best-effort: Pivot tables и
  `sortState` сохраняются, но неподдерживаемые OOXML-артефакты могут вызвать
  предупреждение.
- Пакет ещё не опубликован в PyPI; устанавливайте локально собранный wheel.
