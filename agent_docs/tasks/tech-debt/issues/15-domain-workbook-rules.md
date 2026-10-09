# 15: Перенести правила Workbook в domain

Type: task
Status: resolved
Blocked by: 14

## Context

После выделения IR доменные операции всё ещё не должны возвращать `PyErr` или
обращаться к XLSX. В это входят write/clear/merge/insert_rows, materialization,
валидация диапазонов и поддерживаемое обновление A1-ссылок.

## Scope

Перенести правила и инварианты Workbook в `domain::operations`,
`domain::formulas`, `domain::limits` и `domain::error`. Преобразование ошибок
в Python-исключения оставить за внешней границей.

## Acceptance criteria

- [ ] Domain operations принимают и возвращают только domain-типы и domain
  errors; в них нет PyO3, I/O, ZIP/XML или reader/writer.
- [ ] Формульный разбор и обновление A1-ссылок имеют независимые unit-тесты.
- [ ] Проверки границ и materialization сохраняют существующую семантику.
- [ ] Тесты domain запускаются без Python linker.

## Notes

Не создавать плагины или обобщения для неподтверждённых операций.

## Answer

Инварианты записи, очистки, merge/unmerge, вставки строк, A1-валидация и
materialization write-blocks перенесены в `src/domain/operations.rs` и
`src/domain/limits.rs`. Python-граница только загружает отложенные OOXML
формульные группы, обновляет provenance и преобразует `DomainError` в
публичные исключения. Независимый domain crate покрыт unit-тестами без Python
linker; сценарии merge/clear/insert_rows проверены e2e.
