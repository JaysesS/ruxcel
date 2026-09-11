# 24: Patch Style и named styles

Type: task
Status: resolved
Blocked by: 23

## What to build

Пользователь может безопасно patch-ить immutable Style и применять library-only named styles к Cell и Range.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила `UNSET`, `None`, `Style.apply` и named styles, а также [глоссарий Ruxcel](../../../CONTEXT.md). Named style разрешается в полный Style при применении и не сериализуется как Excel Cell Style.

## Acceptance criteria

- [x] `patch_style` различает отсутствие изменения, reset и частичное изменение вложенных Style values.
- [x] Неизвестный named style завершает операцию KeyError до изменения Workbook.

## Answer

`Style` и вложенный `Font` поддерживают разреженный patch, reset через `None`
и `Style.apply`; Cell применяет named styles, а неизвестное имя даёт KeyError.
