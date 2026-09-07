# Исправления ошибок Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Открытые

- [01 — Direct Style не сериализуется при write](issues/01-direct-style-not-serialized.md):
  font и number format из `Style` теряются в созданном XLSX.
