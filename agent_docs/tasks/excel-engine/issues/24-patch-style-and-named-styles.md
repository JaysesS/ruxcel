# 24: Patch Style и named styles

Type: task
Status: needs-info
Blocked by: 23, bug-fixes/04, 47

## What to build

Пользователь может безопасно patch-ить immutable Style и применять library-only named styles к Cell и Range.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила `UNSET`, `None`, `Style.apply` и named styles, а также [глоссарий Ruxcel](../../../CONTEXT.md). Named style разрешается в полный Style при применении и не сериализуется как Excel Cell Style.

## Acceptance criteria

- [ ] `patch_style` различает отсутствие изменения, reset и частичное изменение вложенных Style values.
- [ ] Неизвестный named style завершает операцию KeyError до изменения Workbook.

## Предыдущая реализация

`Style` и вложенный `Font` поддерживают разреженный patch, reset через `None`
и `Style.apply`; Cell применяет named styles, а неизвестное имя даёт KeyError.

## Аудит 2026-09-11

Публичного UNSET нет, reset number_format сбрасывает весь Style (src/lib.rs:1842); Range.set_named_style отсутствует. Нужны согласованные patch/reset/default и named styles на Range.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
