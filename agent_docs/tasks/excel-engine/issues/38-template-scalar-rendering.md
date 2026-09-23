# 38: Template scalar rendering

Type: task
Status: resolved
Blocked by: 20, 21, 47

## What to build

Пользователь может скомпилировать неизменяемый Template и отрендерить независимый Workbook с typed replacement, interpolation и dotted paths.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Template и [глоссарий Ruxcel](../../../CONTEXT.md). Единственный placeholder даёт typed Excel value; interpolation имеет заданные правила для None/bool/date; Formula placeholders по умолчанию выключены.

## Acceptance criteria

- [ ] Template render возвращает независимый Workbook с корректными scalar replacements и interpolation.
- [ ] Отсутствующий path и malformed placeholder дают ValueError, а лишние context keys игнорируются.

## Предыдущая реализация

`Template.compile()` сохраняет immutable snapshot Workbook IR, а `render()`
возвращает независимую Workbook. Поддержаны `root` dotted paths, typed scalar
replacement, text interpolation, escaped braces, ISO datetime и ValueError для
missing/malformed placeholders. Formula cells не меняются по умолчанию.

## Аудит 2026-09-11

Нет Workbook.open_template/_bytes, настройки formula render и typed Formula/Link replacements. bug-fixes/16 сохраняет package origin и scalar patches для `Template.compile(open_edit)`.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

`Workbook.open_template` and `_bytes` create immutable templates. Scalar render supports typed `Formula` and `Link`; `render_formulas=True` safely renders formula placeholders outside Excel string literals.
