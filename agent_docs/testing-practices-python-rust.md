# Исследование: тестирование XLSX-библиотек на Python и Rust

Дата проверки: 2026-09-07.

## Контекст Ruxcel

Ruxcel — Python-библиотека с Rust-core через PyO3 для создания, чтения и
best-effort редактирования XLSX. Сейчас e2e-набор собирает wheel и sdist,
устанавливает каждый в чистое virtualenv и выполняет небольшой сценарий через
публичный API. Нормативная [спецификация](tasks/excel-engine/spec.md#testing-decisions)
уже задаёт основной seam: публичный API → bytes round-trip → наблюдаемая модель,
плюс независимая ZIP/XML-проверка и ручная приёмка в Excel.

Для исследовательских заметок отдельной конвенции или каталога нет; файл
размещён в `agent_docs/` рядом с локальной документацией.

## Проверенные аналоги

| Проект | Что именно делают | Практика, применимая к Ruxcel |
| --- | --- | --- |
| [XlsxWriter](https://github.com/jmcnamara/XlsxWriter) (Python, writer) | Тесты разложены по компонентам (`worksheet`, `format`, `chart` и т. п.); отдельный каталог [comparison](https://github.com/jmcnamara/XlsxWriter/tree/main/xlsxwriter/test/comparison) содержит более 1 000 файлов. Авторская [история изменений](https://github.com/jmcnamara/XlsxWriter/blob/main/Changes) фиксирует, что свыше 900 тестов сравнивают результат с файлами, созданными Excel, byte-for-byte. | Для сериализатора нужны маленькие тесты поведения и versioned golden XLSX fixtures из Excel. Golden-файл должен покрывать один объект/edge case, а не весь API. |
| [python-calamine](https://github.com/dimastbk/python-calamine) (Python bindings к Rust `calamine`) | Проект использует maturin и Pytest ([manifest](https://github.com/dimastbk/python-calamine/blob/master/pyproject.toml)). В [tests](https://github.com/dimastbk/python-calamine/tree/master/tests) лежат реальные XLS/XLSX/XLSB/ODS fixtures; [test_base.py](https://github.com/dimastbk/python-calamine/blob/master/tests/test_base.py) параметризует форматы, path/file-like входы и ожидаемые ошибки, а [conftest.py](https://github.com/dimastbk/python-calamine/blob/master/tests/conftest.py) даёт ожидаемые typed Python-значения. Необязательная pandas-интеграция проверяется с `skipif`, когда extra нет ([test_pandas.py](https://github.com/dimastbk/python-calamine/blob/master/tests/test_pandas.py)). | Границу PyO3 стоит тестировать из Python: одинаковый публичный контракт для path/bytes и корректные Python exceptions. Optional adapters проверять отдельными тестами с явным skip при отсутствии extra. |
| [rust_xlsxwriter](https://github.com/jmcnamara/rust_xlsxwriter) (Rust, writer) | Репозиторий держит отдельный integration suite: `tests/integration/*.rs` и парные ожидаемые `tests/input/*.xlsx` ([integration](https://github.com/jmcnamara/rust_xlsxwriter/tree/main/tests/integration), [fixtures](https://github.com/jmcnamara/rust_xlsxwriter/tree/main/tests/input)). Файлы названы по одному сценарию (`array_formula01`, `autofilter00`, …), поэтому добавление регрессии не размывает набор. | Для writer/patcher Ruxcel использовать парные `case.py`/`case.xlsx` либо один тест с явно названным fixture; сравнивать семантику и ZIP/XML-пакет, не случайные timestamp/byte layout Ruxcel. |
| [calamine](https://github.com/tafia/calamine) (Rust, reader; выбранный backend Ruxcel) | В [fixture corpus](https://github.com/tafia/calamine/tree/master/tests) есть форматы XLS/XLSX/XLSB/ODS, 1900/1904 dates, merges, formulas, password/malformed/OOM и файлы, привязанные к issue. [Cargo manifest](https://github.com/tafia/calamine/blob/master/Cargo.toml) содержит `rstest` для parameterized Rust-тестов и Criterion для benchmarks; release notes отдельно фиксируют добавление regression fixture для quoted date format ([releases](https://github.com/tafia/calamine/releases)). | Хранить минимальный fixture с именем дефекта для каждой найденной несовместимости reader/patcher; передавать его через публичный Python seam. Benchmark и функциональный fixture — разные артефакты. |

## По видам тестов

| Вид | Наблюдение в первичных источниках | Решение для Ruxcel |
| --- | --- | --- |
| Unit | XlsxWriter группирует тесты по внутреннему компоненту; rust_xlsxwriter держит отдельные Rust integration cases. | Добавлять Rust unit test только для чистой логики, которую публичный bytes round-trip не локализует: адресация, валидация имени, даты, преобразование формулы. |
| Public/integration | python-calamine проверяет скомпилированный Python API на файлах, paths и file-like объектах; текущий Ruxcel уже проверяет wheel/sdist после установки. | Сохранить текущий artifact-install smoke test и сделать главным тестом API round-trip, а не доступ к IR/OperationLog. |
| Fixtures/regressions | Все четыре аналога хранят настоящие spreadsheet fixtures; у writer-ов есть эталоны Excel, у reader-а calamine — corpus форматов и дефектов. | Начать с малого набора контролируемых XLSX: базовые values/types, styles/formulas, Table, Pivot/sortState и один no-op/edit. Добавлять fixture только вместе с поддерживаемым контрактом или дефектом. |
| Compatibility | XlsxWriter проверяет output против Excel-generated файлов; Ruxcel specification дополнительно требует ZIP/XML и desktop Excel checklist. | Не заменять независимую ZIP/XML-проверку повторным открытием тем же backend-ом. Excel fixture — источник ожидаемого поведения, не единственный оракул. |
| Property-based | В проверенных manifests и тестовых деревьях не подтверждён Hypothesis/proptest/quickcheck; используются table/fixture parameterization. | Не добавлять property testing сейчас. Вернуться к нему при появлении алгоритма с большим пространством входов — например, преобразование ссылок при `insert_rows` или parser диапазонов. |

## Вывод

Текущий курс Ruxcel верный: публичный Python seam и проверка установленных
артефактов. Следующее минимальное усиление — не отдельный тестовый фреймворк, а
маленькие Excel-generated regression fixtures с независимой ZIP/XML-валидацией;
Rust unit tests добавлять только для чистой логики, которую такой seam не
диагностирует.

Все внешние ссылки выше ведут на официальные репозитории и исходники самих
проектов; вторичные обзоры не использовались.
