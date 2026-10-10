# 07: Согласовать и обеспечить независимость Workbook IR

Type: task
Status: resolved
Blocked by: 19

## Context

Excel Engine Implementation Requirements требует независимости IR/domain от
PyO3, I/O и backend-ов. `WorkbookState` одновременно содержит модель,
`build_xlsx`, `save_to_path`, `from_xlsx` и методы с PyResult
(`src/lib.rs:1885–2173`). Наличие одного файла само по себе не проблема;
расхождение — направление зависимостей модели.

## Решение

Независимый Workbook IR обязателен до 0.1.0; см.
[ADR-0006](../../../adr/0006-independent-workbook-ir-before-first-release.md).

### Целевая декомпозиция

Структура ниже — согласованный ориентир для направления зависимостей; точные
имена файлов можно уточнить при реализации. Это не требование механически
перенести каждый тип в отдельный файл.

```text
src/
├── domain/
│   ├── workbook.rs       # WorkbookState, Worksheet, Cell, Style: чистая IR-модель
│   ├── operations.rs     # write, clear, merge, insert_rows и инварианты модели
│   ├── formulas.rs       # поддерживаемый разбор и обновление A1-ссылок
│   ├── error.rs          # domain errors без PyErr и I/O
│   └── limits.rs         # границы модели и materialization
├── application/
│   ├── workbook_service.rs  # create, open, edit и save как пользовательские сценарии
│   ├── ports.rs             # интерфейсы reader/writer и storage
│   └── types.rs             # команды и результаты операций
├── adapters/
│   ├── ooxml/               # XLSX reader, writer и patcher: XLSX ↔ domain IR
│   ├── python/              # PyO3 API и преобразование ошибок
│   └── filesystem.rs         # bytes и пути файлов
└── lib.rs                    # композиция модулей и регистрация PyO3 API
```

`domain` не зависит от PyO3, ZIP/XML, файловой системы и конкретного
reader/writer. `application` зависит от domain и портов; адаптеры реализуют
порты, вызывают application и переводят внешние типы и ошибки.

## Acceptance criteria
## План реализации

07 — родительская задача. Она закрывается только после 19; каждая дочерняя
задача сохраняет рабочий публичный API и добавляет независимую проверку.

1. [14](14-independent-workbook-domain.md) — чистая IR-модель.
2. [15](15-domain-workbook-rules.md) — инварианты и формульные правила.
3. [16](16-application-workbook-service.md) — application-сценарии и порты.
4. [17](17-ooxml-and-filesystem-adapters.md) — OOXML/filesystem adapters.
5. [18](18-migrate-python-workbook-adapter.md) — миграция PyO3-границы.
6. [19](19-cut-over-independent-workbook-ir.md) — финальное переключение и
   удаление legacy-пути.

- [x] Решение о сроке записано в spec и release gate, без молчаливого
  объявления нынешней структуры соответствующей Clean Architecture.
- [x] Если требование сохранено для v1: domain/IR проверяются без PyO3 и
  конкретных reader/writer; adapters преобразуют внешние входы и ошибки.
- [x] Рефакторинг сохраняет публичное поведение и проходит существующие
  применимые проверки; speculative абстракции не добавляются.

## Notes

Техническая задача остаётся открытой до рефакторинга и независимой проверки
domain/IR.

## Comments

Решение владельца от 2026-09-20: рефакторинг независимого Workbook IR обязателен
до первого production-релиза; см. [ADR-0006](../../../adr/0006-independent-workbook-ir-before-first-release.md).

## Answer

Инкременты 14–19 завершены. Domain/IR и application проверяются без PyO3,
а PyO3 boundary делегирует public scenarios application service; OOXML и
filesystem остаются adapter-реализациями портов.
