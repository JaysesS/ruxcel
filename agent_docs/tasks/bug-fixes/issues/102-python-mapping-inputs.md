# 102. Принимать Mapping согласно аннотациям Python API

Type: task
Status: ready-for-agent
Blocked by: 60, 68

## What to build

Согласовать приём объектов Mapping в конструкторе TableSpec, его свойствах и Template.render с существующими аннотациями. Проверить остальные публичные точки приёма Mapping. Не сужать контракт до dict.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. Передать `MappingProxyType({'A':'sum'})` как totals в TableSpec, `UserDict({'A':'0.00'})` как column_formats либо `MappingProxyType({'x':'hi'})` в Template.render. Возникает TypeError, требующий dict, хотя `ruxcel.pyi` обещает Mapping.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить read-only и изменяемый Mapping, конструктор и свойства, подстановку, типизацию и сохранность snapshot. Проверить обычный dict, named_styles и смежные вызовы.
- [ ] Проверить неверные типы, значения и ключи, исключения до изменения состояния, повторный вызов после ошибки. Не принимать последовательность пар как Mapping.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
