# 01: Обсудить отложенную materialization последовательных write

Type: grilling
Status: needs-info
Blocked by: benchmarks/01

## Goal

Определить, нужна ли реализация `OperationLog` для автоматического объединения
последовательных scalar `write(...)` в WriteBlock до materialization и
сериализации Workbook.

## Known facts

- Публичный контракт уже описывает `base IR + OperationLog`, но текущий код
  сразу materialize каждый `write` в карту ячеек; `commit()` не делает ничего.
- Для готовых последовательностей уже существуют `write_row`, `write_column`
  и `write_matrix`: они уменьшают число переходов Python ↔ Rust, но пока также
  materialize каждую ячейку в карту.
- Первый пользовательский scenario: 1 000 последовательных вызовов
  `write("A1", text="a")`, `write("A2", text="b")`, … в новой Workbook.

## Questions to resolve later

- Сравнить на воспроизводимых benchmark cases: scalar loop, `write_column`,
  `write_matrix` и автоматическое coalescing; измерять время до готовых XLSX
  bytes, peak memory и корректность результата.
- Определить границы coalescing: только соседние cells одного Worksheet,
  разрывы адресов, смешанные aliases/styles, overwrite, clear и чтение Cell
  между операциями.
- Решить, сохраняются ли немедленная видимость и ошибки каждого `write`, и
  когда блок materialize: чтение, `commit()` или `save()`.
- Отдельно оценить новую Workbook и best-effort edit открытого XLSX.

## Exit criteria

- Есть результаты benchmark cases и выбранный публично наблюдаемый контракт.
- После этого задача разбита на реализацию и regression/performance проверки
  либо закрыта как не дающая измеримой пользы.
