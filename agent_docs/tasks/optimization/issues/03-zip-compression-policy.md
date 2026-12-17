# 03: Политика ZIP-сжатия переписанных parts

Type: grilling
Status: needs-info
Blocked by: benchmarks/02

## What to build

Выбрать правила ZIP-сжатия для parts, переписанных при сохранении XLSX.

## Blocking question

### Q1 — Сжатие parts

- Использовать ли явный deterministic deflate для переписанных parts,
  сохраняя неизменённые parts без перекодирования?

Рекомендация: да, если round-trip и benchmark подтверждают корректность и
выигрыш; параметры кодирования явно фиксируются в результате замера.

## Acceptance criteria

- [ ] Для принятого [многолистового набора](../../benchmarks/issues/02-multisheet-io-benchmark-method.md)
  записаны разрешённые варианты обработки изменённых и нетронутых parts.
- [ ] Решение Z1 содержит проверки структуры, размера и метода сжатия для
  [02](02-xlsx-io-scan-and-compression.md). Выбор реализации остаётся за
  экспериментом на I5.

## Comments
