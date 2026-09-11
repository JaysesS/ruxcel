# 02: Устранить повторные ZIP/XML-проходы при I/O XLSX

Type: task
Status: needs-info
Blocked by: benchmarks/02, 03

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
