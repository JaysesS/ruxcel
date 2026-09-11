# 02: Методика benchmark многолистового I/O

Type: grilling
Status: needs-info

## Goal

Зафиксировать fixture для измерения повторных ZIP/XML-проходов при I/O XLSX.

## Blocking question

### Q1 — Многолистовой fixture

- Подтвердить baseline и stress fixture: три Worksheet размером `10_000 × 20`
  и три Worksheet размером `100_000 × 20` соответственно.

Какие типы values и metadata включить, чтобы замер покрывал чтение links,
layout и merges, вызывающее повторные ZIP/XML-проходы?

Рекомендация: подтвердить предложенные размеры; детерминированные number/text
values, несколько непересекающихся merges, hyperlinks и row/column dimensions
на каждом листе. Замерять open_read, open_edit, no-op save и save после write
раздельно, с peak memory и размером XLSX. Конкретные позиции фиксирует runner.

## Exit criteria

- Форма fixture и набор данных определены до написания benchmark-а.
