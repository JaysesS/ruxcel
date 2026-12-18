# 101. Принимать заявленные числовые форматы native memoryview

Type: task
Status: ready-for-agent
Blocked by: 69

## What to build

Поддержать допустимые представления native-endian примитивов в memoryview согласно контракту write_matrix, без дополнительной зависимости. Прежние ограничения на расположение и тип данных остаются.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. На Linux x86_64 `write_matrix('A1', memoryview(((ctypes.c_int*2)*2)((1,2),(3,4))))` вызывает NotImplementedError. То же с c_double. `memoryview(bytearray(32)).cast('n', shape=(2,2))` и вариант с N дают ValueError. Это двумерные C-contiguous native-endian буферы целых или float64.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить ctypes, явный native-порядок, целые n и N, числа и bool, прежние NumPy и memoryview через установленный API. Проверить snapshot после изменения исходного буфера, XML и повторное чтение.
- [ ] Сохранить отказы для недопустимых типов, байтового порядка, формы и непрерывности. Исключить частичную запись и утечку NotImplementedError. Сохранить публичные сигнатуры.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
