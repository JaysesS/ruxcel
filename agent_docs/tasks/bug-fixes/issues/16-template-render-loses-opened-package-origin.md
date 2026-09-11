# 16: Template.render теряет origin открытого XLSX

Type: task
Status: ready-for-agent

## Problem

Template snapshot сохраняет Workbook IR, но render создаёт новый Workbook без
OOXML package origin. Результат template, скомпилированного из `open_edit`,
пересобирается writer-ом и может потерять сохранённые Pivot/sortState parts.

## Acceptance criteria

- [ ] Каждый rendered Workbook из opened Template получает независимую копию origin package.
- [ ] Rendered scalar patches сериализуются patcher-ом без потери preserved parts.
