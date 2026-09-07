# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Обсуждение

- [01 — Отложенная materialization последовательных write](issues/01-deferred-write-coalescing.md):
  нужен benchmark и контракт coalescing scalar writes в WriteBlock.
- [02 — Устранить повторные ZIP/XML-проходы при I/O XLSX](issues/02-xlsx-io-scan-and-compression.md):
  чтение и сохранение больших многолистовых книг выполняют лишнюю работу.
