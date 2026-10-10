# 24: Shared formula с UTF-8 не вызывает panic

Type: task
Status: resolved

## What to build

Открытие XLSX и `scan_batches` безопасно разворачивают shared formula с
не-ASCII именем Worksheet и сохраняют корректное выражение формулы.

## Evidence

В XLSX с shared formula `='Лист'!B1` вызов `Workbook.open_edit_bytes`
успешен, но последующий `worksheet.write` вызывает
`pyo3_runtime.PanicException: byte index 3 is not a char boundary`.
Преобразователь shared formula проходит UTF-8 строку по байтам и использует
байтовые индексы для срезов `str`. Случай воспроизведён через публичный API;
тот же преобразователь вызывается потоковым reader-ом.

## Blocked by

None — можно начать сразу.

## Acceptance criteria

- [x] XLSX с shared formula, ссылающейся на Worksheet с кириллическим именем,
  открывается и читается потоково без panic.
- [x] Относительные A1-ссылки сдвигаются корректно, а имя Worksheet сохраняется.
- [x] Регрессионные проверки покрывают оба пути чтения и ASCII-контроль.

## Answer

Относительный A1-переводчик проходит UTF-8 по границам символов. Rust unit и Python e2e проверяют кириллицу, ASCII, open-edit и scan_batches.

## Comments
