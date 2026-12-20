# Desktop Excel release checklist

[E46](issues/46-desktop-excel-acceptance.md) · [входные файлы](acceptance-matrix.md#входы-для-desktop-excel) · [тесты и генераторы](../../../tests/e2e/installed/workbook.py)

Владелец [подтвердил ручную проверку 0.1.0](issues/46-desktop-excel-acceptance.md#answer).
Ниже приведены входные данные, локальные наблюдения Ruxcel и ожидаемые
результаты. Таблицы оставлены для повторного прогона после
[автоматической приёмки](acceptance-matrix.md) на Windows 11 с актуальным desktop Excel.

## Начало проверки на Windows 11

Распакуйте архив и откройте `results.txt`. Сборка указана в `BUILD.txt`.
В комплекте 23 книги. Используйте копии. В каждом случае фиксируйте отказ,
предупреждение или восстановление, значения и видимые изменения. Для полного
пересчёта нажмите Ctrl+Alt+F9. Для обновления сводной используйте «Данные →
Обновить всё». Сохраните форму, выходные книги Excel и журналы восстановления.

Для заключительной проверки нужен [исходник со сводной из Excel](#контроль-с-исходной-сводной-таблицей-excel).
Передайте `excel-source.xlsx` вместе с результатами первого прохода. Агент
подготовит три варианта `native-*.xlsx`. Команды Bash ниже предназначены
для подготовки комплекта в репозитории. В Windows их выполнять не нужно.

Перед открытием и после проверки сверьте хеши оригиналов в PowerShell
из каталога с `SHA256SUMS`. При расхождении запросите новый комплект.

```powershell
$rows = @(Get-Content -LiteralPath .\SHA256SUMS)
$names = foreach ($line in $rows) {
    if ($line -notmatch '^([a-fA-F0-9]{64})  ([a-z0-9-]+\.xlsx)$') {
        throw "Invalid manifest entry $line"
    }
    $expected, $file = $Matches[1], $Matches[2]
    $hash = Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop
    if ($hash.Hash -ne $expected) { throw "SHA-256 mismatch $file" }
    $file
}
if ($names.Count -ne 23 -or @($names | Sort-Object -Unique).Count -ne 23) {
    throw "Expected 23 distinct workbooks"
}
```

Не отключайте предупреждения и защиту Excel. Не запускайте макросы,
не переходите по ссылкам. Сверяйте результат до пересчёта, после него и
после повторного открытия. Фиксируйте пропуски с причиной. Восстановление
книги считается расхождением даже при совпадении итогов.

Для первого прохода соберите `E46-Windows-pass1.zip` с BUILD.txt,
результатами, эталонами вставки, `excel-source.xlsx` и копиями с расхождениями.
После получения трёх книг `native-*.xlsx` сохраните дополненный протокол
и доказательства в `E46-Windows-pass2.zip`.

## Подготовка комплекта

В Bash на Linux из корня чистого Git checkout проверяемой ревизии с установленным
wheel, NumPy и pytest. В WHEEL указать полный путь к архиву wheel, в PY —
полный путь к Python установленного окружения. Для каждой сборки
использовать новые каталоги. Записать базовый
коммит и хеш именно тех исходников, из которых собран проверяемый пакет.

```bash
set -eu
mkdir -p target
tests="$(mktemp -d target/e46-tests-XXXXXXXX)"
pack="$(mktemp -d target/desktop-excel-XXXXXXXX)"
"$PY" -I -m pytest -q tests/e2e/installed/*.py \
  -k 'test_desktop_ or test_excel_acceptance_' --basetemp="$tests"
find "$tests" -type f -name '*.xlsx' -exec cp -t "$pack" -- {} +
"$PY" -I scripts/prepare_zip64_samples.py "$pack"
"$PY" -I scripts/check_excel_samples.py "$pack" > "$pack/validation.txt"
cp agent_docs/tasks/excel-engine/desktop-excel-checklist.md "$pack/"
cp agent_docs/tasks/excel-engine/desktop-excel-results.txt "$pack/results.txt"
git ls-files -- Cargo.toml Cargo.lock pyproject.toml ruxcel.pyi py.typed src \
  | LC_ALL=C sort | xargs sha256sum > "$pack/sources.sha256"
{
  git rev-parse HEAD
  (cd "$pack" && sha256sum sources.sha256)
  "$PY" -I scripts/verify_installation.py "$WHEEL"
} > "$pack/BUILD.txt"
(cd "$pack" && sha256sum *.xlsx > SHA256SUMS && sha256sum -c SHA256SUMS)
(cd "$pack" && "$PY" -m zipfile -c ../"$(basename "$pack")".zip *.xlsx *.md *.txt SHA256SUMS sources.sha256)
sha256sum "$pack.zip"
printf 'Комплект %s\n' "$pack"
```

Ожидаются 12 тестов и 17 XLSX. [Генератор образцов ZIP64](../../../scripts/prepare_zip64_samples.py)
добавляет шесть файлов. Проверяются публичный API, сохранение, повторное
открытие, XML формул и разметки, MIME и связи частей пакета. Входные Pivot
собраны из синтетического OOXML. Открытие без восстановления, пересчёт
и refresh в Excel требуют отдельной проверки.

## Протокол ручного прогона

| Ruxcel / ревизия wheel | Windows 11 / build | Desktop Excel / build | Дата / исполнитель | Ссылка на комплект и SHA256SUMS |
|---|---|---|---|---|
| — | — | — | — | — |

В таблицах ниже `—` означает «не проверено». Для каждого пункта указать
фактический результат и ссылку на файл в комплекте. Отдельно записать
текст repair dialog и приложить журнал восстановления, если он появился.
Расхождения завести в [bug-fixes](../bug-fixes/map.md) до закрытия E46.
После исправления повторить затронутые пункты с новой ревизией и сохранить
предыдущие наблюдения. Из release notes дать ссылку на заполненный протокол.

## Отчёты и Pivot

Открыть каждую книгу отдельно. Сначала записать наличие repair dialog,
уведомление о refresh и фактические значения сразу после открытия. Затем
выполнить полный пересчёт формул и обновить сводную таблицу вручную.
В копии заменить `Report!A3` с 10 на 11, повторить пересчёт и refresh.
В таблице пары чисел означают значения до и после этой замены.

| Файл | Report!A2 | Ожидается Report!C2 | Ожидается Summary!A2 | Открытие | Пересчёт | Refresh и источник | Оформление и сортировка |
|---|---:|---|---|---|---|---|---|
| `created.xlsx` | 20 | 30 → 31 | 30 → 30, обычное число | — | — | неприменимо | — |
| `noop.xlsx` | 20 | 30 → 31 | 30 → 31 | — | — | — | — |
| `edited.xlsx` | 40 | 50 → 51 | 50 → 51 | — | — | — | — |
| `rendered.xlsx` | 50 | 60 → 61 | 60 → 61 | — | — | — | — |

- До открытия во всех четырёх книгах `Report!C2` содержит `=SUM(A2:A3)`
  с cache 30, `Summary!A2` содержит 30. В rendered значение Report!A2 получено из
  `{{ root.amount }}` и должно быть числом.
- В `Report` проверить Table `Sales` в A1:A3, заголовок Amount, порядок по
  убыванию, стиль `TableStyleMedium2`, два десятичных знака в A2:A3,
  жирный Total в объединении C1:D1, высоту строки 1 в 24 пт, ширину A
  около 18 и закрепление первой строки.
- В трёх книгах с Pivot проверить признак сортировки Amount по убыванию
  (`sortState` для A2:A3) и цветовую шкалу A2:A3 от красного при 10
  до зелёного при 40. В `created.xlsx` данные физически отсортированы,
  Pivot, `sortState` и цветовая шкала не добавлялись.
- На `Summary` проверить, что `SalesPivot` занимает A1:A2, источник —
  Table `Sales`, значение Total суммирует Amount. Во входном cache две
  записи 20 и 10. У результата Ruxcel запрошен `refreshOnLoad=1`.
  Отдельно отметить автоматическое обновление, запрос Excel и результат
  ручного обновления. Проверить сохранность источника после сохранения копии.

### Контроль с исходной сводной таблицей Excel

В отдельной копии `created.xlsx` в Excel заново отсортировать Sales по
убыванию и создать описанную шкалу. Очистить Summary!A1:A2. Вставить
сводную по имени таблицы Sales на существующий лист Summary с началом
в A1. Добавить Amount только в значения, выбрать сумму, назвать поле
Total и сводную SalesPivot. Сохранить данные источника вместе с книгой.
Проверить итог 30 после повторного открытия. Сохранить исходник как
`excel-source.xlsx` отдельно от результатов.

Скопировать исходник в `$pack/excel-source.xlsx`. Из корня репозитория
запустить ту же установленную сборку. В отдельном пустом каталоге
получатся три варианта для сравнения с исходником. Для каждого результата
команда независимо от reader проверяет ZIP, MIME и связи частей от корня
до Sales, SalesPivot и записей общего для книги и сводной таблицы cache.
Проверка рассчитана на описанную книгу с одной сводной таблицей в обычном
формате XLSX.

```bash
native="$(mktemp -d target/e46-native-XXXXXXXX)" &&
"$PY" -I - "$pack/excel-source.xlsx" "$native" <<'PY'
import sys
from pathlib import Path
from posixpath import join, normpath, split
from xml.etree import ElementTree as XML
from zipfile import ZipFile

import ruxcel
sys.path.insert(0, str(Path("tests/e2e/installed").resolve()))
from workbook import assert_package_relationships

def check_package(path: Path) -> None:
    assert_package_relationships(path.read_bytes())
    ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    key = f"{{{ns}}}id"
    with ZipFile(path) as archive:
        types = XML.fromstring(archive.read("[Content_Types].xml"))

        def linked(owner: str, kind: str, rid: str | None = None) -> tuple[str, XML.Element]:
            folder, name = split(owner)
            rels = XML.fromstring(archive.read(join(folder, "_rels", name + ".rels")))
            matches = rels.findall(f"{{*}}Relationship[@Type='{ns}/{kind}']")
            (link,) = [item for item in matches if rid is None or item.get("Id") == rid]
            assert link.get("TargetMode", "Internal") == "Internal"
            part = normpath(join(folder, link.attrib["Target"])).lstrip("/")
            (entry,) = types.findall(f"{{*}}Override[@PartName='/{part}']")
            subtype = "sheet.main" if kind == "officeDocument" else kind
            mime = f"application/vnd.openxmlformats-officedocument.spreadsheetml.{subtype}+xml"
            assert entry.attrib["ContentType"].lower() == mime.lower(), part
            return part, XML.fromstring(archive.read(part))

        book, root = linked("", "officeDocument")
        linked(book, "styles")
        linked(book, "sharedStrings")
        sheets = {s.attrib["name"]: s.attrib[key] for s in root.findall("{*}sheets/{*}sheet")}
        report, sheet = linked(book, "worksheet", sheets["Report"])
        (table,) = sheet.findall("{*}tableParts/{*}tablePart")
        _, sales = linked(report, "table", table.attrib[key])
        assert sales.get("displayName") == "Sales" and sales.get("ref") == "A1:A3"
        summary, _ = linked(book, "worksheet", sheets["Summary"])
        output, pivot = linked(summary, "pivotTable")
        assert pivot.get("name") == "SalesPivot"
        (entry,) = root.findall("{*}pivotCaches/{*}pivotCache")
        assert entry.attrib["cacheId"] == pivot.attrib["cacheId"]
        cache, definition = linked(book, "pivotCacheDefinition", entry.attrib[key])
        assert linked(output, "pivotCacheDefinition")[0] == cache
        assert definition.get("refreshOnLoad") in ("1", "true")
        assert definition.find("{*}cacheSource/{*}worksheetSource[@name='Sales']") is not None
        _, records = linked(cache, "pivotCacheRecords", definition.attrib[key])
        assert len(records.findall("{*}r")) == 2

source, output = map(Path, sys.argv[1:])
for mode, amount in (("noop", 20), ("edited", 40), ("rendered", 50)):
    workbook = ruxcel.Workbook.open_edit(source)
    if mode == "edited":
        workbook.worksheet("Report").write("A2", number=amount)
    elif mode == "rendered":
        workbook.worksheet("Report").write("A2", text="{{ root.amount }}")
        template = ruxcel.Workbook.open_template_bytes(workbook.to_bytes())
        workbook = template.render({"amount": amount})
    path = output / f"native-{mode}.xlsx"
    workbook.save(path)
    check_package(path)
    assert ruxcel.Workbook.open_read(path).worksheet("Report").cell("A2").number == amount
    print(path)
PY
```

Повторить действия для отчётов. Сопоставить диапазон и имя источника,
сортировку, стили, формулы, автообновление и сумму с исходником Excel.
При отказе чтения сохранить исходник и точную ошибку.

| Книга | Открытие и оформление | C2 и Summary!A2 после пересчёта и refresh | Факт, источник и сортировка |
|---|---|---|---|
| `excel-source.xlsx` | — | 30 и 30 | — |
| `native-noop.xlsx` | — | 30 и 30 | — |
| `native-edited.xlsx` | — | 50 и 50 | — |
| `native-rendered.xlsx` | — | 60 и 60 | — |

## Итоги Table

Открыть каждую книгу без изменения размера таблиц. До первого сохранения проверить
видимость последней строки и включённый признак строки итогов. После
пересчёта сверить все числа. Затем сохранить копию и открыть её снова.

| Файл | Исходный dimension Report / Fields | Открытие | Видимость A3 и A4:I4 | Итоги и фильтр | Повторное открытие |
|---|---|---|---|---|---|
| `totals-created.xlsx` | A1:A3 / A1:I4 | — | — | — | — |
| `totals-edited.xlsx` | A1:A3 / A1:I4 | — | — | — | — |
| `totals-rendered.xlsx` | A1:A3 / A1:I4 | — | — | — | — |

1. На `Report` у Sales `table.ref=A1:A3`. Под заголовком Amount одна
   строка со значением 5. В A3 ожидается 5 по `=SUBTOTAL(109,[Amount])`.
   Заменить A2 на 9 и проверить итог 9. Во всех
   трёх книгах `dimension` включает итоги обеих таблиц. Сверить видимость
   A3 на Report и всей строки A4:I4 на Fields с `totals-created.xlsx`.
2. На `Fields` проверить Metrics в A1:I4. В H1 между A и B находится
   возврат каретки (CR), в I1 буквальная строка `A_x000D_B`. Проверить,
   что у них разные итоги. G и H ссылаются на G2:G3 и H2:H3, в B
   экранирован `@`. Проверить отсутствие ошибок формул и лишних строк.
3. Оставить фильтром Amount только 20. Строка итогов должна остаться
   видна. Снять фильтр и проверить возврат исходных итогов. Таблицы
   без строк данных рассматриваются [отдельно](#исходные-таблицы-без-строк-данных).

| Fields | A Amount | B @Amount | C Average | D Count | E Min | F Max | G FILTER(X) | H A␍B | I A_x000D_B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Строка 2 | 10 | 100 | 2 | 4 | 9 | 5 | 6 | 8 | 10 |
| Строка 3 | 20 | 300 | 8 | 3 | 3 | 12 | 7 | 9 | 9 |
| SUBTOTAL | 109 | 109 | 101 | 103 | 105 | 104 | 109 | 109 | 109 |
| Итог 4 | 30 | 400 | 5 | 2 | 3 | 12 | 13 | 17 | 19 |
| Только 20 | 20 | 300 | 8 | 1 | 3 | 12 | 7 | 9 | 9 |

## Исходные таблицы без строк данных

Откройте обе книги. Сразу запишите, не изменил ли Excel размер таблиц,
не добавил ли строки и не восстановил ли части пакета. Сравните с копиями
после пересчёта, сохранения и повторного открытия.

| Файл | Report A1:A1 | Report C1 | Fields A1:B2 | Стиль обеих таблиц | Источник SalesPivot |
|---|---|---|---|---|---|
| `empty-source.xlsx` | Sales | before | Metrics | TableStyleMedium2 | Sales |
| `empty-edited.xlsx` | Orders | after | Results | TableStyleDark2 | Orders |

На Report в A1 стоит Amount. В Fields заголовки Amount и Blank, строка 2
является строкой итогов. A2 содержит `=6*7` и даёт 42, B2 пуста, A4 содержит
`keep`. На Summary в A1:A2 находится SalesPivot с полем Total, исходным
значением 0 и пустым кешем. Запишите результат обновления при открытии
и вручную. В копии расширьте таблицу Report до A1:A2, введите в A2 число 7,
обновите сводную и проверьте сумму 7. Запишите любые отличия двух книг.

## Текст и логические значения

На Report в `source-values.xlsx` и `edited-values.xlsx` проверьте A2
с ведущими нулями `0012` и A3 с текстом `=A1+B1`. Обе ячейки текстовые.
B2 и B3 содержат FALSE и TRUE. C2 и C3 содержат `=NOT(B2)` и `=NOT(B3)`.
После пересчёта ожидаются TRUE и FALSE. D2 равно 1 в исходной книге и 2
после правки. В копии установите B2 в TRUE, проверьте C2 = FALSE.
После повторного открытия проверьте текст, значения и формулы.

## Малые образцы ZIP64

Для каждой строки открыть все три файла. Проверить отсутствие восстановления,
жирный шрифт и два десятичных знака у Data!A1, формулу `=A1*2` в B1,
ошибку `#N/A` (`#Н/Д`) в C1 и текст в D1. Заменить A1 в копии, пересчитать
и проверить B1. Записать результат каждого файла отдельно в `results.txt`.

| Контроль | ZIP64 части | ZIP64 части и каталога | D1 | A1 | B1 |
|---|---|---|---|---|---|
| `zip32-new.xlsx` | `zip64-part-new.xlsx` | `zip64-directory-new.xlsx` | new | 10 → 11 | 20 → 22 |
| `zip32-edited.xlsx` | `zip64-part-edited.xlsx` | `zip64-directory-edited.xlsx` | edited | 21 → 22 | 42 → 44 |

Варианты ZIP64 получены принудительной перепаковкой финальных частей.
Эти образцы проверяют структуру архива на Windows 11. Поддержку больших
размеров и совместимость с Excel для Mac по ним установить нельзя.

## Вставка целой строки

В `before-insert-N.xlsx` на листе `Sales Data` находятся 10, 20 и 30
в B3:B5, Group в C3, одна гиперссылка `https://example.com` с текстом
Details в D3:D5 и End в B7. Закреплены первые пять строк и колонка A.
В `Summary!A1` находится `=SUM('Sales Data'!$B$3:$B$5)`,
в A2 — `='Sales Data'!B3+'Sales Data'!$B4+'Sales Data'!B$5`.

**Эталон Excel.** Для каждой строки таблицы взять чистую копию входа,
открыть без восстановления, выделить строку N целиком и вставить одну
строку перед ней. Сохранить под новым именем `excel-insert-N.xlsx`,
для варианта внутри merge — `excel-insert-4-merge.xlsx`. Записать действия
при предупреждении Excel. Зафиксировать реальные координаты и обе формулы
до сравнения с Ruxcel. При необходимости сопоставить в сохранённых копиях
`mergeCell@ref`, `hyperlink@ref` и цель в `.rels`, `pane` и `f` на Summary.
Ссылку открывать в браузере не требуется.

| Вход / действие в Excel | Открытие, вставка и End | Merge | Hyperlink, цель и текст D4 | Freeze panes | Обе формулы и значения | Эталон / расхождение |
|---|---|---|---|---|---|---|
| `before-insert-1.xlsx` перед 1 | — | — | — | — | — | — |
| `before-insert-4.xlsx` перед 4 без merge | — | без merge | — | — | — | — |
| `before-insert-1.xlsx` перед 4 внутри C3:C5 | — | — | — | — | — | — |
| `before-insert-7.xlsx` перед 7 | — | — | — | — | — | — |

**Результаты Ruxcel для сравнения.** Открыть каждую книгу `after-*.xlsx`
и сравнить с её эталоном. Проверить видимость End в B8 после вставки
и повторного открытия обеих копий. До вставки `dimension` листа равен
`B1:D7`, после вставки перед строкой 1 — `B2:D8`, перед 4 и 7 — `B1:D8`.
В таблице приведены ссылки на `Sales Data`
в формулах `Summary`. Вставленная ячейка колонки B пустая, исходные
числа сохраняются. Оба результата после пересчёта должны быть 60.
Проверить также изменение обоих результатов до 61 при замене 10 на 11.

В `after-insert-4.xlsx` сравнить отображение D4 с эталоном Excel
до сохранения и после повторного открытия. В XML у D4 есть стиль,
значение отсутствует, гиперссылка охватывает D3:D6. Записать, видна ли
пустая ячейка, URL или другой текст. Проверить сохранность диапазона и цели
ссылки. В openpyxl 3.1.5 обычное чтение подставляет URL, потоковое
возвращает `None`. Поведение Excel ещё не установлено.

| Результат Ruxcel | Merge | Ссылка | Закреплено строк / начало видимой части | A1, диапазон SUM | A2, три ссылки | Сравнение с Excel |
|---|---|---|---|---|---|---|
| `after-insert-1.xlsx` | C4:C6 | D4:D6 | 6 / B7 | `$B$4:$B$6` | `B4, $B5, B$6` | — |
| `after-insert-4.xlsx` | нет | D3:D6 | 6 / B7 | `$B$3:$B$6` | `B3, $B5, B$6` | — |
| `after-insert-7.xlsx` | C3:C5 | D3:D5 | 5 / B6 | `$B$3:$B$5` | `B3, $B4, B$5` | — |
| Перед 4 внутри C3:C5 | `ValueError` при `insert_rows(4)`, итоговой книги нет | — | — | — | — | — |

Внутри C3:C5 сравнить отказ с действиями Excel. При отличии сохранить
исходник, ссылки на эталоны и зарегистрировать расхождение.
Сверить результат с [контрактом вставки](spec.md) и записать расхождения.
