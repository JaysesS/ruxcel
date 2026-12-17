# 63. Читать полный URL с фрагментом и подпись Link

Type: task
Status: ready-for-agent
Blocked by: 44

## What to build

Сохранять полный внешний URL, фрагмент и отличающуюся от URL подпись при чтении `Link`. Использовать одинаковое разрешение ссылок в обычной и потоковой ветвях без построения Workbook IR в потоке. Сохранить принятую интерпретацию location без связи для внутренних переходов.

## Проблема и воспроизведение

На `0d9790f` через установленный Python API. В новой Workbook записать в `Report!A1` значение `Link('https://example.com/doc?id=1&x=2#section', 'label')`. В XML writer записывает URL до `#` в Target связи, а `section` в `hyperlink/@location`. После `to_bytes()` обычное чтение, редактирование и поток с `metadata=True` возвращают `section` вместо URL. `BatchCell.link.display_text` возвращает `None`. При записи через патчер Target содержит весь URL и пропадает только подпись в потоке.

## Ожидаемое поведение и Acceptance criteria

- [ ] Сверить `cell.value`, `link.url` и `link.display_text` для новой и изменённой книги, `open_read`, `open_edit` и потока по path и bytes. С `metadata=False` читается отображаемый текст.
- [ ] Проверить отдельные Target и location, полный URL с `#` в Target, обычный URL без фрагмента, `&`, подпись и её отсутствие, исходную внутреннюю ссылку только с location. Не дублировать `#`. Сохранить перенос ссылок при вставке строк.
- [ ] Проверить ZIP/XML и повторное сохранение. Учитывать префиксы SpreadsheetML и relationship ID как в [44](44-self-closing-sheet-data.md). Не вводить новый публичный синтаксис Link.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
