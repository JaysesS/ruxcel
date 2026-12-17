# 81. Сохранять завершающую фигурную скобку в выражении Formula

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

При создании новой книги сохранять полный текст Formula, завершающейся `}`. Поддержать повторное открытие и шаблоны, не добавлять публичного API создания формул массива.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. В новой книге выполнить `sheet.write('B2', formula='=1+{{ root.f }}')`. В XML после `to_bytes()` получается `<f>1+{{ root.f }</f>` с потерей последней скобки. `open_template_bytes(data, render_formulas=True).render({'f':2})` сообщает `Template: malformed placeholder`, хотя `Template.compile` работает. Обычный литерал массива `={1,2}` также теряет закрывающую скобку. Запись в открытую книгу и `=SUM({{ root.f }})` работают.

## Ожидаемое поведение и Acceptance criteria

- [ ] Воспроизвести на формуле с завершающим placeholder и на обычном выражении с литералом массива в конце. Проверить новую и открытую книгу, bytes, XML, read, streaming, Template.compile и повторное открытие с render_formulas=True.
- [ ] Сохранить поддержанные особенности writer, XML-экранирование, переводы строк и cache. Проверить смежные примеры, отсутствие изменения выражений с фигурными скобками внутри. Не пересчитывать формулы.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
