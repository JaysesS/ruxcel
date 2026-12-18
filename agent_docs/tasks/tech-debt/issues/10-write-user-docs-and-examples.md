# 10: Написать пользовательскую документацию и исполнимые примеры

Type: task
Status: resolved
Blocked by: none

## What to build

Написать English-only пользовательскую документацию Ruxcel, которая проводит
читателя от установки до создания, чтения, редактирования и шаблонизации XLSX.

## Prerequisite

- [tech-debt/09: Каркас генерируемой API-документации](09-build-generated-api-docs.md) — resolved.

## Agreed

- Основной читатель — пользователь Python API, а не контрибьютор Rust-core.
- Первый путь: установить Ruxcel, создать Workbook, записать данные и сохранить
  XLSX за 5–10 минут.
- Навигация v1: Home, Getting Started, Guides (Create, Read, Edit, Templates),
  Concepts и API Reference.
- Документируется только реализованный публичный API; roadmap и будущий API не
  публикуются.
- Getting Started показывает `pip install ruxcel`; публичная публикация сайта
  ожидает первого релиза пакета в PyPI.
- Основные примеры являются исполнимыми `.py`-файлами и встраиваются в страницы
  без копирования кода.
- Выполнение Python в браузере и XLSX-песочница не входят в scope.

## Scope

- Написать Home с назначением, поддержанными workflows и ссылкой на Getting Started.
- Написать Getting Started с установкой и первым сохраняемым XLSX.
- Написать Guides для Create, Read, Edit и Templates; Template guide использует
  только существующие `Template.compile` и `Template.render`.
- Написать Concepts о Workbook model, cell values, best-effort edit и публично
  значимых ограничениях.
- Хранить основные примеры как самостоятельные Python-файлы и включать их в
  Markdown pages через возможности текущего docs toolchain.
- Запускать примеры автоматически в изолированном временном каталоге как часть
  `make docs`, не сохраняя сгенерированные XLSX в репозитории.

## Acceptance criteria

- [x] Вся согласованная навигация доступна из собранного сайта и написана на English.
- [x] Getting Started выполняет первый пользовательский путь без обращения к
  contributor documentation.
- [x] Каждый Guide содержит цель, исполнимый пример и ссылку на соответствующий API.
- [x] `make docs` выполняет все встроенные Python-примеры и падает при их ошибке.
- [x] Один и тот же example source используется для выполнения и отображения на сайте.
- [x] Страницы не описывают отсутствующий или только запланированный API.

## Comments

## Answer

В английскую навигацию добавлены Getting Started, четыре Guides и Concepts.
Home ведёт к первому XLSX. Руководства ссылаются на конкретные методы
API Reference. Markdown включает пять файлов `examples/*.py` через
`pymdownx.snippets`. Каждый пример проверяет данные через публичный API.

`make docs` запускает каждый файл отдельным процессом установленного Python
с `-I` в собственном временном каталоге, затем строго собирает сайт.
README описывает подготовку через `uv sync --locked --group docs`.
Справочник по-прежнему генерируется из `ruxcel.pyi`.

Проверки на CPython 3.14 и установленной сборке `39f0868` в `target/ruxcel-check`:

- До изменения `make docs` успешно собирал страницу с примером, который
  открывал отсутствующий лист. После изменения такой пример останавливает
  сборку с `ValueError`, а отсутствующий файл — с `SnippetMissingError`.
  В обоих случаях код возврата `make` равен 2.
- `UV_CACHE_DIR=target/check-cache UV_PROJECT_ENVIRONMENT=target/ruxcel-check UV_NO_SYNC=1 make docs`
  прошёл. В HTML проверены 8 страниц, 18 разных ссылок на API и совпадение
  всех пяти блоков с исходниками. Для пяти созданных XLSX отдельно сверены
  ZIP/XML, relationships, типы содержимого и значения ячеек. В репозитории
  не осталось новых XLSX.
- `uv run mypy scripts/run_docs_examples.py examples/*.py` и Ruff через
  `pre-commit run ruff-check` прошли на шести файлах. Pyright в sandbox не
  обнаружил установленный пакет автоматически. При изолированной проверке с
  `extraPaths` на `sysconfig.get_path("purelib")` установленного Python
  ошибок и предупреждений нет.
- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_writes_dates_and_datetimes or template_renders_scalar_placeholders or template_snapshots_batch_writes_and_styles or write_uses_semantic_format_only_when_style_format_is_unset or clear_rejects_table_header_totals_and_crossing_body or add_table_requires_commit_before or excel_table_column_formats_round_trip or workbook_saves_to_path'`
  — 42 passed.

Для проверки использован уже установленный пакет. Установка из PyPI,
публикация сайта и ручная проверка в desktop Excel не выполнялись.

После ревью по ADR 0003 и реализации `2b721f7` в Concepts уточнены запрет
изменения схемы Excel Table, служащей источником Pivot, и последствия
`Worksheet.clear()` для сводных таблиц и их caches. Предупреждение о
неподдерживаемых артефактах описано для открытия книги на редактирование.
Повторная сборка `make docs` прошла со всеми пятью примерами. В HTML
проверены ограничения и ссылка на `Worksheet.clear`.
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or open_edit_warns_for_unsupported_ooxml_artifacts'`
— 29 passed.

Итоговое ревью на `5e56370` выявило два нерабочих примера в спецификации
Excel Engine. На установленном пакете строковый цвет в `Fill` дал
`TypeError`, а `apply_spec` с сохранённым `sort_by` после `write_matrix`
дал `ValueError`. После перехода на `Color.hex`, выбора листа открытой
книги и вызова `wb.commit()` перед сортировкой оба примера прошли.
Временные XLSX под `target/` проверены повторным открытием и через ZIP/XML.
Проверены цвет, жирный шрифт, порядок строк, итоги и удаление таблицы.
В спецификации перечислены методы с `named_styles`. В Concepts и API
Reference уточнено правило `commit()` перед сортировкой через `apply_spec`.

По [B69](../../bug-fixes/issues/69-scalar-numeric-errors.md) описаны
пропуски pandas и поддерживаемые типы Arrow. На pandas 3.1.2 подтверждены
отказ для числового NaN после преобразования `[1, None]` в float64 и Blank
для nullable Float64 с `pd.NA`. На pyarrow 26.0.1 проверены запись Decimal128
и Decimal256 и отказ для числа в Decimal32 и Decimal64.
Для Decimal32 и Decimal64 в 10 проверках с повторным чтением и ZIP/XML
подтверждены заголовок без строк, Blank для `null` и `ValueError` для
чисел, включая ноль после `null`, с сохранением прежних данных при отказе.

`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'apply_spec_moves_totals_below_sorted_body or excel_table_apply_spec_sorts_body_atomically or named_styles_mapping_snapshot or range_applies_named_style or pandas_numeric or unsupported_arrow_schema or dataframe_numeric_error or arrow_record_batch_maps'`
— 66 passed. Прошли `scripts/check_api_docstrings.py`, Ruff и
`mypy --strict ruxcel.pyi tests/e2e/typecheck/valid.py`.
