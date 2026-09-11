# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Ожидает решений

- [01 — Отложенная materialization последовательных write](issues/01-deferred-write-coalescing.md):
  блокируется методикой benchmark массовой записи.
- [02 — Устранить повторные ZIP/XML-проходы при I/O XLSX](issues/02-xlsx-io-scan-and-compression.md):
  блокируется методикой многолистового I/O и политикой сжатия.
- [03 — Политика ZIP-сжатия переписанных parts](issues/03-zip-compression-policy.md):
  требуется выбрать правила сжатия до оптимизации I/O.
