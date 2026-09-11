# 03: Политика ZIP-сжатия переписанных parts

Type: grilling
Status: needs-info

## Goal

Выбрать правила ZIP-сжатия для parts, переписанных при сохранении XLSX.

## Blocking question

- Использовать ли явный deterministic deflate для переписанных parts,
  сохраняя неизменённые parts без перекодирования?

## Exit criteria

- Политика сжатия зафиксирована и используется задачей 02.
