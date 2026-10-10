# 23: scan_batches теряет anchor shared formula вне выбранных колонок

Type: task
Status: resolved

## What to build

`scan_batches` возвращает формулы из выбранного диапазона колонок, даже если
anchor их shared formula находится левее этого диапазона.

## Evidence

В XLSX с shared formula group A1:B1 обычное чтение и сканирование A:B дают
формулу B1. Сканирование только B выдаёт `ValueError: scan_batches: shared
formula anchor is missing`: фильтр колонок исключает anchor до регистрации
группы. Случай воспроизведён через публичный API в ходе ревью.

## Blocked by

None — можно начать сразу.

## Acceptance criteria

- [x] Сканирование только B в этом сценарии возвращает формулу B1 без ошибки.
- [x] Регрессионная проверка покрывает anchor вне выбранных колонок и обычный
  диапазон, включающий anchor.
- [x] Поток по-прежнему выдаёт только выбранные колонки и соблюдает `BatchConfig`.

## Answer

Scanner регистрирует shared-formula anchor до фильтрации колонок. E2E проверяет B-only, A:B и batch_size=1.

## Comments
