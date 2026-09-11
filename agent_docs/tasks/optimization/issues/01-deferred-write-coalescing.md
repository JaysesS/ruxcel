# 01: Обсудить отложенную materialization последовательных write

Type: grilling
Status: needs-info
Blocked by: benchmarks/01

## Goal

Измерить пользу дополнительного объединения соседних scalar `write(...)`
перед materialization и сериализацией Workbook. Обязательные OperationLog,
lazy style-blocks и свёртывание write + named style уже заданы Excel Engine;
их отсутствие исправляется в задачах 28–29 и не зависит от выгоды этой оптимизации.

## Known facts

- Публичный контракт уже описывает `base IR + OperationLog`, но текущий код
  сразу materialize каждый `write` в карту ячеек; `commit()` сбрасывает
  `requires_commit`, разрешая структурные операции, но не materialize журнал.
- Для готовых последовательностей уже существуют `write_row`, `write_column`
  и `write_matrix`: они уменьшают число переходов Python ↔ Rust, но пока также
  materialize каждую ячейку в карту.
- Первый пользовательский scenario: 1 000 последовательных вызовов
  `write("A1", text="a")`, `write("A2", text="b")`, … в новой Workbook.

## Blocking question

[Методика и внутренний scalar baseline, benchmarks/01](../../benchmarks/issues/01-write-benchmark-method.md#q3--внутренний-scalar-baseline).
Дополнительно [бюджет замеров, Q4](../../benchmarks/issues/01-write-benchmark-method.md#q4--бюджет-запусков).

## Исследование после согласования методики

- Сравнить на воспроизводимых benchmark cases: scalar loop, `write_column`,
  `write_matrix` и автоматическое coalescing; измерять время до готовых XLSX
  bytes, peak memory и корректность результата.
- Определить границы coalescing: только соседние cells одного Worksheet,
  разрывы адресов, смешанные aliases/styles, overwrite, clear и чтение Cell
  между операциями.
- Немедленная видимость и валидация каждого write, snapshot входа и порядок
  операций сохраняются: это уже согласованный контракт. Исследование выбирает
  только внутреннюю стратегию, эквивалентную ему.
- Отдельно оценить новую Workbook и best-effort edit открытого XLSX.

## Exit criteria

- Есть результаты benchmark cases с сохранением публично наблюдаемого контракта.
- После этого задача разбита на реализацию и regression/performance проверки
  либо закрыта как не дающая измеримой пользы.

## Ответы, необходимые для закрытия задачи

- [benchmarks/01 Q1 — данные](../../benchmarks/issues/01-write-benchmark-method.md#q1--данные-и-эквивалентность).
- [benchmarks/01 Q3 — scalar baseline](../../benchmarks/issues/01-write-benchmark-method.md#q3--внутренний-scalar-baseline).
- [benchmarks/01 Q2 — результаты](../../benchmarks/issues/01-write-benchmark-method.md#q2--хранение-результатов).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
