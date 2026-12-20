# 41: Подготовка PyPI-релиза

Type: task
Status: ready-for-human
Blocked by: 02, 40, 45

## What to build

Пользователь получает проверенный релизный wheel/sdist с финальными package metadata и README, готовый к публикации в PyPI.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно Implementation Requirements, и [глоссарий Ruxcel](../../../CONTEXT.md). Сохранять установку через `uv`/`maturin`; проверить именно собранные артефакты в чистом окружении и TestPyPI до production release.

## Acceptance criteria

- [x] Wheel и sdist проходят проверку metadata и устанавливаются в чистое окружение.
- [x] Собрать релизный sdist из чистого Git-снимка. Сверить полный список
  файлов архива. Включить исходники, файлы сборки, README, лицензию, файлы
  типизации и тесты. Исключить `agent_docs/`, `benchmarks/` и локальные
  неотслеживаемые файлы. Проверить чистую установку из этого архива до TestPyPI.
- [ ] README корректно отображается как описание пакета, а тестовый релиз доступен через TestPyPI.
- [ ] Для каждого согласованного target проверены release wheel, sdist,
  metadata, MIT license, typing files и соответствующий Python interpreter.
- [x] Зафиксированы команды, ревизия, версии инструментов и результаты
  проверки release-артефактов; локальная сборка не выдана за TestPyPI-проверку.

## Принятые решения

Матрица [45](45-release-support-matrix.md#comments) включает девять сочетаний
CPython и платформ. [MIT и copyright](../../tech-debt/issues/04-add-mit-license.md)
готовы. Приёмка [40](40-public-limits-and-compatibility-verification.md)
остаётся технической зависимостью. Локальная подготовка доступна заранее.
TestPyPI-публикацию выполняет владелец.

## Comments

2026-12-18 · [P5.1](../../benchmarks/grilling.md#p51) согласован. Чистая
ревизия исключает локальные файлы, но в предыдущий архив из снимка попали
внутренние документы и бенчмарки. Изменить правила упаковки sdist и
перепроверить результат. Предыдущие установки не подтверждают новый состав.
Окончательная приёмка артефактов после E40 не зависит от W1.
На `e92abdc` прототипы сайта уже отслеживаются под `agent_docs/`.
Проверить явное исключение всего каталога и при сборке из чистого снимка.

Добавлены package `description` и `readme` в Python и Cargo metadata,
локально собран sdist. Проверка wheel в чистом окружении и публикация в
TestPyPI требуют release build и доступа владельца к TestPyPI.
Результаты для итоговой ревизии здесь ещё не записаны.

## Answer

### Локальная проверка на Linux x86_64

Проверяемая ревизия `be98c36def9d36834f3169f362d09e484d27ef43`.
Взяты исходники из `git archive`, без незакоммиченных изменений.
Среда — glibc 2.39, CPython 3.12.3 и 3.14.0, uv 0.8.14, maturin 1.16.0,
rustc и cargo 1.88.0, PyO3 0.29.2, packaging 26.4 и Markdown 3.11.4.

Локальные артефакты лежат в `target/e41-be98c36/` и не входят в Git.

| Каталог | Артефакты Ruxcel 0.1.0 |
|---|---|
| `release/` | Два wheel для `cp312-cp312` и `cp314-cp314` с тегом `manylinux_2_34_x86_64`. Проверены через `maturin build --compatibility pypi --auditwheel check` |
| `dist/` | Общий sdist `ruxcel-0.1.0.tar.gz` и дополнительный локальный wheel `cp314-cp314-linux_x86_64` из `uv build` |

Во всех четырёх архивах совпадают Core Metadata 2.4, включая имя, версию,
описание, Python `>=3.12`, extras `arrow`, `pandas`, `polars` и MIT.
Сверены полный текст `LICENSE`, `py.typed` и `ruxcel.pyi` (в wheel —
`ruxcel/__init__.pyi`). В wheel проверены теги `WHEEL` и хеши `RECORD`.
Описание `text/markdown` совпало с README с точностью до завершающего
перевода строки. Локальный рендер показал заголовок, код Python и таблицу.

Прошли 5 из 5 установок без extras в отдельных пустых окружениях. Для
каждой версии Python проверены manylinux wheel и sdist, для 3.14 ещё и
нативный wheel. Везде прошли `uv pip check`, импорт через `python -I`,
пример README, чтение и изменение книги через bytes, сверка ячеек в XML и
проверка подсказок `ImportError` для трёх отсутствующих extras.

Проверены 2 из 9 сочетаний [матрицы](45-release-support-matrix.md#comments).
Остаются Linux x86_64 с CPython 3.13, macOS arm64 и Windows x86_64 с
CPython 3.12–3.14, а также [общая приёмка](40-public-limits-and-compatibility-verification.md).
Публикации не было. Доступность пакета и отображение README на TestPyPI
нужно проверить после тестовой публикации владельцем.

Для подготовки релиза использовать чистый Git-снимок. Сборка из рабочего
каталога может включить в sdist неотслеживаемые файлы. В sdist из снимка
также входят отслеживаемые `agent_docs/`, `benchmarks/` и `tests/`.
Перед публикацией проверить весь состав через `tar -tzf`. Правила упаковки
не менялись.

### Как повторить сборку и основные проверки

Запустить в Bash из корня репозитория. Нужны указанные интерпретаторы,
`maturin` и `python` с packaging и Markdown в PATH, а также кеши зависимостей
uv и Cargo для офлайн-сборки. Временный каталог должен быть новым.

```bash
set -euo pipefail
mkdir -p target
d=$(mktemp -d "$PWD/target/e41-XXXXXXXX")
mkdir "$d/source"
git archive be98c36def9d36834f3169f362d09e484d27ef43 | tar -xf - -C "$d/source"
export CARGO_NET_OFFLINE=true CARGO_TARGET_DIR="$d/cargo"
uv build --offline --python 3.14 -o "$d/dist" "$d/source"
maturin build --release --locked --offline --manifest-path "$d/source/Cargo.toml" \
  --compatibility pypi --auditwheel check --out "$d/release" -i python3.14 python3.12

python -I - "$d" <<'PY'
import csv
import sys
import tarfile
from base64 import urlsafe_b64encode
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import markdown
from packaging.metadata import Metadata
from packaging.utils import parse_wheel_filename

# Arrange
d = Path(sys.argv[1])
source = d / "source"
wheels = [*d.glob("dist/*.whl"), *d.glob("release/*.whl")]
paths = ("LICENSE", "README.md", "ruxcel.pyi", "py.typed")
dist_info = "ruxcel-0.1.0.dist-info"

# Act
with tarfile.open(d / "dist/ruxcel-0.1.0.tar.gz") as archive:
    info = archive.extractfile("ruxcel-0.1.0/PKG-INFO").read()
    files = {path: archive.extractfile(f"ruxcel-0.1.0/{path}").read() for path in paths}
metadata = Metadata.from_email(info, validate=True)
html = markdown.markdown(metadata.description, extensions=["fenced_code", "tables"])

# Assert
for path in paths:
    assert files[path] == (source / path).read_bytes()
assert (metadata.name, str(metadata.version), str(metadata.requires_python)) == ("ruxcel", "0.1.0", ">=3.12")
assert metadata.metadata_version == "2.4" and metadata.description_content_type.startswith("text/markdown")
assert set(metadata.provides_extra) == {"arrow", "pandas", "polars"}
assert metadata.license_expression == "MIT" and metadata.license_files == ["LICENSE"]
assert metadata.description.rstrip("\n") == (source / "README.md").read_text().rstrip("\n")
assert "<h1>Ruxcel</h1>" in html and "<table>" in html and 'class="language-python"' in html
assert len(wheels) == 3
for wheel in wheels:
    # Act
    name, version, _, tags = parse_wheel_filename(wheel.name)
    with ZipFile(wheel) as archive:
        headers = BytesParser().parsebytes(archive.read(f"{dist_info}/WHEEL"))
        record = f"{dist_info}/RECORD"
        rows = list(csv.reader(archive.read(record).decode().splitlines()))

        # Assert
        assert (name, version) == (metadata.name, metadata.version)
        assert set(headers.get_all("Tag")) == {str(tag) for tag in tags}
        for tag in tags:
            assert tag.interpreter == tag.abi and tag.interpreter in {"cp312", "cp314"}
            assert tag.platform.endswith("_x86_64")
            if wheel.parent.name == "release":
                assert tag.platform.startswith("manylinux")
        assert archive.read(f"{dist_info}/METADATA") == info
        assert archive.read(f"{dist_info}/licenses/LICENSE") == files["LICENSE"]
        assert archive.read("ruxcel/__init__.pyi") == files["ruxcel.pyi"]
        assert archive.read("ruxcel/py.typed") == files["py.typed"]
        assert {row[0] for row in rows} == {p for p in archive.namelist() if not p.endswith("/")}
        for path, digest, size in rows:
            if path == record:
                assert digest == size == ""
                continue
            data = archive.read(path)
            checksum = urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
            assert digest == f"sha256={checksum}" and int(size) == len(data)
PY

check_package() {
  local venv="$d/$2"
  uv venv --offline --python "$1" "$venv"
  uv pip install --offline --python "$venv/bin/python" "$3"
  uv pip check --offline --python "$venv/bin/python"
  (cd "$venv" && bin/python -I - <<'PY'
from importlib.metadata import distributions
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import ruxcel

# Arrange
book = ruxcel.Workbook.new()
book.add_worksheet("Report").write("A1", text="Hello, Ruxcel!")

# Act
book.save("report.xlsx")
original = Path("report.xlsx").read_bytes()
edited = ruxcel.Workbook.open_edit_bytes(original)
edited.worksheet("Report").write("B1", number=42)
result = edited.to_bytes()
sheet = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

# Assert
assert [(p.name, p.version) for p in distributions()] == [("ruxcel", "0.1.0")]
assert ruxcel.__version__ == "0.1.0"
assert (sheet.cell("A1").value, sheet.cell("B1").number) == ("Hello, Ruxcel!", 42)
for data, expected_b1 in ((original, None), (result, "42")):
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.find(".//{*}c[@r='A1']") is not None
        assert xml.findtext(".//{*}c[@r='B1']/{*}v") == expected_b1

# Arrange
adapters = (("builtins", "arrow"), ("pandas.core.frame", "pandas"), ("polars.dataframe.frame", "polars"))
for module, extra in adapters:
    frame = type("DataFrame", (), {"__module__": module})()

    # Act / Assert
    try:
        edited.worksheet("Report").write_dataframe("A2", frame)
    except ImportError as error:
        assert f"write_dataframe: install ruxcel[{extra}]" in str(error)
    else:
        raise AssertionError(f"Missing ImportError for {extra}")
PY
  )
}
check_package 3.12 cp312-wheel "$d/release/"*-cp312-*.whl
check_package 3.12 cp312-sdist "$d/dist/"*.tar.gz
check_package 3.14 cp314-wheel "$d/release/"*-cp314-*.whl
check_package 3.14 cp314-sdist "$d/dist/"*.tar.gz
check_package 3.14 cp314-uv "$d/dist/"*-cp314-*.whl
```

### Повторная проверка после исправлений

Исходники и метаданные взяты из `git archive cfb7bf1`. Проверены
оба release wheel, sdist и wheel от uv в `target/e41-cfb7bf1/`.
Повторены пять установок без extras и проверки API из раздела выше.
На каждой установке дополнительно проверены гиперссылки, `memoryview`,
`Mapping` и типы кеша `Formula` из B100–B104. Для [B105](../../bug-fixes/issues/105-table-source-xml-values.md)
проверены исходная дата при изменении Table, переименование таблицы и заголовка,
обе строки маркеров Template с датой и после её очистки. Все проверки прошли.
Охвачены две из девяти комбинаций, Linux x86_64 на CPython
3.12.3 и 3.14.0. Проверка других платформ и выпуск остаются открытыми.

В тестовый sdist, собранный из рабочего дерева командой `make test`,
также попали неотслеживаемые файлы дизайна. В sdist из чистого Git-снимка
таких файлов нет. Для выпуска использовать чистый снимок и повторить
проверку списка файлов перед публикацией.

### Предварительная проверка P5.1 после E40

19 декабря 2026 · [check_release.py](../../../../scripts/check_release.py)
сравнивает все пути и содержимое sdist с исходниками, проверяет имена
и теги wheel, RECORD, лицензию, описание README, зависимости и typing.
На пробном снимке рабочего дерева с исключениями для внутренних каталогов
и локальных файлов в sdist оказалось ровно 52 ожидаемых файла. Проверены
исходники и тесты с незакоммиченными изменениями. Команды для пробы
(каталоги под target локальные):

```bash
CARGO_NET_OFFLINE=true target/ruxcel-check/bin/maturin sdist --manifest-path target/e41-current/source/Cargo.toml --out target/e41-current/dist
target/ruxcel-check/bin/python -I scripts/check_release.py --source target/e41-current/source target/e41-current/dist/*.tar.gz target/e50/distributions/*.whl
```

Вторая команда проверяет также wheel E50 CPython 3.14. До снятия исходных
замеров настройки упаковки применены только в пробном снимке, поскольку
pyproject.toml входит в хеш измеряемой сборки. После переноса настроек и
оптимизаций повторить проверку и чистые установки на итоговых артефактах.
Финальный чистый снимок станет доступен после коммита владельца.

19 декабря · Дополнительно проверена матрица имён файлов релиза.
`_check_targets` первоначально отвергал два совместимых тега
manylinux_2_17_x86_64 и manylinux2014_x86_64 в одном wheel. Исправлен учёт
семейства тегов. [Проверка](../../../../scripts/test_check_release.py)
подтверждает отказ при подмене платформы, смешении платформ и дублировании
таргета. Синтетические имена не засчитываются как проверки артефактов.

### Кандидат 73d0f95c9654 от 19 декабря 2026 года

**Пройдены 3 из 9 сочетаний.** Предварительная приёмка выполнена
из изменённого рабочего дерева поверх `e92abdc`. Сборка включает Z1.
SHA-256 перечня хешей исходников Rust, Cargo, pyproject и типизации
`73d0f95c9654b95e958805667b91e79bf017986b0748a409ccab88d466064a3b`. Публикаций не было.

Проверено на Linux x86_64 с CPython 3.12.3, 3.13.7 и 3.14.0.
Инструменты rustc и cargo 1.88.0, uv 0.8.14, maturin 1.16.0,
Twine 7.0.0. Sdist собран из отдельной копии файлов рабочего дерева
в `target/e41-current/source`, wheel из корня проекта.
[Проверка состава](../../../../scripts/check_release.py) сверила все
52 файла sdist и содержимое wheel с исходниками. Есть тесты, README,
MIT, py.typed и stubs. Внутренние документы и benchmarks исключены
через настройки [maturin](../../../../pyproject.toml). Строгая проверка
описания Twine прошла для всех четырёх архивов.

| Локальный файл в `target/opt/final` | SHA-256 |
|---|---|
| `ruxcel-0.1.0-cp312-cp312-manylinux_2_34_x86_64.whl` | `4d505c255304d02aaaf480633dbe93be9c424121fd6bb034f8c631ea264f6e1c` |
| `ruxcel-0.1.0-cp313-cp313-manylinux_2_34_x86_64.whl` | `914aa7b02da1f9944097549bbc83bb4b35d290084cca0c35c686c2dd6391b302` |
| `ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl` | `ad56fe13b018cc2544496fb9cfd8141705f5933acf84161ea0930de77c499840` |
| `ruxcel-0.1.0.tar.gz` | `87aa0ef65f72484bc5fbc326cf63287b7c8609b027c8c754c898f9007d9c3d8c` |

В шести пустых venv проверены установка без extras, `uv pip check`,
версия, место импорта, отсутствие сторонних пакетов, соответствие
типизации исходникам и пример README. Smoke включает сохранение в файл,
редактирование bytes, повторное открытие, XML и CRC, диагностику
отсутствующих extras. На CPython 3.14 дополнительно пройдены
2 913 E2E на каждой из двух установок через тестовую среду с extras
без пропусков. Mypy и Pyright подтвердили допустимые и недопустимые
вызовы. Список из трёх wheel и sdist ожидаемо отклонён с `--release`.
Отсутствуют все три версии Python для macOS arm64 и Windows x86_64.

Команды предварительной сборки и проверки из корня проекта в локальной
среде с maturin, packaging и Twine. Переменные CP312, CP313 и CP314
содержат пути к трём интерпретаторам.

```bash
d=target/opt/final
maturin sdist --manifest-path target/e41-current/source/Cargo.toml --out "$d"
maturin build --locked --offline --release --compatibility pypi --auditwheel check --interpreter "$CP312" "$CP313" "$CP314" --out "$d"
python -I scripts/check_release.py --source . "$d"/*.tar.gz "$d"/*.whl
twine check --strict "$d"/*.tar.gz "$d"/*.whl
```

#### Действия владельца до публикации

1. После коммита выбрать одну чистую ревизию. Из неё собрать общий
   sdist по P5.1 и заново все девять нативных wheel по
   [E45](45-release-support-matrix.md#comments). На Windows и macOS
   опустить параметры Linux `--compatibility pypi --auditwheel check`.
   Сохранять вместе ревизию, журналы и SHA-256 итоговых файлов.
2. Установить подходящий wheel и отдельно sdist в чистые окружения
   каждой платформы и версии Python. Пройти smoke из этой задачи,
   проверить типизацию и импорт вне исходного каталога. Собрать весь
   комплект в отдельный каталог. Пример для локальной сверки комплекта
   из чистого корня проекта перед передачей владельцу.

```bash
python -I scripts/check_release.py --source . --release dist/release/*.tar.gz dist/release/*.whl
twine check --strict dist/release/*.tar.gz dist/release/*.whl
```

3. Владелец загружает проверенный комплект в TestPyPI. Сверить описание
   и файлы, в новой среде установить `ruxcel==0.1.0` именно из TestPyPI
   и повторить smoke. Закрыть E41 при наличии подтверждений по всей
   матрице и TestPyPI. При известных нарушениях контракта действует
   [E44](44-production-release-gate.md#comments).
4. [E42](42-publish-first-release-to-pypi.md) выполняет владелец.
   Для production использовать те же проверенные артефакты. Подтвердить
   установку из основного индекса в чистой среде и проверить версию,
   импорт и простой цикл записи и чтения.

### Проверка перед 0.0.1

Из git archive 1adccb854ad0b1d6b946b8865b9d318003d241a1 получены
три Linux wheel и sdist версии 0.1.0. Состав архивов проверен по спискам
и содержимому. Ни один внутренний отчёт, пример XLSX, сайт или окружение
не попали в архивы. Пройдены все шесть установок и локальный рендеринг
README. [Матрица, команды и SHA-256](../linux-artifacts.md). Для релиза
0.0.1 нужно синхронизировать версию, пересобрать, проверить шесть остальных
сочетаний платформ и Python, утвердить комплект и выполнить TestPyPI.
Старые сведения о номере первого выпуска остаются историческими.
