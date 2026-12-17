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

```bash
uv sync
```

Команда устанавливает сам проект в editable-режиме и зависимости из группы
`dev`. Для адаптеров DataFrame установите нужный extra, например
`uv sync --extra pandas`; доступны `arrow`, `pandas` и `polars`.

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

Нативный wheel нужно собирать на каждой целевой платформе: расширение Rust не
переносимо между ОС и архитектурами. В имени
`ruxcel-0.1.0-20260908-cp314-cp314-linux_x86_64.whl` компоненты означают:

- `0.1.0` — версия пакета из `Cargo.toml`;
- `20260908` — build tag (дата или номер пересборки), а не версия пакета;
- `cp314-cp314` — CPython 3.14 и его ABI;
- `linux_x86_64` — ОС и архитектура wheel.

Для Linux x86_64 с установленным `python3.14` соберите нативный wheel и
добавьте build tag:

```bash
uv tool run --from 'maturin>=1.9.4,<2' maturin build --release \
  --interpreter python3.14 --compatibility linux --out dist/linux-x86_64
uv tool run --from wheel wheel tags --remove --build 20260908 \
  dist/linux-x86_64/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
```

В результате будет создан
`dist/linux-x86_64/ruxcel-0.1.0-20260908-cp314-cp314-linux_x86_64.whl`.
Не переименовывайте wheel вручную: build tag должен быть записан и во
внутренние метаданные `WHEEL`.

Повторите сборку в нативном окружении каждого target-а. Тег платформы задаёт
сборочная среда; не подменяйте его вручную.

| Target | Где собирать | Пример platform tag |
|--------|--------------|---------------------|
| Linux x86_64 | Linux x86_64 с CPython 3.14 | `linux_x86_64` |
| Linux aarch64 | Linux aarch64 с CPython 3.14 | `linux_aarch64` |
| macOS x86_64 | macOS x86_64 с CPython 3.14 | `macosx_<min>_x86_64` |
| macOS arm64 | macOS arm64 с CPython 3.14 | `macosx_<min>_arm64` |
| Windows x86_64 | Windows x86_64 с CPython 3.14 | `win_amd64` |

Для macOS и Windows используйте ту же команду `maturin build`, но без
`--compatibility linux`, укажите локальный путь к CPython 3.14 и отдельный
`--out`. Затем передайте созданный wheel в `wheel tags --build <дата>`.
Linux-wheel с тегом `linux_*` предназначен для установки в совместимом
локальном окружении; для публикации в PyPI нужен manylinux/musllinux tag.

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

### Полезные локальные действия

```bash
make lint
```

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
