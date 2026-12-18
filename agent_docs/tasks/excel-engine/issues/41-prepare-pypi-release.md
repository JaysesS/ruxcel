# 41: Подготовка PyPI-релиза

Type: task
Status: ready-for-agent
Blocked by: 02, 40, 45

## What to build

Пользователь получает проверенный релизный wheel/sdist с финальными package metadata и README, готовый к публикации в PyPI.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно Implementation Requirements, и [глоссарий Ruxcel](../../../CONTEXT.md). Сохранять установку через `uv`/`maturin`; проверить именно собранные артефакты в чистом окружении и TestPyPI до production release.

## Acceptance criteria

- [x] Wheel и sdist проходят проверку metadata и устанавливаются в чистое окружение.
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
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import markdown
from packaging.metadata import Metadata

# Arrange
d = Path(sys.argv[1])
source = d / "source"
with tarfile.open(d / "dist/ruxcel-0.1.0.tar.gz") as archive:
    info = archive.extractfile("ruxcel-0.1.0/PKG-INFO").read()
    for path in ("LICENSE", "README.md", "ruxcel.pyi", "py.typed"):
        assert archive.extractfile(f"ruxcel-0.1.0/{path}").read() == (source / path).read_bytes()

# Act
metadata = Metadata.from_email(info, validate=True)
html = markdown.markdown(metadata.description, extensions=["fenced_code", "tables"])

# Assert
assert (metadata.name, str(metadata.version), str(metadata.requires_python)) == ("ruxcel", "0.1.0", ">=3.12")
assert metadata.license_expression == "MIT" and metadata.license_files == ["LICENSE"]
assert metadata.description.rstrip("\n") == (source / "README.md").read_text().rstrip("\n")
assert "<h1>Ruxcel</h1>" in html and "<table>" in html and 'class="language-python"' in html
for wheel in [*d.glob("dist/*.whl"), *d.glob("release/*.whl")]:
    with ZipFile(wheel) as archive:
        assert archive.read("ruxcel-0.1.0.dist-info/METADATA") == info
        assert archive.read("ruxcel-0.1.0.dist-info/licenses/LICENSE") == (source / "LICENSE").read_bytes()
        assert archive.read("ruxcel/__init__.pyi") == (source / "ruxcel.pyi").read_bytes()
        assert archive.read("ruxcel/py.typed") == (source / "py.typed").read_bytes()
PY

check_package() {
  local venv="$d/$2"
  uv venv --offline --python "$1" "$venv"
  uv pip install --offline --python "$venv/bin/python" "$3"
  uv pip check --offline --python "$venv/bin/python"
  (cd "$venv" && bin/python -I - <<'PY'
from importlib.metadata import distributions
from pathlib import Path

import ruxcel

# Arrange
book = ruxcel.Workbook.new()
book.add_worksheet("Report").write("A1", text="Hello, Ruxcel!")
book.save("report.xlsx")

# Act
edited = ruxcel.Workbook.open_edit_bytes(Path("report.xlsx").read_bytes())
edited.worksheet("Report").write("B1", number=42)
sheet = ruxcel.Workbook.open_read_bytes(edited.to_bytes()).worksheet("Report")

# Assert
assert [(p.name, p.version) for p in distributions()] == [("ruxcel", "0.1.0")]
assert ruxcel.__version__ == "0.1.0"
assert (sheet.cell("A1").value, sheet.cell("B1").number) == ("Hello, Ruxcel!", 42)
PY
  )
}
check_package 3.12 cp312-wheel "$d/release/"*-cp312-*.whl
check_package 3.12 cp312-sdist "$d/dist/"*.tar.gz
check_package 3.14 cp314-wheel "$d/release/"*-cp314-*.whl
check_package 3.14 cp314-sdist "$d/dist/"*.tar.gz
check_package 3.14 cp314-uv "$d/dist/"*-cp314-*.whl
```
