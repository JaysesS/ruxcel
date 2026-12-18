# 83. Учитывать числовые ссылки XML в пространстве имён атрибута связи

Type: task
Status: resolved
Blocked by: 63, 72, 77

## What to build

Распознавать одинаковые URI у атрибутов `r:id` после раскрытия числовых ссылок XML. Переиспользовать проверку URI из [77](77-edited-formula-recalculation.md). Сохранять имя листа и различие между гиперссылкой, URL и подписью. Не принимать чужую схему за поддерживаемую.

## Проблема и воспроизведение

На `1324a7c` через установленный Python API. Записать в Report!A2 внешнюю ссылку `Link("https://example.com/doc", "Document")`. В атрибуте `xmlns:r` листа заменить окончание URI `relationships` на `relat&#105;onships` или `relat&#x69;onships`. После `open_edit_bytes` ссылка становится `TEXT` со значением `Document`. Запись в соседнюю ячейку и повторное открытие не возвращают `LINK`. Такая же замена только в `xl/workbook.xml` приводит к `OSError` с причиной `missing worksheet relationship`. Буквальная форма URI работает.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить буквальную форму и десятичную и шестнадцатеричную ссылки для Workbook и Worksheet. Сверить обычное чтение, edit, template и scan с обоими значениями metadata. Проверить неизменённую книгу, правку соседней ячейки, повторное открытие и XML связей с их целями.
- [x] Проверить потребителей того же валидатора, включая Table, атрибут в чужом пространстве имён и Strict Workbook в пределах поддерживаемых случаев. Не менять грамматику ссылок, сигнатуры и режимы загрузки.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `9a4d1e7` упали 4 из 6 основных случаев. Числовые
ссылки в URI Workbook приводили к `missing worksheet relationship`, в Worksheet
пропадали Link и Table. Обе буквальные формы прошли. С локальным префиксом
`q` и `relation&#115;hips` у `pivotCache` и `pivotTablePart` открытие возвращало
`OSError` для связи кеша и выходного листа соответственно.

`relationship_id` сравнивал исходное значение `xmlns`. Теперь для привязанного
префикса он сначала раскрывает ссылки через `namespace_uri` из [77](77-edited-formula-recalculation.md).
Список поддерживаемых URI и публичный API сохранены.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли все 6 основных
случаев и вся выборка из 301 E2E, включая Strict, Pivot и отказ для чужого URI.
Проверены имя листа, URL и подпись через read, edit, Template.render и оба
режима scan, сохранение без правок, запись B2, повторное открытие и цели
связей Workbook, Link и Table в ZIP/XML.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'namespace or relationship or link or pivot or prefixed_strict_workbook or excel_table_delete or scan_batches'
```

Отдельно в памяти прошли 12 вариантов исходного примера без Table для
обычной и Strict Workbook, включая повторное сохранение. У чужого URI и
при двойном экранировании ссылка осталась TEXT. Оба варианта URI у
`pivotCacheDefinition` дали ожидаемый отказ при `q:id="broken"`.

Прошли 21 Rust-тест adapters, `cargo fmt --check` и Clippy с `-D warnings`
для корня и adapters, `cargo check --locked --offline --lib`, Ruff для
`tests/e2e/installed/workbook.py` и `mypy scripts/*.py` (3 файла).
