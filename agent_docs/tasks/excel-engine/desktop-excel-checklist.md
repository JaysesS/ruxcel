# Desktop Excel release checklist

На 2026-12-17 результаты в репозитории отсутствуют. Для
[задачи 46](issues/46-desktop-excel-acceptance.md) согласованы Windows 11 и
актуальный desktop Excel по [решению 45](issues/45-release-support-matrix.md#comments).
При выполнении заполнить build, дату и исполнителя. Для каждого пункта
дать ссылку на fixture и записать ожидаемое и фактическое поведение.

Для созданного, отредактированного и полученного из Template XLSX вручную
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
| insert_rows, merge перед / внутри / после | — | — | — | не проверено |
| insert_rows, hyperlink перед / внутри / после | — | — | — | не проверено |
| insert_rows, freeze panes перед / внутри / после | — | — | — | не проверено |
