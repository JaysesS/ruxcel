# 42. Отличать пустой текст от Blank после сохранения

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Пустая строка сохраняет тип TEXT, `blank=True` и `None` остаются EMPTY. Оба вида сохраняют прямой Style.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать через `write` и `write_row` пустую строку рядом с Blank и числом. В новой книге оба пустых значения пропадают из XML и читаются как EMPTY.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить scalar и matrix, новую и открытую Workbook, чтение и XML.
- [ ] Проверить streaming, соседние непустые значения и типы после повторного сохранения.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке [63](63-hyperlink-fragment-and-label.md) на `a677834` запись `Link('https://example.com/doc#section', '')` в новую книгу теряет пустую подпись. Обычное чтение и поток с metadata дают display_text=None, без metadata виден URL. При записи в открытую Workbook пустая подпись сохраняется. Проверить пустую строку как отображаемый текст Link в обеих ветвях, соседние непустые подписи и отсутствие подписи.

После исправления [68](68-template-missing-values.md) при подстановке двух соседних пропусков в `{{ root.x }}{{ root.y }}` с `x=y=None` выражение должно дать пустой текст. В новой Workbook после `render` получается TEXT со значением `''`, но при сохранении A1 отсутствует в XML и после чтения получается EMPTY. Для исходного XLSX, открытого через `open_template_bytes`, текст сохраняется. Добавить проверку writer после render.
