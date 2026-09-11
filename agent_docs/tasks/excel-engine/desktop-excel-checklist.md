# Desktop Excel release checklist

Статус на 2026-09-11: **не выполнено**, результаты не записаны.
Работа ведётся в [задаче 46](issues/46-desktop-excel-acceptance.md);
исполнитель и среда ожидают [ответа 45 Q2](issues/45-release-support-matrix.md#q2--desktop-excel).

Для созданного и отредактированного regression XLSX перед выпуском вручную
проверить в desktop Excel:

- файл открывается без repair dialog;
- formulas пересчитываются;
- Pivot tables предлагают refresh и сохраняют источник;
- Tables, styles, merges и dimensions остаются на месте.
- Отдельный fixture: insert_rows перед, внутри и после merges, hyperlinks
  и freeze panes; ожидаемое поведение снято с desktop Excel.

Результат каждой проверки фиксируется здесь со ссылкой из release notes:

| Fixture / сценарий | Ruxcel revision | Excel build / ОС | Дата / исполнитель | Результат |
| --- | --- | --- | --- | --- |
| Созданный XLSX | — | — | — | не проверено |
| Отредактированный XLSX | — | — | — | не проверено |
| Template → rendered XLSX | — | — | — | не проверено |
| insert_rows: перед / внутри / после | — | — | — | не проверено |
