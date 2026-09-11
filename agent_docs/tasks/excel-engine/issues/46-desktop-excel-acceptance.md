# 46: Выполнить приёмку в desktop Excel

Type: task
Status: needs-info
Blocked by: 45, bug-fixes/13, bug-fixes/14, bug-fixes/15, bug-fixes/16

## Goal

Зафиксировать фактическую совместимость release candidate в desktop Excel по
Testing Decisions, включая поведение `insert_rows`.

## Blocking question

Исполнитель и среда: [45, Q2](45-release-support-matrix.md#q2--desktop-excel).
После ответа задача становится `ready-for-human`; исправления кода остаются
техническими зависимостями до ручного прогона.

## Acceptance criteria

- [ ] Подготовлены валидные созданные, edited и rendered XLSX с formulas,
  Tables, Pivot/sortState, styles, merges и dimensions.
- [ ] Записаны версия библиотеки/ревизия, Excel build, ОС, fixture и дата.
- [ ] Открытие без repair dialog, пересчёт formulas и refresh Pivot проверены
  по [checklist](../desktop-excel-checklist.md).
- [ ] Отдельный fixture фиксирует вставку строк перед, внутри и после merge,
  hyperlink и freeze panes; поведение библиотеки сверено с Excel.
- [ ] Каждый пункт имеет результат и ссылку на fixture; обнаруженные
  расхождения заведены в bug-fixes до закрытия приёмки.

## Notes

Наличие checklist и синтетический XML fixture не означают выполненную ручную
проверку. Результатов такого прогона на 2026-09-11 в репозитории нет.

## Ответы, необходимые для закрытия задачи

- [45 Q2 — desktop Excel](45-release-support-matrix.md#q2--desktop-excel).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
