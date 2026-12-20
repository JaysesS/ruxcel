---
title: Render a template
intro: "Compile a workbook once, then fill its placeholders with values from a Python dictionary."
result: "The two placeholders become “Off by one” and 24. Render the template again with a different context to reuse the layout."
api: [Template.compile, Template.render]
---

## Reuse the layout

Each render creates an independent workbook from the snapshot. A placeholder
occupying the whole cell preserves the value type. Surround it with text to
make a label. Missing keys raise `ValueError`. Extra keys are ignored.

To repeat rows, put `{{#items}}` and `{{/items}}` on their own rows around
the block. Refer to a field as `{{ item.quantity }}` and use `root` for
shared values. An empty list removes the block. Keep blocks clear of merged
cells and Excel tables. Formula rendering is off by default.
