# 30. Усилить проверки Rust и Python

Type: task
Status: resolved
Blocked by: none

## Промпт для автономного выполнения

Автономно усиль статические проверки Rust и Python в Ruxcel. Сначала
зафиксируй исходную диагностику. Проверь rustfmt и Clippy для всех
четырёх crates, включая тесты. Обрати особое внимание на панику,
потерю данных при числовых преобразованиях и игнорирование ошибок.
Разреши тестам использовать unwrap, expect и panic.

Каждую самостоятельную проблему или баг, найденные во время работы,
регистрируй в `agent_docs/tasks/bug-fixes/issues/`, даже если сразу
исправляешь их. Сначала проверь дубликаты. Обнови карту и свяжи задачи.
Укажи шаги воспроизведения, ожидание, результат, последствия и критерии
приёмки. Отделяй подозрения от подтверждённых дефектов. Запиши проверку
исправления и закрой задачу только после неё. Несвязанные ошибки оставь
в трекере. Замечания по форматированию учитывай в основной задаче.

Настрой Ruff check и format, строгий mypy и Pyright. Охвати stub,
примеры, скрипты, бенчмарки и тесты. Сохрани отдельную проверку
намеренно ошибочных вызовов. Сопоставь публичный stub с установленным
расширением через mypy.stubtest. Раздели быстрые проверки при разработке
и коммите и полную проверку перед push и в CI.

Исправляй найденные ошибки до прохождения проверок. Сохрани поведение
библиотеки, публичный API, семантику тестов и пользовательские правки.
Обоснуй точечные исключения. Документируй установку и команды.
Обязательно запусти pre-commit по всем файлам и на отдельных изменениях,
проверь затронутые тесты. Сообщи результаты и ограничения. Коммит не создавай.

## Приёмка

- Проверить настройки на файлах проекта через pre-commit.
- Проверить срабатывание хуков для отдельных изменённых файлов.
- Сопоставить типизацию с установленным расширением и проверить затронутый код.

## Найденные проблемы

- [B113. Сигнатуры Python API](../../bug-fixes/issues/113-python-signatures.md)
- [B114. Замер памяти последнего блока](../../bug-fixes/issues/114-partial-chunk-metric.md)
- [B115. Проверять числа в исходной закреплённой панели](../../bug-fixes/issues/115-frozen-pane-input.md)
- [B116. Проверять внутренние crates и весь Python-код из hooks](../../bug-fixes/issues/116-lint-coverage.md)
- [B117. Ограничить анализ собственными исходниками](../../bug-fixes/issues/117-analysis-scope.md)
- [B118. Уточнить проверки исключений в тестах](../../bug-fixes/issues/118-test-exceptions.md)
- [B119. Проверять разбиение строк в O20](../../bug-fixes/issues/119-o20-chunk-coverage.md)
- [B120. Исключить исследовательские материалы из sdist](../../bug-fixes/issues/120-sdist-handoff.md)
- [B121. Согласовать импорт xml_digest в новых скриптах O20](../../bug-fixes/issues/121-o20-xml-import.md)

## Исходная диагностика

Рабочее дерево с уже начатыми T30/B113/B114, Rust 1.88.0, rustfmt 1.8.0,
Clippy 0.1.88, Python 3.14.0, uv 0.8.14, pre-commit 4.6.2 (системный 4.5.1),
mypy 1.20.2, Pyright 1.1.411, Node 24.20.0. В процессе исходных замеров
изменялись файлы и HEAD (9377df5 → d9e6fd2 → a911802). Диагностика относится к рабочему
дереву на момент каждого запуска. CI в репозитории отсутствовал.

- Четыре отдельных cargo fmt --check и cargo clippy --locked --all-targets
  с -D warnings уже проходили с начатыми правками. Дополнительный аудит
  pedantic, indexing_slicing и arithmetic_side_effects (уникальные места
  с учётом правила, файла, строки и текста) дал 167/250/44/346 для
  root/domain/application/adapters. Из них 127 обращений по индексу,
  347 арифметических операций, 333 pedantic. В pedantic преобладают
  missing_errors_doc (92), must_use_candidate (42), default_trait_access (34),
  format_push_string (25) и option_option (24, в том числе трёхсостоянийные
  патчи PyO3). Полные группы оставлены для аудита. Например, срез EOCD имеет
  размер 22 по типу, буфер сравнения режется по chunks(buffer.len()), а
  сложение двух u32 выполняется в u64. Проверены преобразования в ZIP,
  quick-xml, координатах и на границе Python. Для входных данных см. B115.
- Ruff 0.16.0 в рабочем дереве дал 290 замечаний. PT018 122, RUF043 86,
  RUF036 29, PT011 22, PT012 20, PERF401 6, B905 2, C420/RUF005/RUF022 по 1.
  В workbook.py 217, ruxcel.pyi 29, остальных installed-тестах 22,
  scripts 7, benchmarks 15. Форматирование учитывается здесь, исходный
  format --check . захватил также Markdown (24 файла требуют изменений).
- Pyright strict после исключения окружений дал 475 ошибок и предупреждение
  на 60 файлах, из них 343 в workbook.py (в основном lambda в pytest.param),
  остальные в benchmark helpers, скриптах, соседних тестах и valid.py.
  mypy с явными путями выявил possibly-undefined в probe.py O20,
  unreachable в workbook.py и промежуточное рассогласование имени check_targets.
  stubtest на старой установке дал 16 ошибок (B113 и вложенный нативный модуль).
- Окружение отдельно — системные Ruff и Pyright отсутствовали, uv требовался
  доступ к кешу, анализ захватывал локальные артефакты (B117).

В таблице сохранены отдельные исходные прогоны Ruff, mypy и Pyright.
В Pyright преобладают reportUnknownLambdaType (175), reportUnknownMemberType
(149), reportUnknownArgumentType (60), reportPrivateUsage (35),
reportUnknownVariableType (33) и reportPossiblyUnboundVariable (15).
Остальные — reportArgumentType (5), reportCallIssue, reportIncompatibleMethodOverride,
reportUnusedVariable и предупреждение reportMissingModuleSource для pandas.

| Файл | Ruff | mypy | Pyright strict |
| --- | --- | --- | ---: |
| `benchmarks/common/cache.py` | — | — | 4 |
| `benchmarks/common/pairs.py` | — | — | 5 |
| `benchmarks/common/validate.py` | — | — | 5 |
| `benchmarks/internal/insert_rows.py` | PT018 | — | — |
| `benchmarks/internal/multisheet.py` | — | — | 1 |
| `benchmarks/internal/preparation.py` | PERF401 | — | 2 |
| `benchmarks/internal/scalar.py` | — | — | 3 |
| `benchmarks/internal/streaming.py` | RUF036 | — | — |
| `benchmarks/internal/structural.py` | — | — | 3 |
| `benchmarks/internal/template_blocks.py` | PT018 × 4 | — | — |
| `benchmarks/internal/write_memory.py` | PERF401 | — | 16 |
| `benchmarks/results/o18/probe.py` | B905 | — | 1 |
| `benchmarks/results/o19/compare.py` | RUF005, B905 | — | — |
| `benchmarks/results/o19/fixed.py` | — | — | 1 |
| `benchmarks/results/o19/phases.py` | PERF401 | — | 2 |
| `benchmarks/results/o20/probe.py` | — | possibly-undefined × 12 | 19 |
| `benchmarks/run.py` | PERF401 × 2 | — | 13 |
| `benchmarks/tests/test_runner.py` | — | — | 14 |
| `benchmarks/tests/test_validation.py` | PT011 | — | — |
| `benchmarks/xlsxwriter/write_matrix.py` | — | — | 3 |
| `ruxcel.pyi` | RUF022, RUF036 × 28 | — | — |
| `scripts/check_api_docstrings.py` | — | — | 8 |
| `scripts/check_release.py` | — | — | 6 |
| `scripts/mkdocs_hooks.py` | — | — | 6 |
| `scripts/prepare_zip64_samples.py` | PT018 × 6 | — | — |
| `scripts/test_check_release.py` | PT011 | attr-defined | 1 |
| `tests/e2e/installed/scalar_export.py` | PT018 × 6 | — | — |
| `tests/e2e/installed/source_values.py` | PT018 | — | 5 |
| `tests/e2e/installed/stream_limits.py` | PT012, PERF401, RUF043 × 6 | — | 2 |
| `tests/e2e/installed/table_body.py` | PT012, RUF043, PT018 × 4 | — | 12 |
| `tests/e2e/installed/workbook.py` | PT011 × 20, PT018 × 100, RUF043 × 78, PT012 × 18, C420 | unreachable | 343 |
| `tests/e2e/installed/zip_limits.py` | RUF043 | — | — |
| `tests/e2e/typecheck/valid.py` | — | — | 1 |

В исходном аудите Rust указаны уникальные места по группам. Отдельно учтено
одно срабатывание в развёртке макроса при проверке adapters.

| Файл | pedantic | indexing_slicing | arithmetic_side_effects |
| --- | ---: | ---: | ---: |
| `src/lib.rs` | 77 | 35 | 55 |
| `src/domain/dense.rs` | 11 | 10 | 23 |
| `src/domain/formulas.rs` | 7 | 12 | 35 |
| `src/domain/limits.rs` | 5 | 0 | 3 |
| `src/domain/operations.rs` | 28 | 5 | 32 |
| `src/domain/styles.rs` | 3 | 0 | 0 |
| `src/domain/table_sort.rs` | 9 | 7 | 10 |
| `src/domain/template.rs` | 13 | 1 | 19 |
| `src/domain/values.rs` | 1 | 0 | 0 |
| `src/domain/workbook.rs` | 10 | 0 | 6 |
| `src/application/template_service.rs` | 9 | 5 | 4 |
| `src/application/workbook_service.rs` | 26 | 0 | 0 |
| `adapters (макрос core)` | 1 | 0 | 0 |
| `src/adapters/classic_zip.rs` | 0 | 1 | 2 |
| `src/adapters/filesystem.rs` | 3 | 1 | 1 |
| `src/adapters/ooxml.rs` | 84 | 22 | 82 |
| `src/adapters/ooxml/batch.rs` | 5 | 1 | 8 |
| `src/adapters/ooxml/dxf.rs` | 1 | 0 | 0 |
| `src/adapters/ooxml/load.rs` | 1 | 3 | 7 |
| `src/adapters/ooxml/scalar.rs` | 3 | 5 | 6 |
| `src/adapters/ooxml/tables.rs` | 0 | 2 | 5 |
| `src/adapters/ooxml/text.rs` | 1 | 0 | 1 |
| `src/adapters/patcher.rs` | 35 | 17 | 48 |

## Answer

- Для каждого манифеста включены запреты на unsafe, игнорирование must_use,
  недоступные публичные элементы, необоснованные allow, panic, todo,
  unimplemented, dbg, unwrap/expect и четыре вида опасных cast. Компоненты ZIP,
  XML, записи координат и PyO3 используют проверяемые преобразования либо
  локальные `#[expect(..., reason = ...)]` с указанием инварианта.
  В тестах разрешены unwrap, expect и panic. Изменение проверок описано в README.
- Для четырёх `cargo check --lib --locked --message-format=json` сравнены
  артефакты целевых crates с `cargo clippy --locked --all-targets --message-format=json`.
  Библиотечные targets и features совпали, включая корневой cdylib с
  default и extension-module. Clippy дополнительно проверяет тестовые targets.
  После сравнения отдельный cargo check убран из hooks. Аудит по каждому
  манифесту выполнен с `-W clippy::pedantic -W clippy::indexing_slicing -W clippy::arithmetic_side_effects`.
  Для постоянного запрета выбраны числовые cast, значительная часть остальных
  мест зависит от проверенных границ буфера, типов и соглашений API.
- Ruff проверяет .py и .pyi. В ruxcel.pyi оставлены docstrings и литералы
  для документации (PYI021, PYI054). Исключения для похожих символов касаются
  русского текста, математики и Unicode в тестах. Обе проверки типов работают
  в strict без глобальных послаблений. Точечные исключения с кодами сохранены
  у намеренно некорректных вызовов, проверки имитации dtype, NumPy scalars
  и отсутствующих в typeshed кодов memoryview. Публичный пакет сверяется
  после принудительной установки. Ограничение для бинарного модуля описано в B113.
- `uv lock --check`, `ruff check .`, `ruff format --check .`, `mypy .`,
  `pyright` и `pre-commit validate-config` прошли. Прошёл 21 адресный запуск.
  Отдельно проверены новые файлы и два намеренно ошибочных примера (B116).
- `pre-commit run --all-files --show-diff-on-failure` прошёл за 6.34 и
  6.56 с. `pre-commit run --hook-stage pre-push --all-files` прошёл за
  107.97 с, повтор той же стадии через `make lint` за 94.22 с.
  Время локальное, часть проверок совпала со сборкой и проверкой архивов.
  После каждой команды совпали SHA-256 всех 1488 файлов дерева с учётом
  новых исходников и локальной конфигурации редактора, без артефактов сборки.
- `cargo test --locked --all-targets` по манифестам дал 10 + 34 + 5 + 37
  успешных тестов. В `benchmarks/tests` и `scripts/test_check_release.py`
  прошли 76 тестов. `python -m pytest -q tests/e2e` прошёл на промежуточной
  сборке (9 тестов). После уточнения сигнатур и состава sdist оба архива
  собраны заново и проверены через check_release.py. В двух изолированных
  окружениях повторно прошли все 2952 сценария установленного пакета
  и проверки примеров обоими анализаторами. `make docs` проверил docstrings,
  выполнил пять примеров и собрал сайт с MkDocs strict.
- Обновлены локальные настройки VS Code, исключённые из Git согласно T29.
  Установлен отсутствовавший Git hook pre-push. Проверены конфигурации и
  локальные команды CI. Интерфейс VS Code и запуск на GitHub не проверялись.
  Измерения библиотеки не запускались. У 15 файлов raw.jsonl, manifest.json
  и summary.md исходных серий O20 контрольные суммы совпали.

### Обновление develop перед отправкой

После fast-forward до e9b36e7 в проверку вошли десять новых Python-файлов
и изменения O20. На совмещённом дереве Clippy выявил пять преобразований
с риском усечения и один unwrap, mypy выдал 18 ошибок, Pyright — 80.
Исправлен импорт валидатора (B121). Сохранены новые алгоритмы O20,
включая сопоставление разных групп измерений в compare.py. До и после
форматирования этого скрипта синтаксические деревья совпали.

После совмещения `make lint-rust-all` и 87 Rust-тестов прошли.
`ruff check .` и `ruff format --check .` охватили 73 файла, оба
анализатора типов — 72 файла и отдельно проверяемый invalid.py.
