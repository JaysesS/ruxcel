# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Ожидает решений

- [01 — Отложенная materialization последовательных write](issues/01-deferred-write-coalescing.md):
  needs-info; блокируется методикой и внутренним scalar baseline
  из benchmarks/01. Обязательные lazy blocks остаются в excel-engine/28–29.
- [02 — Устранить повторные ZIP/XML-проходы при I/O XLSX](issues/02-xlsx-io-scan-and-compression.md):
  needs-info; блокируется методикой многолистового I/O и политикой сжатия;
  сначала исправляется разрешение parts в bug-fixes/12.
- [03 — Политика ZIP-сжатия переписанных parts](issues/03-zip-compression-policy.md):
  needs-info; требуется выбрать правила сжатия до оптимизации I/O.
