# 04: Reset number format сбрасывает font

Type: task
Status: resolved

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

- [x] Reset каждого поля `Style` затрагивает только это поле.
- [x] Регрессионный тест проверяет number format reset на ячейке с bold и color.

## Answer

Reset `number_format` теперь устанавливает только `General`, сохраняя Font.

Проверки: `make lint` проходит; свежий wheel проходит целевую regression.
`make test` остаётся красным на 9 ранее существовавших сценариях вне задачи.
