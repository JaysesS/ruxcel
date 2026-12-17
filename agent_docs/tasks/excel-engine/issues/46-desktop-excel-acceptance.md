# 46: Выполнить приёмку в desktop Excel

Type: task
Status: ready-for-human
Blocked by: 45, bug-fixes/13, 50

## What to build

Зафиксировать фактическую совместимость release candidate в desktop Excel по
Testing Decisions, включая поведение `insert_rows`.

## Среда приёмки

Ручной прогон выполняется на Windows 11 с актуальным desktop Excel. Имя
исполнителя и точный build заранее не фиксируются; исправления кода остаются
техническими зависимостями до ручного прогона.

## Acceptance criteria

- [ ] Подготовлены валидные созданные, edited и rendered XLSX с formulas,
  Tables, Pivot/sortState, styles, merges и dimensions.
- [ ] Записаны версия библиотеки/ревизия, Windows 11, fixture и дата.
- [ ] Открытие без repair dialog, пересчёт formulas и refresh Pivot проверены
  по [checklist](../desktop-excel-checklist.md).
- [ ] Отдельный fixture фиксирует вставку строк перед, внутри и после merge,
  hyperlink и freeze panes; поведение библиотеки сверено с Excel.
- [ ] Каждый пункт имеет результат и ссылку на fixture; обнаруженные
  расхождения заведены в bug-fixes до закрытия приёмки.

## Notes

Эталонные действия в Excel и входные книги можно подготовить заранее.
Финальную приёмку проводить после [50](50-code-acceptance.md). При исправлении
дефекта повторить затронутые пункты и явно указать новую ревизию.


Наличие checklist и синтетический XML fixture не означают выполненную ручную
проверку. Результатов такого прогона на 2026-09-11 в репозитории нет.

## Comments
