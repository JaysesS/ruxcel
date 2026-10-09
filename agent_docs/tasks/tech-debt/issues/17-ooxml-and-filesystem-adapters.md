# 17: Перенести XLSX и filesystem в adapters

Type: task
Status: resolved
Blocked by: 14, 16

## Context

`from_xlsx`, serialизация, patching и атомарная запись файла должны быть
конкретными адаптерами. Они преобразуют XLSX и файловые ошибки в типы портов,
но не импортируют PyO3 и не владеют предметными правилами.

## Scope

Реализовать OOXML reader/writer/patcher и filesystem storage как реализации
application-портов. Разместить backend session/provenance рядом с адаптером,
а не в чистом `WorkbookState`.

## Acceptance criteria

- [x] OOXML-adapter не импортирует PyO3 и не возвращает `PyResult`/`PyErr`.
- [x] XLSX ↔ domain преобразование и patch metadata изолированы в adapters.
- [x] Сохранение сохраняет текущую атомарность и поведение при ошибке.
- [x] Adapter-интеграционные тесты покрывают создание, чтение, редактирование
  и сохранение representative workbooks.

## Notes

Reader/writer остаются одной подтверждённой XLSX-реализацией; новые backend-ы
не добавляются.
