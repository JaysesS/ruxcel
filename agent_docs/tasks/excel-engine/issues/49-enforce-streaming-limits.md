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

## Answer

Подготовительная проверка на `b9fb556` и повторные проверки Python после
ревью на базе `7b1d056` выполнены на CPython 3.14 с установленным
расширением из `15f43f1`. Между этими ревизиями код библиотеки и
`ruxcel.pyi` не менялись. До [решения 48](48-streaming-load-contract.md)
сохранён вызов `scan_batches(source, *, sheet, config)`.

### Проверенные границы

- [x] [Тесты открытия](../../../../tests/e2e/installed/workbook.py)
  после [исправления 73](../../bug-fixes/issues/73-workbook-open-load-limits.md)
  проверяют read, edit и template из bytes и path. В `test_open_load_limits`
  каждый предел включителен. Снижение любого на единицу даёт `OSError`
  с одним именем операции. Учтены сумма частей, ratio отдельной части,
  фактические размеры DEFLATE, пустой тег, регистр имени XML, UTF-16 в
  `_rels/.rels` и вложенные связи Pivot с правильным и неверным MIME.
- [x] Проверены все четыре аргумента. Ноль, отрицательное значение и
  переполнение дают `ValueError`, строка, дробь, bool и `None` дают
  `TypeError`. Сообщение содержит `LoadLimits` и имя параметра.
  Для каждого параметра дополнительно проверены 1, максимальное значение
  и превышение на единицу. Для размеров и ratio максимум равен
  `2**64 - 1`, для глубины — `2 * sys.maxsize + 1`.
- [x] [Значения по умолчанию](../../../../src/lib.rs) и
  [stub](../../../../ruxcel.pyi) задают 104 857 600 и 1 073 741 824 байта,
  ratio 100 и глубину 128. Размеры проверены на пониженных лимитах.
  `test_load_limits_keep_default_ratio_and_xml_depth` проверяет 100:1
  и глубину 128, затем превышение на один распакованный байт и на один
  уровень XML при изменённом лимите сжатого XLSX.
- [x] В `test_default_load_limits_reject_highly_compressed_text` текст
  `"a" * 32_767` в A1 даёт 32 942 / 202 ≈ 163,08 для sharedStrings в этой
  сборке. Все шесть входов отклоняют книгу по умолчанию, в том числе
  при `load_limits=None` и отключённых предупреждениях. При повышении
  ratio до 164 исходный текст прочитан целиком. Порог тест вычисляет по
  ZIP, содержимое сверяет через ElementTree. Отдельно проверен отказ при 163.
  В обоих тестах стандартных лимитов `assert_package_relationships`
  независимо проверяет наличие частей, объявления типов и цели связей XLSX.
- [x] При открытии path [storage](../../../../src/adapters/filesystem.rs)
  ограничивает чтение первым лишним байтом. Rust-тест при лимите 4
  остановился после пятого байта из восьми. [WorkbookService](../../../../src/application/workbook_service.rs)
  отклоняет превышение до декодирования.

### Поток до решения 48

- [x] Для bytes и path при `metadata=False` и `True` проверены выбор
  колонок, shared strings, гиперссылки, пропуски и прямоугольные порции.
  `test_scan_batches_preserves_gaps_and_link_metadata` проверяет пустую
  строку 3 между A2 и B4 во всех четырёх сочетаниях. При стандартном размере
  порции строки 2–4 выдаются вместе, при `batch_size=2` строка 4 начинает
  вторую порцию. Ссылка в B4 читается как TEXT либо LINK согласно `metadata`.
  В тестах [исправления 74](../../bug-fixes/issues/74-closed-batch-scanner.md)
  добавлен path. После явного, повторного и контекстного закрытия выдача
  прекращается. При открытом потоке неверный индекс общей строки в
  `Data!A2` даёт `ValueError` на второй итерации. Первая порция доступна.
- [ ] `start_batch_scan` читает путь целиком через `storage.read`.
  [Потоковый reader](../../../../src/adapters/ooxml/batch.rs)
  открывает ZIP без Workbook IR и без четырёх проверок `LoadLimits`.
  В отдельном примере с той же строкой из 32 767 букв все четыре сочетания
  источника и metadata выдали A1. Это пробел в защите. Тест на обязательное
  принятие такой книги в поток не добавлялся.
- [ ] После Q1 и Q2 проверить передачу лимитов, ограничение чтения пути,
  глубину выбранного и непрочитанного XML, момент отказа, класс ошибки и
  судьбу выданных порций. При `metadata=True` предварительный поиск ссылок
  проходит выбранный лист целиком. Сверить runtime, описание API, stubs
  и installed typing, затем перенести результаты в [50](50-code-acceptance.md).

### Проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'load_limit or depth_limit or utf16 or scan_batches or batch_config or invalid_shared_string_index_rejects_open_and_scan or read_rich_link_label_and_empty_shared_strings'` — 215 passed после ревью.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline limited_read_stops_after_first_excess_byte` — 1 passed.
- `cargo test --manifest-path src/application/Cargo.toml --locked --offline workbook_service` — 4 passed.
- `target/ruxcel-check/bin/python -m mypy --strict tests/e2e/installed/workbook.py tests/e2e/typecheck/valid.py` — без ошибок.
- `target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py tests/e2e/typecheck/valid.py tests/e2e/typecheck/invalid.py` — пройдено.
- Для [valid.py](../../../../tests/e2e/typecheck/valid.py) и
  [invalid.py](../../../../tests/e2e/typecheck/invalid.py) вызвана
  [проверка installed typing](../../../../tests/e2e/test_installed_typing.py)
  с готовым `target/ruxcel-check/bin/python` и временным каталогом для
  каждого анализатора. mypy и Pyright приняли все корректные вызовы, включая
  `OpenOptions(warn_on_unsupported_artifacts=False)` с явными лимитами и без
  них, и отметили ровно 25 ожидаемых строк с ошибками. Pyright запускался вне sandbox,
  где ему доступны пути установленных зависимостей. Новая установка wheel
  и sdist, испытания на больших файлах и замеры в эту проверку не входят.

### Q5. Позиционные аргументы LoadLimits

#### Контекст

В установленном расширении `LoadLimits(65_536, 262_144, 10, 16)` создаёт
действующие настройки открытия. `inspect.signature(LoadLimits)` допускает
позиционные аргументы. В `ruxcel.pyi` после `self` стоит `*`. Для того же
вызова mypy сообщает `Too many positional arguments`, Pyright сообщает
`Expected 0 positional arguments`. Спецификация задаёт значения лимитов,
но не закрепляет способ передачи аргументов конструктора.

#### Проблема

Должны ли работающие позиционные вызовы проходить статическую проверку
или конструктор должен требовать явных имён всех переданных лимитов?

#### Вариант A

Сохранить текущий runtime и разрешить в stub позиционные и именованные
аргументы. Существующие вызовы продолжат работать. Порядок четырёх
параметров станет частью контракта, а перестановку двух чисел проверка
типов не обнаружит.

#### Вариант B

Сохранить в stub только именованные аргументы и привести к нему PyO3
и `inspect.signature`. Явные имена помогут отличать размеры, ratio и
глубину. Код с позиционными аргументами получит `TypeError` и потребует
изменений.

#### Рекомендация

Вариант A. Сохранить действующие вызовы и расширить stub. В документации
показывать именованные аргументы, особенно при задании нескольких лимитов.

#### Последствия решения

- Публичный API и совместимость. A сохраняет оба способа вызова.
  Для B потребуется описать переход на именованные аргументы.
- Архитектура. Меняется только описание Python API в A либо сигнатура
  bindings в B. Проверки в storage и ZIP/XML reader остаются прежними.
- Время и память. Оба варианта сохраняют состав настроек и алгоритм
  загрузки. Дополнительного чтения или хранения частей XLSX не требуется.
- Тесты. Сверить позиционные, смешанные и именованные вызовы в runtime,
  mypy и Pyright, проверить значения по умолчанию и повторную передачу
  одного параметра.
- Документация. Согласовать спецификацию, docstring, stub и примеры
  `OpenOptions` с выбранной сигнатурой.

#### Связанные задачи

[40](40-public-limits-and-compatibility-verification.md) ·
[48](48-streaming-load-contract.md) · [50](50-code-acceptance.md) ·
[bug-fixes 73](../../bug-fixes/issues/73-workbook-open-load-limits.md).

#### Статус

Ожидает решения владельца.
