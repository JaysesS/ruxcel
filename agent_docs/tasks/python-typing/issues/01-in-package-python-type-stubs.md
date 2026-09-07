# 01: Встроенный контракт Python-типов

Type: task
Status: resolved
Blocked by: None (can start immediately)

## What to build

Пользователь устанавливает Ruxcel и получает полный typing contract публичного
выпущенного API для mypy и pyright непосредственно из дистрибутива.

## Context

Перед началом полностью прочитать [спецификацию Python Typing](../spec.md),
[глоссарий Ruxcel](../../../CONTEXT.md) и
[ADR-0005](../../../adr/0005-in-package-python-type-stubs.md). Rust API —
источник истины; не добавлять Python runtime-фасад, TypedCell или `as_*`.
Главный test seam — установленный wheel и клиентский Python-код.

## Acceptance criteria

- [x] Установленный дистрибутив содержит stubs и PEP 561-маркер, доступные mypy и pyright.
- [x] Stubs полностью описывают весь текущий публичный runtime API и его factory methods, возвращаемые объекты, enums и typed accessors.
- [x] Каждый typed accessor имеет фактический тип успешного результата; неверный accessor сохраняет существующий runtime `TypeError`.
- [x] `Worksheet.write` допускает ровно один поддерживаемый semantic alias и type checker отклоняет пустой вызов, неизвестный alias и несколько aliases.
- [x] Поддерживаемые pandas, Polars и PyArrow входы объявлены точным union-типом, когда соответствующий runtime API выпущен.
- [x] Строгие проверки mypy и pyright выполняются для установленного wheel и подтверждают как корректные, так и ошибочные сценарии публичного API.

## Answer

Добавлены встроенные stubs `ruxcel.pyi`, PEP 561-маркер и pyright как
dev-зависимость. E2E-клиенты проверяют в изолированно установленном sdist и
wheel публичные типы, допустимые `Worksheet.write` и отклонение неверных
semantic aliases обоими type checker-ами.
