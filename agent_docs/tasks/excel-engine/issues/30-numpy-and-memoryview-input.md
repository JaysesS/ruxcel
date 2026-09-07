# 30: NumPy и memoryview matrix input

Type: task
Status: ready-for-agent
Blocked by: 28

## What to build

Пользователь может записывать поддерживаемые двумерные NumPy и memoryview buffers без необязательного DataFrame extra.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), DataFrame adapters и Implementation Decisions, а также [глоссарий Ruxcel](../../../CONTEXT.md). Поддерживаются только двумерные C-contiguous native-endian buffers с согласованными primitive dtype.

## Acceptance criteria

- [ ] Поддерживаемый buffer записывается как matrix с корректным scalar mapping.
- [ ] Object/string/datetime64, non-contiguous и big-endian inputs завершаются ValueError.
