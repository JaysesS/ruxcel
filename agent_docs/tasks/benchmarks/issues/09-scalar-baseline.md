# 09. Измерить 1 000 последовательных записей Ruxcel

Type: task
Status: ready-for-agent
Blocked by: 01, excel-engine/40

## What to build

На установленном Ruxcel определить стоимость тысячи одиночных записей
по сравнению с пакетной записью тех же данных. Сторонний writer не требуется.

## Acceptance criteria

- [ ] По [I4](../../../../benchmarks/README.md#внутренние-сценарии) записать
  одни и те же строки в A1:A1000 scalar loop, `write_column` и `write_matrix`.
  Подготовить вход вне замера. Включить вызовы API и получение конечных bytes.
- [ ] Новая и открытая Workbook образуют две серии. Указать границы открытия
  и применить одинаковые правила к трём вариантам каждой серии.
- [ ] Сверить координаты, текст, типы и Style в bytes. Записать время, peak RSS
  и размер, приложить raw и команду к
  [optimization/01](../../optimization/issues/01-deferred-write-coalescing.md).
  Объединение scalar writes на этом этапе не реализовывать.

## Comments
