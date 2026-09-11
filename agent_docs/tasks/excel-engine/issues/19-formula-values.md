# 19: Formula values

Type: task
Status: needs-info
Blocked by: 15, bug-fixes/11, 47

## What to build

Пользователь может записывать и читать Formula expression с optional cached value, не ожидая вычисления внутри Ruxcel.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила Formula и [глоссарий Ruxcel](../../../CONTEXT.md). Cached value не считается актуальным результатом; сгенерированный Workbook должен запросить пересчёт в Excel.

## Acceptance criteria

- [ ] Formula сохраняется как нативная Excel formula и читается через typed accessor.
- [ ] Библиотека не вычисляет formula и не обещает актуальность cached value.

## Предыдущая реализация

Formula сериализуется нативно, читатель восстанавливает expression через `cell.formula`, а вычисление и cached value не выполняются библиотекой.

## Аудит 2026-09-11

Formula хранится как String без cache (src/lib.rs:243), Cell.formula возвращает String (:5994). Нужны Formula value object, ввод и чтение optional cache.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
