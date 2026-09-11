# 04: Reset number format сбрасывает font

Type: task
Status: ready-for-agent

## Reproduction

```python
cell.patch_style(Style(number_format=None))
```

для ячейки с установленным bold или color.

## Expected result

Сбрасывается только `number_format` к `General`; font остаётся прежним.

## Actual result

`Style::apply_to` заменяет весь `StyleData` на `default_style()` при
`NumberFormatPatch::Reset`, поэтому font теряется.

## Acceptance criteria

- [ ] Reset каждого поля `Style` затрагивает только это поле.
- [ ] Регрессионный тест проверяет number format reset на ячейке с bold и color.
