# 49. Применить лимиты к потоку и сверить все способы открытия

Type: task
Status: ready-for-agent
Blocked by: 48

## What to build

По [решению 48](48-streaming-load-contract.md) реализовать проверку
`LoadLimits` в streaming reader. Сверить поведение со способами открытия
Workbook. Обновить runtime, stubs, docstrings и installed typing.

## Acceptance criteria

- [ ] Для read, edit, template и scan через bytes и path проверить предел
  сжатого и распакованного размера, ratio и XML depth на границе и за ней.
  Использовать маленькие безопасные fixtures и пониженные лимиты.
- [ ] Проверить нулевые и отрицательные значения, отсутствие возможности
  отключить защиту и контролируемый `OSError` с именем операции при превышении.
- [ ] Для path исключить безусловное чтение файла сверх лимита в память
  до проверки. Сохранить раннее закрытие, обработку поздней ошибки и
  ограниченную выдачу RowBatch без Workbook IR.
- [ ] Включить shared strings, metadata, выбор колонок и оба источника.
  Записать покрытие в [50](50-code-acceptance.md). Скорость здесь не измерять.

## Comments
