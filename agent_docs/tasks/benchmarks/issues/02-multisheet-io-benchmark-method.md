# 02: Методика benchmark многолистового I/O

Type: grilling
Status: needs-info

## Goal

Зафиксировать fixture для измерения повторных ZIP/XML-проходов при I/O XLSX.

## Blocking question

- Подтвердить baseline и stress fixture: три Worksheet размером `10_000 × 20`
  и три Worksheet размером `100_000 × 20` соответственно.

## Exit criteria

- Форма fixture и набор данных определены до написания benchmark-а.
