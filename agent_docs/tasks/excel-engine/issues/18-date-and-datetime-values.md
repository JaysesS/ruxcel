# 18: Date и datetime values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать `date` и `datetime` с согласованной date system, timezone и default number format.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Date system и scalar mapping, а также [глоссарий Ruxcel](../../../CONTEXT.md). Naive datetime трактуется как UTC; serial 60 не представляется Python date и остаётся number.

## Acceptance criteria

- [x] Date и datetime переживают bytes round-trip с корректными type-specific accessors.
- [x] Используются правила UTC/default date system и отказы для неподдерживаемых serial/date значений.

## Answer

Date и datetime сериализуются как Excel serial с 1900 date system и number format; aware datetime нормализуется в UTC, а serial 60 остаётся NUMBER.
