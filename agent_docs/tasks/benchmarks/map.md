# Парные бенчмарки и внутренние измерения

[Спецификация](spec.md) · [каталог всех кейсов](../../../benchmarks/README.md) ·
[сессия решений](grilling.md) · [приёмка кода](../release-readiness.md)

[Предрелизный отчёт B14](../../../benchmarks/results/pre001.md) · [Новая W1](../../../benchmarks/results/w1-pre001.md) · [Автономная инфографика](../../../benchmarks/results/pre001/infographic.html)

История измерений · [W1 на e9b36e7](../../../benchmarks/results/w1-o20.md) · [Повтор](../../../benchmarks/results/w1-o20-repeat.md) · [O20 и фиксированные режимы](../../../benchmarks/results/o20/report.md) · [Инфографика](../../../benchmarks/results/o20/infographic.html) ·
[W1 на 532d0cb](../../../benchmarks/results/w1-o19.md) · [Фиксированные режимы и итог O19](../../../benchmarks/results/o19/report.md) ·
[W1 на cc292dd](../../../benchmarks/results/w1-o18.md) · [Сравнение версий](../../../benchmarks/results/o18/report.md#полная-w1-после-o18) ·
[W1 на 1d26dbd](../../../benchmarks/results/p19-w1.md) · [Анализ режимов](../performance-research.md#влияние-режима-на-mixed).

## Согласовано

- [01. Методика массовой записи](issues/01-write-benchmark-method.md) — resolved.
  [S1](issues/01-write-benchmark-method.md#answer) завершает Q2. Хранить JSONL, manifest и сводку в Git.
- [02. Многолистовой fixture](issues/02-multisheet-io-benchmark-method.md) — resolved.
  [M1](issues/02-multisheet-io-benchmark-method.md#answer) определяет I5.
- [03. Принять параметры парного запуска W1](issues/03-pair-protocol.md) — resolved.
  [P1–P6 приняты](issues/03-pair-protocol.md#answer). Контроль W1 доступен после завершения E40.

## Реализация после приёмки

- [14. Свести предрелизные бенчмарки в итоговую таблицу](issues/14-release-summary.md) — resolved, после O20. Парные сравнения W1 и внутренние замеры I1–I7. [Проверка](issues/14-release-summary.md#answer).

- [13. Полная W1 после внедрения редактируемых блоков](issues/13-w1-editable-blocks.md) — resolved. [Итог обеих пар](issues/13-w1-editable-blocks.md#answer).

- [12. Исследование режимов и повтор W1](issues/12-w1-research.md) — resolved. [Итог обеих пар](issues/12-w1-research.md#answer).

- [04. Сравнить Ruxcel и openpyxl на малом контроле W1](issues/04-runner-and-validation.md) — resolved.
  [16 проверенных XLSX](issues/04-runner-and-validation.md#answer), 48 тестов, замеры кеша и перенос I6 и I7.
- [05. Сравнить запись matrix в Ruxcel и openpyxl](issues/05-openpyxl-write.md) — resolved.
- [06. Сравнить запись matrix в Ruxcel и XlsxWriter](issues/06-xlsxwriter-write.md) — resolved.
- [08. Свести исходные результаты W1 и проверить воспроизводимость](issues/08-write-report.md) — resolved.
  После 05 и 06. Сводка охватывает обе пары, по восемь комбинаций на каждую.
- [09. Измерить 1 000 последовательных записей Ruxcel](issues/09-scalar-baseline.md) — resolved.
- [10. Измерить многолистовое чтение и сохранение Ruxcel](issues/10-multisheet-baseline.md) — resolved.

Внутренние I1–I2 и дополнительный I3 описаны в [excel-engine/51](../excel-engine/issues/51-release-baselines.md)
после E50 → E34 и до закрытия E40 по [P5](grilling.md#p5) с
[уточнением от 19 декабря](../excel-engine/issues/46-desktop-excel-acceptance.md#answer).
[Повтор I1–I7](../../../benchmarks/results/internal-changes.md) и
[финальная W1](../../../benchmarks/results/w1-final.md) завершены.
По [вопросу 15](grilling.md#после-появления-данных) рекомендованы R1 и R2
с openpyxl для отдельного решения. Задержка до первой строки и полный проход
на I2 зависят от профиля и metadata. Программа сравнений 0.1.0 ограничена W1.

## Только по инициативе владельца

- [11. Однократно проверить Ruxcel локально на XLSX от 4 ГБ](issues/11-large-xlsx-4gb.md) — ready-for-human.
  По [M1.3](grilling.md#m13) дождаться отдельного запроса владельца в самом конце
  после оптимизаций и итоговой проверки. В регулярный запуск I8 не входит.
