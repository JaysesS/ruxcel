# 38: Template scalar rendering

Type: task
Status: needs-info
Blocked by: 20, 24, 21, bug-fixes/16, 47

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

Нет Workbook.open_template/_bytes, настройки formula render и typed Formula/Link replacements; render теряет package origin (src/lib.rs:1024).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
