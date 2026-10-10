# 01: Docstrings для публичных методов stub API

Type: task
Status: resolved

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
- Docstrings используют Google style для последующей генерации API Reference.
- Scope также включает class/enum docstrings и public enum members; `__version__`
  не документируется.
- У `Worksheet.write` один общий docstring для всех semantic aliases.

## Exit criteria

- Каждый выбранный public API в `ruxcel.pyi` имеет docstring без изменения его
  type signature или runtime behavior.

## Аудит 2026-09-11

Docstrings отсутствуют. Перечень Known facts выше исторический: scope охватывает
весь текущий ruxcel.pyi, включая WorkbookDefaults, streaming, Tables и Template.
Исправление signatures вынесено в [bug-fixes/19](../../bug-fixes/issues/19-complete-installed-type-contract.md).
Документирование существующего API можно начать сейчас; новые API документируются
вместе с реализацией соответствующих feature-задач.

## Downstream

Задача разблокирует [09: каркас генерируемой API-документации](09-build-generated-api-docs.md).

## Answer

English Google-style docstrings добавлены для 27 публичных классов, 16 enum
members и 153 объявлений callable/properties в `ruxcel.pyi`. Для
`Worksheet.write` сохранён один общий docstring для semantic aliases.
Публичные сигнатуры сверены с исходным `HEAD` и не изменены. Проверка Ruff
и `make lint` прошли.
