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

- [x] Подготовлены валидные созданные, edited и rendered XLSX с formulas,
  Tables, Pivot/sortState, styles, merges и dimensions.
  Проверена структура ZIP/XML и чтение Ruxcel. Приёмка в Excel ещё впереди.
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

## Answer

### Подготовка комплекта 2026-12-18

Проверены установленный Ruxcel 0.1.0, CPython 3.14.0 и код
`24f8e36143288b7c9b8274db538b470ad408b390` с генераторами E46 в рабочем
дереве. [Локальный комплект](../../../../target/desktop-excel-nclu0FYv/)
включает 13 XLSX, чеклист, `SHA256SUMS` и [наблюдения](../../../../target/desktop-excel-nclu0FYv/results.txt).
Файлы в `target/` не входят в Git. Для новой ревизии повторить
[генерацию](../desktop-excel-checklist.md#подготовка-комплекта) из корня
репозитория в новый каталог.

- Четыре отчёта из [E50](../acceptance-matrix.md#входы-для-desktop-excel)
  прошли повторное чтение и проверки связей, формул и разметки. В no-op,
  edited и rendered сохранён синтетический Pivot по Sales с полем Amount,
  двумя записями cache, `refreshOnLoad=1` и сортировкой по убыванию.
  Команда для [исходника Excel](../desktop-excel-checklist.md#контроль-с-исходной-сводной-таблицей-excel)
  опробована только на копии синтетического `noop.xlsx`.
- Три книги [с итогами](../desktop-excel-checklist.md#итоги-table) покрывают
  пять функций, одну и две строки данных, `Amount`, `@Amount`, `FILTER(X)`,
  CR и буквальный `_x000D_`. В двух результатах на основе открытой книги
  формула A3 и Sales A1:A3 сохранены при `dimension=A1:A2`.
  Видимость A3 и итоги после пересчёта требуют Excel. Вопрос о нуле строк
  остаётся в [B53](../../bug-fixes/issues/53-table-without-body.md).
- Три пары [для вставки](../desktop-excel-checklist.md#вставка-целой-строки)
  проверяют диапазон ссылки D3:D5, закрепление, merge и две межлистовые
  формулы. Вариант перед 4 без merge сохраняется. На
  `before-insert-1.xlsx` вызов `insert_rows(4)` внутри C3:C5 дал
  `ValueError`. Для этого случая требуется отдельный эталон Excel.

### Локальные проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'test_desktop_ or test_excel_acceptance_'` с новым `--basetemp` — 10 passed. У всех 13 файлов проверены CRC, отсутствие дублей ZIP, синтаксис XML и SHA-256.
- Та же команда с `-k 'test_desktop_ or test_excel_acceptance_ or totals or subtotal or insert_rows or pivot'` — 395 passed.
- `target/ruxcel-check/bin/python -m mypy --strict tests/e2e/installed/workbook.py` и `target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py` прошли.

E45 и B13 завершены. Ожидаются E50 и ручной прогон на Windows 11 в
актуальном desktop Excel по [протоколу](../desktop-excel-checklist.md#протокол-ручного-прогона).
Исходной сводной таблицы и эталонов вставки из Excel пока нет. Результаты
открытия без восстановления, пересчёта и refresh не получены.
