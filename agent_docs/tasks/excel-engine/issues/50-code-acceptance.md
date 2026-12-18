# 50. Завершить код библиотеки и автоматическую проверку перед замерами

Type: task
Status: ready-for-agent
Blocked by: 49, bug-fixes/27, bug-fixes/28, bug-fixes/29, bug-fixes/30, bug-fixes/31, bug-fixes/32, bug-fixes/33, bug-fixes/34, bug-fixes/35, bug-fixes/36, bug-fixes/37, bug-fixes/38, bug-fixes/39, bug-fixes/40, bug-fixes/41, bug-fixes/42, bug-fixes/43, bug-fixes/44, bug-fixes/45, bug-fixes/46, bug-fixes/47, bug-fixes/48, bug-fixes/49, bug-fixes/50, bug-fixes/51, bug-fixes/52, bug-fixes/53, bug-fixes/54, bug-fixes/55, bug-fixes/56, bug-fixes/58, bug-fixes/59, bug-fixes/60, bug-fixes/61, bug-fixes/62, bug-fixes/63, bug-fixes/64, bug-fixes/65, bug-fixes/66, bug-fixes/67, bug-fixes/68, bug-fixes/69, bug-fixes/70, bug-fixes/71, bug-fixes/72, bug-fixes/73, bug-fixes/74, bug-fixes/75, bug-fixes/76, bug-fixes/77, bug-fixes/78, bug-fixes/79, bug-fixes/80, bug-fixes/81, bug-fixes/82, bug-fixes/83, bug-fixes/84, bug-fixes/85, bug-fixes/86, bug-fixes/87, bug-fixes/88

## What to build

Для конкретной ревизии составить таблицу «сценарий → fixture → проверка →
результат» по [матрице Engine](../spec.md#матрица-scope-и-приёмки). Закрыть
работы над кодом v1 до первого нового замера. Задачи 34 и 40 сохраняют
итоговую приёмку, 46 отвечает за desktop Excel. Нужные для 46 эталонные
примеры поведения Excel можно подготовить до этого шага.

## Acceptance criteria

- [ ] Нет необработанных регрессий контракта, включая новые находки.
  Для неподтвердившихся подозрений записаны контроль и вывод. Изменения
  согласованы между runtime, stubs и docstrings.
- [ ] Зафиксированы результаты `make lint`, `make test` для четырёх Rust
  crates и Python, проверки установки актуальных wheel/sdist и typing.
  Перечислены пропуски и их причины. Старое локальное расширение не заменяет сборку.
- [ ] Проверены границы и диагностика 49 и bug-fixes/34. Отдельно проверить
  неверные адреса, имена, диапазоны, длину Formula и атомарность отказов.
- [x] Проверить `None` и `""` в scalar и matrix до и после сохранения,
  date/datetime в полночь, системы дат 1900/1904, serial 60, форматы,
  кеши Formula, Unicode и snapshot входа. Зафиксировать ожидаемый тип по
  контракту до генерации сравнительных данных.
- [x] Для writer, patcher и render проверить значения, Formula, Style, layout,
  Tables, Pivot/sortState, conditional formatting в пределах scope. Покрыть
  no-op, два сохранения одного объекта и повторное открытие, независимую
  ZIP/XML-проверку обязательных parts, content types, relationships и целей.
- [ ] Подготовить валидные fixtures и ожидаемые наблюдения для 46, включая
  вставку и межлистовые ссылки. Подтвердить границу независимой IR из
  [технического долга 07](../../tech-debt/issues/07-workbook-domain-boundary.md).

## При новой ошибке

Выделить минимальную регрессию в bug-fixes, связать с этой задачей и
перепроверить затронутую матрицу после исправления. Если правка потребовалась
на ручной приёмке, повторить затронутые проверки для итоговой ревизии.
Внешние публикации и производительность не являются критериями этой задачи.

## Comments

## Answer

Подготовительная часть на базе `0cd0a32`. [Матрица](../acceptance-matrix.md)
связывает 34 сценария и восемь строк scope с исходными данными,
проверками и результатами. Использован установленный Ruxcel 0.1.0 из
этой ревизии, CPython 3.14.0. Первый прогон на `15f43f1` дал 1 998
прошедших проверок. В отдельном контроле тогда выявлены B84–B86.

- [x] Подтверждены Blank и пустая строка, Unicode, cache, snapshot входа,
  полночь, системы дат и serial 60. При повторной проверке прошли
  исходные примеры B84–B86 с часовым поясом DataFrame, предупреждением
  о connections и форматами дат в batch и открытом Template.
- [x] Проверены сортировка matrix и DataFrame по имени и индексу,
  неизменность формулы при опущенном `render_formulas`, подстановка
  Link из context, отказ при неверных маркерах и предупреждения для
  синтетических частей slicer и ActiveX. Неоднозначные значения исходных
  ячеек проверены отдельно и вынесены в Q6 ниже.
- [x] Проверены диагностика Workbook и B34, адреса, имена, диапазоны,
  размер Formula, атомарность, правки B73–B83. Лимиты потока ожидают
  [E48](48-streaming-load-contract.md) и [E49](49-enforce-streaming-limits.md).
- [x] Подготовлены [входы и ожидаемые наблюдения E46](../acceptance-matrix.md#входы-для-desktop-excel).
  На старом синтетическом Pivot три случая отклонил новый тест из-за
  отсутствия поля Amount. Расширенная fixture содержит определение,
  поле, две записи cache и связи. Семь сценариев прошли ZIP/XML и
  повторное открытие, включая вставку и межлистовые формулы. Получено
  десять XLSX. После вставки для обоих сохранений совпали значения
  10, 20, 30, координаты merge и ссылки, её цель и `topLeftCell`.
  Проверка в desktop Excel ещё не проводилась.
- [x] Проверена граница [IR](../../tech-debt/issues/07-workbook-domain-boundary.md).
  `cargo tree --manifest-path src/application/Cargo.toml --locked --offline`
  показывает только application → domain → unicase.
  [Сервис](../../../../src/application/workbook_service.rs) использует
  WorkbookStorage и WorkbookCodec. Тесты двух crates независимы от PyO3,
  файловых и XLSX-адаптеров.

### Проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -rs` — 2 155 passed, без пропусков.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline` — 27 passed.
- `cargo test --manifest-path src/application/Cargo.toml --locked --offline` — 4 passed.
- `target/ruxcel-check/bin/python -m mypy --strict tests/e2e/installed/workbook.py` — без ошибок.
- `target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py` — пройдено.
- `target/ruxcel-check/bin/python scripts/check_api_docstrings.py` — complete.
  Установленный `ruxcel/__init__.pyi` совпадает с `ruxcel.pyi`.

Остаются [замечания ревью B86](../acceptance-matrix.md#повторная-проверка-b84b86)
и решения по лимитам потока (E48), Table без body (B53), границе ZIP
(B57), позиционным аргументам LoadLimits (Q5) и исходным ячейкам (Q6).
После исправлений повторить проверку актуальной сборки. Общие `make lint`,
`make test`, установка wheel и sdist и installed typing в этот этап
не входили. Проверка в desktop Excel остаётся в E46.

### Q6. Неоднозначные значения исходных ячеек

#### Контекст

В одной строке Report на `0cd0a32` проверены обычное чтение, правка,
рендер открытого шаблона и `scan_batches`. В A1:D1 совпали строка
`0012` через shared strings, булевы 0 и 1 и строковый cache `0012`
формулы с `t="str"` и `f`. В той же строке добавлены две ячейки.

| Ячейка и XML | Read, edit и render | Scan |
|---|---|---|
| `<c r="E1" t="str"><v>0012</v></c>` без `f` | NUMBER 12 | TEXT `0012` |
| `<c r="F1" t="b"><v>false</v></c>` | BOOLEAN True | BOOLEAN True |

#### Проблема

Код товара теряет ведущие нули или флаг меняет смысл без ошибки.
Должен ли Ruxcel отклонять такие ячейки или читать их совместимо
во всех четырёх режимах? Вариант можно выбрать отдельно для каждой
формы. Контракт для этих двух представлений пока не согласован.

#### Вариант A

Строгий отказ при чтении выбранной формы. В диагностике указывать
операцию, лист и адрес. Пользователь сразу узнает о неоднозначности,
но ему придётся изменить источник, чтобы получить данные.

#### Вариант B

Совместимое чтение. В E1 считать содержимое `v` текстом и вернуть
TEXT `0012`. В F1 распознать буквальное `false` и вернуть BOOLEAN
False. Отдельно ограничить набор принимаемых написаний. Этот выбор
не определяет трактовку прочих значений `t="b"`.

#### Рекомендация

Вариант B для обеих указанных форм. Сохранить исходный код товара и
значение флага при любом способе чтения. Зафиксировать точные входные
представления перед реализацией.

#### Последствия решения

- Публичный API и совместимость. В A ранее открывавшийся файл может
  вызвать исключение. В B изменятся тип кода при обычном чтении и
  значение флага во всех режимах. Сигнатуры можно сохранить.
- Архитектура. Согласовать обработку ячеек в обычном и потоковом
  XLSX reader. Существующая модель уже различает TEXT и BOOLEAN.
- Время и память. Для обоих вариантов достаточно данных текущей ячейки.
  В A нужно определить момент ошибки потока и судьбу выданных порций.
- Тесты. Сверить path и bytes, read, edit, render и scan с обоими
  режимами metadata, включая A1:D1. В A проверить диагностику и момент
  отказа, в B также сохранение, XML и повторное чтение.
- Документация. Отразить решение в спецификации и описании чтения
  исходных файлов, указать затронутые типы и изменение поведения.

#### Связанные задачи

[40](40-public-limits-and-compatibility-verification.md) ·
[48](48-streaming-load-contract.md) ·
[49](49-enforce-streaming-limits.md) ·
[bug-fixes 71](../../bug-fixes/issues/71-worksheet-cdata-values.md).

#### Статус

Ожидает решения владельца.
