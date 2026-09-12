# 08: Строковый OOXML-патчер зависит от представления XML

Type: task
Status: resolved

## Reproduction

Открыть корректный worksheet XML, где у `<c>` атрибут `r` расположен не первым,
либо заменить text ячейки со значимыми пробелами в начале или конце.

## Expected result

Best-effort edit обрабатывает семантически корректный OOXML независимо от
порядка атрибутов и сохраняет значимые пробелы текста.

## Actual result

Патчер ищет точную подстроку `<c r="…"`; новый `<t>` не получает
`xml:space="preserve"`.

## Acceptance criteria

- [ ] Патч не зависит от порядка XML-атрибутов.
- [ ] Текст с ведущими и хвостовыми пробелами round-trip без изменений.
- [ ] Проверки используют вручную подготовленный корректный OOXML, а не только
  XML, сгенерированный одним writer-ом.

## Answer

Patcher ищет `r` среди атрибутов `<c>` независимо от их порядка. Новые inline
text-ячейки добавляют `xml:space="preserve"` для значимых граничных пробелов.

## Checks

- `make lint`
- `make test` (известные несвязанные падения установленных сценариев)
- Изолированная установленная wheel:
  `test_open_edit_patches_reordered_cell_attributes_and_preserves_text_spaces`
