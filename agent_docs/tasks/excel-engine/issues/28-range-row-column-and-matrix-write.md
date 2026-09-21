# 28: Range и запись row/column/matrix

Type: task
Status: resolved
Blocked by: none

## What to build

Пользователь может записать строки, колонки и матрицы через Range API, а библиотека фиксирует входные данные на момент вызова.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Range и массовая запись», и [глоссарий Ruxcel](../../../CONTEXT.md). Batch-операции создают один WriteBlock, сохраняют порядок вызовов и не должны зависеть от последующей мутации пользовательского ввода.

## Acceptance criteria

- [x] `write_row`, `write_column` и `write_matrix` создают ожидаемые ячейки после round-trip.
- [x] Последующая мутация переданного списка не меняет запланированный результат.

## Предыдущая реализация

`Worksheet.write_row()`, `write_column()` и `write_matrix()` фиксируют входные scalar-значения при вызове, валидируют matrix и сериализуют их через Workbook IR.

## Аудит 2026-09-11

Batch snapshot реализован, но запись eager (src/lib.rs:5538), WriteBlock отсутствует; Range.merge отсутствует. Общий batch scalar converter (:4929) не принимает date/datetime и ExcelError вопреки общему scalar contract; Formula/Link зависят от новых value objects.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Comments

### Решения владельца — 2026-09-21

- WriteBlock materialize целиком при первом пересекающемся Cell-read,
  пересекающейся mutation, `commit()` или сериализации.
- `Range.merge()` и `Range.unmerge()` входят в scope и делегируют проверенную
  merge-семантику Worksheet.
- После реализации добавить reproducible benchmark `write_matrix → to_bytes`
  для matrix 1000×20 с median времени, peak RSS и размером XLSX, но он не
  является blocking acceptance criterion этой задачи.

## Answer

Batch-записи фиксируются как WriteBlock и materialize целиком перед
пересекающимся чтением или mutation, commit и сериализацией. Batch scalar
contract включает date, datetime, Formula, Link и ExcelError. Range поддерживает
merge и unmerge; snapshot и round-trip проверены через установленный пакет.

## Checks

- `cargo check`
- `uv run pytest tests/e2e/test_installed_workbook.py tests/e2e/test_installed_typing.py -q`
- `uv run pytest -q`
