# Встроенные Python type stubs

Ruxcel поддерживает mypy и pyright через полный `ruxcel.pyi` и `py.typed` в
составе дистрибутива. Rust API остаётся источником истины; stubs меняются вместе
с ним, описывают точные типы поддерживаемых табличных входов и правило ровно
одного semantic alias в `Worksheet.write`, без Python runtime-фасада или
отдельных TypedCell.
