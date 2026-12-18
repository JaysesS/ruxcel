# 50. Завершить код библиотеки и автоматическую проверку перед замерами

Type: task
Status: ready-for-agent
Blocked by: 49, bug-fixes/27, bug-fixes/28, bug-fixes/29, bug-fixes/30, bug-fixes/31, bug-fixes/32, bug-fixes/33, bug-fixes/34, bug-fixes/35, bug-fixes/36, bug-fixes/37, bug-fixes/38, bug-fixes/39, bug-fixes/40, bug-fixes/41, bug-fixes/42, bug-fixes/43, bug-fixes/44, bug-fixes/45, bug-fixes/46, bug-fixes/47, bug-fixes/48, bug-fixes/49, bug-fixes/50, bug-fixes/51, bug-fixes/52, bug-fixes/53, bug-fixes/54, bug-fixes/55, bug-fixes/56, bug-fixes/58, bug-fixes/59, bug-fixes/60, bug-fixes/61, bug-fixes/62, bug-fixes/63, bug-fixes/64, bug-fixes/65, bug-fixes/66, bug-fixes/67, bug-fixes/68, bug-fixes/69, bug-fixes/70, bug-fixes/71, bug-fixes/72, bug-fixes/73, bug-fixes/74, bug-fixes/75, bug-fixes/76, bug-fixes/77, bug-fixes/78, bug-fixes/79, bug-fixes/80, bug-fixes/81, bug-fixes/82, bug-fixes/83

## What to build

Для конкретной ревизии составить таблицу «сценарий → fixture → проверка →
результат» по [матрице Engine](../spec.md#матрица-scope-и-приёмки). Закрыть
работы над кодом v1 до первого нового замера. Задачи 34 и 40 сохраняют
итоговую приёмку, 46 отвечает за desktop Excel. Нужные для 46 эталонные
примеры поведения Excel можно подготовить до этого шага.

## Acceptance criteria

- [ ] Нет необработанных регрессий контракта, включая новые находки.
  Для неподтвердившихся подозрений записаны контроль и вывод. Изменения
  согласованы между runtime, stubs и docstrings.
- [ ] Зафиксированы результаты `make lint`, `make test` для четырёх Rust
  crates и Python, проверки установки актуальных wheel/sdist и typing.
  Перечислены пропуски и их причины. Старое локальное расширение не заменяет сборку.
- [ ] Проверены границы и диагностика 49 и bug-fixes/34. Отдельно проверить
  неверные адреса, имена, диапазоны, длину Formula и атомарность отказов.
- [ ] Проверить `None` и `""` в scalar и matrix до и после сохранения,
  date/datetime в полночь, системы дат 1900/1904, serial 60, форматы,
  кеши Formula, Unicode и snapshot входа. Зафиксировать ожидаемый тип по
  контракту до генерации сравнительных данных.
- [ ] Для writer, patcher и render проверить значения, Formula, Style, layout,
  Tables, Pivot/sortState, conditional formatting в пределах scope. Покрыть
  no-op, два сохранения одного объекта и повторное открытие, независимую
  ZIP/XML-проверку обязательных parts, content types, relationships и целей.
- [ ] Подготовить валидные fixtures и ожидаемые наблюдения для 46, включая
  вставку и межлистовые ссылки. Подтвердить границу независимой IR из
  [технического долга 07](../../tech-debt/issues/07-workbook-domain-boundary.md).

## При новой ошибке

Выделить минимальную регрессию в bug-fixes, связать с этой задачей и
перепроверить затронутую матрицу после исправления. Если правка потребовалась
на ручной приёмке, повторить затронутые проверки для итоговой ревизии.
Внешние публикации и производительность не являются критериями этой задачи.

## Comments
