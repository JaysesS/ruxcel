# 10. Измерить многолистовое чтение и сохранение Ruxcel

Type: task
Status: ready-for-agent
Blocked by: 01, 02, excel-engine/40

## What to build

Получить раздельные результаты чтения и сохранения одной книги с тремя листами
на установленном Ruxcel. Сторонний writer не требуется.

## Acceptance criteria

- [ ] Зафиксировать принятые в [02](02-multisheet-io-benchmark-method.md)
  размеры и разметку I5. Проверить контроль, хеш и совместимость с LoadLimits.
- [ ] На неизменном источнике раздельно измерить открытие read и edit,
  сохранение без правок и после одной записи. Для двух последних подготовить
  Workbook вне времени, начинать каждый повтор с нового состояния.
- [ ] Проверить все листы, links, merges, dimensions, изменённую ячейку и
  целостность ZIP/XML. Записать время, peak RSS, размер XLSX при сохранении
  и методы сжатия parts. Отразить timeout/OOM отдельно.
- [ ] Приложить данные к [optimization/02](../../optimization/issues/02-xlsx-io-scan-and-compression.md).
  Не менять ZIP policy в исходной серии.

## Comments
