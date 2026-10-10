# 21: Вынести сортировку Excel Table из Python-адаптера

Type: task
Status: resolved
Blocked by: None

## What to build

Сортировка Excel Table выполняется в domain/application-сценарии, а Python
API передаёт параметры и преобразует ошибки. Поведение сортировки новой и
открытой Workbook сохраняется.

## Evidence

Правило сравнения ключей, перестановка строк и прямые изменения Workbook IR
сейчас находятся в PyO3-модуле. Это противоречит принятому критерию
завершённого cutover: Python-слой содержит только преобразование внешних
типов/ошибок и вызывает application-сценарии. Ошибка стилей открытой Table
зафиксирована отдельно в bug-fixes/25.

## Blocked by

bug-fixes/25 resolved: корректное поведение открытой Table зафиксировано регрессионной проверкой.

## Acceptance criteria

- [x] Правила сортировки проверяются Rust unit-тестами без Python и OOXML.
- [x] Python API делегирует сортировку в application/domain и сохраняет типы
  ошибок, порядок строк, direct styles, формулы и links.
- [x] E2E сортировки новой и открытой Table проходят без изменения контракта.

## Answer

Сортировка вынесена в `domain::table_sort` и вызывается через `application::table_sort_service`. OOXML-адаптер обновляет патчи открытой книги, а Python-слой делегирует вызов и преобразует ошибку в `ValueError`. Rust unit-тесты покрывают ключи сортировки и перенос значений, direct styles, формул, кэшей и links; Python E2E проверяет новый и открытый Workbook и отказ на формуле в ключе.

## Comments
