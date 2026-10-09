# 14: Выделить независимую Workbook IR-модель

Type: task
Status: resolved

## Context

`WorkbookState` сейчас хранит одновременно предметные данные, PyO3-объекты и
OOXML-специфичные сведения о загруженном файле. Простое перемещение структуры
в новый модуль не создаёт независимость: все типы полей должны принадлежать
чистой IR, а backend provenance и живые внешние объекты — нет.

## Scope

Выделить чистую `domain`-модель Workbook: значения ячеек, стили, листы,
таблицы, merges, формульные группы, defaults и границы materialization.
Перенести или заменить все типы, необходимые ей, так, чтобы domain не
импортировал crate root, PyO3, ZIP/XML, файловую систему или XLSX-библиотеки.
OOXML source/patch metadata не входят в `WorkbookState`.

## Acceptance criteria

- [ ] `WorkbookState` и все типы его полей принадлежат domain либо стандартной
  библиотеке; в domain нет зависимостей от PyO3 и конкретных backend-ов.
- [ ] Backend-specific provenance и patch metadata вынесены из IR с сохранением
  достаточной информации для последующего OOXML-адаптера.
- [ ] Чистая IR компилируется и тестируется без линковки Python.
- [ ] Публичный Python API не меняется.

## Notes

Не переносить операции и I/O в рамках этой задачи: это следующие инкременты.

## Answer

Чистый `WorkbookState` и его value-типы перенесены в `src/domain/`; OOXML provenance, patch-журнал и operation log находятся в `WorkbookSession`. Публичный Python API сохранён. Независимый `src/domain` crate тестируется без Python linker.
