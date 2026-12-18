# 85. Предупреждать при открытии книги с внешними подключениями

Type: task
Status: ready-for-agent
Blocked by: 78

## What to build

Распознавать пакет с внешними подключениями и применять общие правила [предупреждений](78-workbook-open-warnings.md) и [best-effort редактирования](../../excel-engine/issues/22-best-effort-edit-warnings.md). Не подключаться к источнику и не интерпретировать его содержимое.

## Проблема и воспроизведение

На `15f43f1` через установленный Python API. Добавить в XLSX `xl/connections.xml` с корнем `connections`, элементом `connection` с `dbPr`, типом содержимого `application/vnd.openxmlformats-officedocument.spreadsheetml.connections+xml` и внутренней связью Workbook типа `http://schemas.openxmlformats.org/officeDocument/2006/relationships/connections`. `open_read_bytes`, `open_edit_bytes`, `open_template_bytes` не выдают предупреждения. То же при `Target="custom/refs.xml"` с соответствующей частью и Override.

## Ожидаемое поведение и Acceptance criteria

- [ ] Для корректных пакетов с обычным и нестандартным путём проверить все шесть вариантов открытия из path и bytes. Проверить использование поддержанного URI, ложную связь с похожим суффиксом, отключение предупреждений, ровно одно предупреждение по умолчанию и прежний контекст имени операции.
- [ ] Проверить чтение значений, сохранность исходного объекта в edit при правке соседней ячейки, ZIP/XML и повторное открытие, а также сочетание с уже распознаваемыми объектами. Не выводить детали подключения в диагностику и не добавлять публичного API.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
