# 02: Устранить повторные ZIP/XML-проходы при I/O XLSX

Type: task
Status: needs-info
Blocked by: benchmarks/02, 03, bug-fixes/12

## Problem

`WorkbookState::from_xlsx` для каждого Worksheet отдельно открывает ZIP и
читает worksheet XML для links, layout и merges. При сохранении данные из
глобальных HashMap повторно фильтруются по каждому листу, а ZIP переписывается
целиком с default options.

## Goal

После измерения сократить лишние проходы без изменения семантики Workbook IR,
best-effort edit и структуры XLSX.

## Exit criteria

- [ ] Добавлен benchmark многолистовой книги с baseline времени, памяти и
  размера результата.
- [ ] XML листа не распаковывается повторно для независимых readers без нужды.
- [ ] Выбранный метод ZIP-сжатия задан явно и проверен по размеру результата.
- [ ] Изменение не ухудшает round-trip существующих e2e сценариев.

## Blocking questions

- [Fixture, benchmarks/02 Q1](../../benchmarks/issues/02-multisheet-io-benchmark-method.md#q1--многолистовой-fixture).
- [Сжатие, 03 Q1](03-zip-compression-policy.md#q1--сжатие-parts).

Сначала исправить разрешение worksheet parts в bug-fixes/12 и проверить
семантику оптимизируемых сценариев. Замеры размера и скорости ещё не сделаны;
текущие ZIP defaults сами по себе не доказывают регрессию размера.

## Ответы, необходимые для закрытия задачи

- [benchmarks/02 Q1 — I/O fixture](../../benchmarks/issues/02-multisheet-io-benchmark-method.md#q1--многолистовой-fixture).
- [optimization/03 Q1 — ZIP](03-zip-compression-policy.md#q1--сжатие-parts).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
