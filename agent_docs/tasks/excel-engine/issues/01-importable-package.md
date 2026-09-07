# 01: Импортируемый пакет ruxcel

Type: task
Status: resolved
Blocked by: None (can start immediately)

## What to build

Пользователь может установить проект локально и выполнить `import ruxcel`, получив публичную версию пакета.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [глоссарий Ruxcel](../../../CONTEXT.md) и [ADR-0001](../../../adr/0001-full-excel-engine-in-first-release.md). В этом репозитории ещё нет исходной реализации или test suite; соблюдать требования спецификации к `uv`, `maturin` и PyO3.

## Acceptance criteria

- [x] Локальная установка делает `import ruxcel` доступным в чистом Python-окружении.
- [x] Пакет предоставляет публичную версию, пригодную для метаданных дистрибутива.

## Answer

Добавлен минимальный PyO3-пакет, собираемый `maturin` через `uv`. E2E-тест
устанавливает wheel в чистое окружение и проверяет `import ruxcel` и совпадение
`ruxcel.__version__` с metadata дистрибутива.
