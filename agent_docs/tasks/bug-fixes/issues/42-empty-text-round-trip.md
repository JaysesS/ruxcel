# 42. Отличать пустой текст от Blank после сохранения

Type: task
Status: resolved
Blocked by: none

## What to build

Пустая строка сохраняет тип TEXT, `blank=True` и `None` остаются EMPTY. Оба вида сохраняют прямой Style.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать через `write` и `write_row` пустую строку рядом с Blank и числом. В новой книге оба пустых значения пропадают из XML и читаются как EMPTY.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить scalar и matrix, новую и открытую Workbook, чтение и XML.
- [x] Проверить streaming, соседние непустые значения и типы после повторного сохранения.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке [63](63-hyperlink-fragment-and-label.md) на `a677834` запись `Link('https://example.com/doc#section', '')` в новую книгу теряет пустую подпись. Обычное чтение и поток с metadata дают display_text=None, без metadata виден URL. При записи в открытую Workbook пустая подпись сохраняется. Проверить пустую строку как отображаемый текст Link в обеих ветвях, соседние непустые подписи и отсутствие подписи.

После исправления [68](68-template-missing-values.md) при подстановке двух соседних пропусков в `{{ root.x }}{{ root.y }}` с `x=y=None` выражение должно дать пустой текст. В новой Workbook после `render` получается TEXT со значением `''`, но при сохранении A1 отсутствует в XML и после чтения получается EMPTY. Для исходного XLSX, открытого через `open_template_bytes`, текст сохраняется. Добавить проверку writer после render.

## Answer

На `b1775dc` writer новой Workbook пропускал пустую строку или записывал её как Blank со стилем, а пустую подпись Link заменял URL. В открытой Workbook патчер уже сохранял все три случая, включая результат интерполяции двух `None`.

В `src/adapters/ooxml.rs` writer резервирует ячейку с пустым текстом или явной пустой подписью Link и при формировании XML записывает `inlineStr` по значению из Workbook IR. Сохраняются прямой Style и relationship ссылки. У текста без Style временный формат удаляется, чтобы цвет шрифта оставался не задан. Патчер, readers и публичный API не менялись.

После `bash target/ruxcel-rebuild.sh` на установленном wheel CPython 3.14 прошли 50 E2E, включая 8 новых вариантов. Проверены `write`, `write_row`, `write_matrix`, Blank и `None`, соседние значения, cache Formula, Template, Link, оба режима metadata, повторное сохранение и ZIP/XML. Дополнительно проверены книги без sharedStrings и одинаковые адреса на четырёх листах.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'empty_text or empty_and_missing_labels or template_missing_scalar or link_round_trip or link_with_prefixed_shared_strings or read_rich_link_label_and_empty_shared_strings or preserves_formula_cache or distinguishes_empty_formula_cache or full_direct_style_and_formula_cache or worksheet_writes_text or worksheet_returns_blank_cell_view'
cargo test --manifest-path src/adapters/Cargo.toml --offline --locked writes_
```

Прошли 4 Rust-теста, cargo fmt, cargo check адаптеров, штатные Ruff, Clippy и mypy для scripts. При отдельном запуске mypy на исключённом из проверки `workbook.py` остались те же 29 ошибок, что на `b1775dc`. Clippy с `-D warnings` отдельно для адаптеров указал на три неизменённые строки `ooxml.rs` (2523, 2857, 2913).
