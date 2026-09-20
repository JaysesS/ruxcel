# 18: Date и datetime values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать `date` и `datetime` с согласованной date system, timezone и default number format.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Date system и scalar mapping, а также [глоссарий Ruxcel](../../../CONTEXT.md). Naive datetime трактуется как UTC; serial 60 не представляется Python date и остаётся number.

## Acceptance criteria

- [ ] Date и datetime переживают bytes round-trip с корректными type-specific accessors.
- [ ] Используются правила UTC/default date system и отказы для неподдерживаемых serial/date значений.

## Предыдущая реализация

Date и datetime сериализуются как Excel serial с 1900 date system и number format; aware datetime нормализуется в UTC, а serial 60 остаётся NUMBER.

## Аудит 2026-09-11

Workbook reader использует epoch 1900 и целые секунды (src/lib.rs:2064, :5817), вопреки поддержке 1904 и микросекунд.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Answer

Проверено: date/datetime сохраняют микросекунды, поддерживают 1900 и 1904 date
systems, а serial 60 и выходящие за диапазон serial остаются NUMBER. E2E
проверки этих сценариев прошли для sdist и wheel.
