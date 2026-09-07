# 01: Docstrings для публичных методов stub API

Type: grilling
Status: ready-for-agent

## Goal

Добавить docstrings к публичным callable API и properties в `ruxcel.pyi`, чтобы
IDE показывала назначение, ключевые правила и ошибки рядом с type signature.

## Known facts

- `ruxcel.pyi` описывает публичные constructors, classmethods и instance methods
  `OpenOptions`, `Font`, `Style`, `Workbook`, `ReadWorkbook`, `Worksheet`,
  `Range` и `Cell`.
- Сейчас эти вызовы содержат только signature и `...`; docstrings отсутствуют.

## Agreed

- Scope включает public callable API и properties.
- Каждый docstring короткий, на English, и описывает поведение, существенные
  правила и exceptions; type signature не дублируется.
- Scope также включает class/enum docstrings и public enum members; `__version__`
  не документируется.
- У `Worksheet.write` один общий docstring для всех semantic aliases.

## Exit criteria

- Каждый выбранный public API в `ruxcel.pyi` имеет docstring без изменения его
  type signature или runtime behavior.
