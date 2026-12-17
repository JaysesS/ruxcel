# Парные бенчмарки и внутренние измерения

[Спецификация](spec.md) · [каталог всех кейсов](../../../benchmarks/README.md) ·
[сессия решений](grilling.md) · [приёмка кода](../release-readiness.md)

## Сначала принять решения

- [01. Методика массовой записи](issues/01-write-benchmark-method.md) — needs-info.
  Остался Q2 о хранении результатов. Q1, Q3, Q4 приняты 2026-09-20.
- [02. Многолистовой fixture](issues/02-multisheet-io-benchmark-method.md) — needs-info.
  Только I5, не влияет на W1.
- [03. Принять параметры парного запуска W1](issues/03-pair-protocol.md) — needs-info.

## Реализация после приёмки

- [04. Сравнить Ruxcel и openpyxl на малом контроле W1](issues/04-runner-and-validation.md) — ready-for-agent.
- [05. Сравнить запись matrix в Ruxcel и openpyxl](issues/05-openpyxl-write.md) — ready-for-agent.
- [06. Сравнить запись matrix в Ruxcel и XlsxWriter](issues/06-xlsxwriter-write.md) — ready-for-agent.
- [07. Сравнить запись matrix в Ruxcel и PyExcelerate](issues/07-pyexcelerate-write.md) — ready-for-agent.
- [08. Свести исходные результаты W1 и проверить воспроизводимость](issues/08-write-report.md) — ready-for-agent.
- [09. Измерить 1 000 последовательных записей Ruxcel](issues/09-scalar-baseline.md) — ready-for-agent.
- [10. Измерить многолистовое чтение и сохранение Ruxcel](issues/10-multisheet-baseline.md) — ready-for-agent.

Внутренние I1–I2 и дополнительный I3 описаны в [excel-engine/51](../excel-engine/issues/51-release-baselines.md)
до закрытия 40 и не зависят от 04. После 40 внутренние I4 и I5 можно
измерять независимо от трёх пар при наличии решений 01 и, для I5, 02. Существующие I6 и I7 имеют
[исторические замеры](../optimization/map.md), актуальный baseline нужен
перед проверкой гипотез. W1 даёт три пары. Последующие сценарии R1–D2
пока кандидаты, реализацию выбирать после разбора W1.
