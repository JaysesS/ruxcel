# 16: Template.render теряет origin открытого XLSX

Type: task
Status: resolved

## Problem

Template snapshot сохраняет Workbook IR, но render создаёт новый Workbook без
OOXML package origin. Результат template, скомпилированного из `open_edit`,
пересобирается writer-ом и может потерять сохранённые Pivot/sortState parts.

## Acceptance criteria

- [x] Каждый rendered Workbook из opened Template получает независимую копию origin package.
- [x] Rendered scalar patches сериализуются patcher-ом без потери preserved parts.

## Answer

`Template` сохраняет копию package origin при compile и передаёт независимую
копию каждому rendered Workbook. Scalar placeholder, изменённый при render,
добавляется в patcher operations, поэтому result сохраняет unsupported parts
открытого XLSX. Сериализация repeating rows открытого package остаётся в
[excel-engine/39](../../excel-engine/issues/39-template-repeating-rows.md).

## Checks

- `make lint` — passed.
- e2e установленного wheel без кэша:
  `test_template_render_preserves_opened_package_origin` — passed.
- `make test` прерван после 2:16: fixture до выполнения tests завис при
  установке sdist/wheel type-check environment; assertion failures не получены.
