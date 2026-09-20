# 07: Согласовать и обеспечить независимость Workbook IR

Type: task
Status: ready-for-agent

## Context

Excel Engine Implementation Requirements требует независимости IR/domain от
PyO3, I/O и backend-ов. `WorkbookState` одновременно содержит модель,
`build_xlsx`, `save_to_path`, `from_xlsx` и методы с PyResult
(`src/lib.rs:1885–2173`). Наличие одного файла само по себе не проблема;
расхождение — направление зависимостей модели.

## Решение

Независимый Workbook IR обязателен до 0.1.0; см.
[ADR-0006](../../../adr/0006-independent-workbook-ir-before-first-release.md).

## Acceptance criteria

- [ ] Решение о сроке записано в spec и release gate, без молчаливого
  объявления нынешней структуры соответствующей Clean Architecture.
- [ ] Если требование сохранено для v1: domain/IR проверяются без PyO3 и
  конкретных reader/writer; adapters преобразуют внешние входы и ошибки.
- [ ] Рефакторинг сохраняет публичное поведение и проходит существующие
  применимые проверки; speculative абстракции не добавляются.

## Notes

Техническая задача остаётся открытой до рефакторинга и независимой проверки
domain/IR.

## Comments

Решение владельца от 2026-09-20: рефакторинг независимого Workbook IR обязателен
до первого production-релиза; см. [ADR-0006](../../../adr/0006-independent-workbook-ir-before-first-release.md).
