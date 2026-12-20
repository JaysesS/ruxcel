# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

[Исследование O15–O17](../performance-research.md) · [Новая серия W1](../../../benchmarks/results/p19-w1.md) · [Журнал и продолжение](experiments.md#точка-продолжения).

[Предыдущее сравнение сборок](../../../benchmarks/results/w1-changes.md) · [Внутренние измерения](../../../benchmarks/results/internal-changes.md) · [Итоговый отчёт](../ruxcel-0.1.0-report.md).

## Правила и полнота

- [08. Согласовать границы попытки и критерий принятия оптимизации](issues/08-iteration-policy.md) — resolved.
  [O1 и O2 согласованы](issues/08-iteration-policy.md#answer). [Пороги](spec.md#измерение-шума-на-рабочей-сборке-4f8a69497911) зафиксированы до экспериментов.
- [09. Связать каждую комбинацию W1 с затратами Ruxcel](issues/09-review-measured-paths.md) — resolved, после первичного W1.

Опыты проводились после E40 с отдельным baseline для каждого сценария.
Для I6 и I7 результаты 04–05 исторические. [Предыдущие замеры](../../../benchmarks/results/i67-73d0f95c-final/summary.md)
относятся к рабочей сборке 73d0f95c9654.

[Первая серия E51](../excel-engine/issues/51-release-baselines.md#answer)
содержит I1 для O10, I2 для O12 и O13, I3 для O10, O11 и O14.
[Журнал](experiments.md) связывает исходные измерения, контрольные повторы и
результаты по каждой проверенной гипотезе. Критерии и решения указаны в Answer задач.

## Проверки по сценариям

- [15. Память writer, размер строк и время mixed](issues/15-writer-memory-strings.md) — resolved. [Отбор O15](issues/15-writer-memory-strings.md#answer).
- [16. Предварительное чтение гиперссылок I2](issues/16-scan-links.md) — resolved. [Итог O16](issues/16-scan-links.md#answer).
- [17. Причины остаточного пика памяти](issues/17-dense-storage.md) — resolved. [Итог O17](issues/17-dense-storage.md#answer).
- [18. Плотные блоки в редактируемой Workbook](issues/18-editable-blocks.md) — resolved. [Итог O18](issues/18-editable-blocks.md#answer) · [Замеры](../../../benchmarks/results/o18/report.md) · [Журнал](experiments.md#o18).
- [19. Память плотных листов после O18](issues/19-dense-memory.md) — resolved. [Решение](issues/19-dense-memory.md#answer) · [Отчёт O19](../../../benchmarks/results/o19/report.md) · [W1](../../../benchmarks/results/w1-o19.md) · [Журнал](experiments.md#o19).
- [20. Аудит и оптимизация после O19](issues/20-performance.md) — resolved. [Решение](issues/20-performance.md#answer) · [Отчёт](../../../benchmarks/results/o20/report.md) · [Инфографика](../../../benchmarks/results/o20/infographic.html) · [Повтор W1](../../../benchmarks/results/w1-o20-repeat.md) · [Журнал O20](experiments.md#o20).

- [01. Проверить объединение последовательных scalar write](issues/01-deferred-write-coalescing.md) — resolved, после I4.
- [02. Проверить сокращение ZIP/XML-проходов многолистовой книги](issues/02-xlsx-io-scan-and-compression.md) — resolved, после I5.
- [03. Политика ZIP-сжатия переписанных parts](issues/03-zip-compression-policy.md) — resolved. По [Z1](issues/03-zip-compression-policy.md#answer) в задаче 02 принято ускорение с небольшим увеличением XLSX.
- [10. Проверить ускорение записи matrix и materialization](issues/10-matrix-materialization.md) — resolved, после 09.
- [11. Проверить ускорение сохранения новой Workbook в bytes](issues/11-xlsx-write.md) — resolved, после 09.
- [12. Проверить ускорение выдачи первой строки и полного чтения](issues/12-streaming-latency.md) — resolved, после 08 и приёмки Excel Engine 40.
- [13. Сократить память при открытии XLSX и определить границы обычного и пакетного чтения](issues/13-large-xlsx-read-memory.md) — resolved, после E40. Для меньших книг проверены копии архива, память и задержка. Обновлено [руководство](../../../docs/guides/read.md).
- [14. Снизить пик памяти и время сохранения XLSX от 4 ГБ](issues/14-large-xlsx-write-memory.md) — resolved, после E40. Проверены буферы, упаковка и атомарное сохранение на меньших книгах.

[I8](../benchmarks/issues/11-large-xlsx-4gb.md) возможен один раз в самом
конце только по отдельному запросу владельца. Все оптимизации принимаются
до I8 по условиям 08.

## Проверки гипотез ревью 2026-10-10

- [04 — Измерить стоимость повторных insert_rows](issues/04-measure-repeated-row-insertion.md): resolved; измерен рост времени при повторных вставках, создана 06.
- [05 — Измерить стоимость множества repeating rows блоков](issues/05-measure-repeating-template-blocks.md): resolved; рост времени Template.render измерен, создана 07.
- [06 — Не пересоздавать нетронутые ячейки при insert_rows](issues/06-avoid-rebuilding-untouched-sheets-on-row-insert.md): resolved. Повтор I6 завершён, результаты сверены после открытия.
- [07 — Не пересобирать нетронутые листы для каждого repeating block](issues/07-avoid-rebuilding-untouched-sheets-on-template-render.md): resolved. Повтор I7 завершён, проверены новые и открытые книги.
