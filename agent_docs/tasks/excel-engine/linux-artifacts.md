# E41 · локальная проверка дистрибутивов

20 декабря 2026 года. **Собрано 0.1.0, цель выпуска 0.0.1**.
Проверено на Linux x86_64. Остальные платформы и TestPyPI открыты
в [E41](issues/41-prepare-pypi-release.md). [Приёмка E54](acceptance-matrix.md).

## Снимок и контрольные суммы

- git archive `1adccb854ad0b1d6b946b8865b9d318003d241a1` (tar), SHA-256
  `e998b2e3484a61d920917e353370295ad0105c89f1a7ff5c2bde28d3a82807c1`.
- 39 файлов по [алгоритму runner](../../../benchmarks/common/series.py).
  В расчёт входят Cargo.toml, Cargo.lock, pyproject.toml, py.typed, ruxcel.pyi
  и src. SHA-256 отсортированных по пути строк sha256sum
  `2000c63c993ceb32aafdd74bdec872bd0bcba9cbf1664d32f096df3f306bc9f9`.
- Имена в таблице относятся к локальному каталогу target/pre001/final/dist.
  Бинарные файлы в Git не включены. Воспроизводится процедура проверки.
  При пересборке архивов следует заново получить суммы, в том числе из-за
  времени упаковки и SBOM.

| Архив | SHA-256 |
|---|---|
| `.gitignore` | `684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1` |
| `ruxcel-0.1.0-cp312-cp312-manylinux_2_34_x86_64.whl` | `33ea505873fc19d9c7660a2111f98e407cb883b2205d706125a6241f30448a1c` |
| `ruxcel-0.1.0-cp313-cp313-manylinux_2_34_x86_64.whl` | `92018aa75d9dba88e92840eabefc41113569effa899992f69c6a6eceec075af2` |
| `ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl` | `9671862e57713b00ea620e996754ec47024380867487888f9ecae441bb6e06d8` |
| `ruxcel-0.1.0.tar.gz` | `9fed50babe2ea433c86b563384291d076cefd7c3c484dc20482ff1d594eeb61c` |

[Проверка содержимого](../../../scripts/check_release.py) прошла для всех четырёх
архивов. В каждом wheel девять файлов, включая нативный модуль, __init__.py
и stub, py.typed, MIT, METADATA с README, WHEEL, SBOM и RECORD. Сверены тег,
размеры и контрольные суммы RECORD. В sdist 57 файлов, включая Rust-код,
манифесты и lock-файлы, README, лицензию, типизацию, тесты и PKG-INFO.
Проверены точные списки, дубли, соответствие исходникам, metadata и extras.
Сайт и служебные папки, отчёты, окружения, посторонние сборки, кеши, XLSX
и локальные конфигурационные файлы в списках отсутствуют. При упаковке
Cargo сообщил об отсутствии необязательных полей documentation, homepage,
repository и description у внутренних crates. У основного есть description.

## Фактически загруженные модули

Пути от корня локального checkout. Вход gz означает установку из общего
sdist. В каждом окружении сначала запускались базовые примеры создания,
чтения, редактирования и Template. Затем добавлены arrow, pandas, polars,
NumPy и тестовые зависимости. В обоих случаях прошли uv pip check и
[проверка импорта](../../../scripts/verify_installation.py) в isolated mode.
Версия в дистрибутиве, модуле и Cargo совпала. Путь пакета и расширения
лежит внутри соответствующего окружения. Проверены байты расширения
в wheel и после установки. Для каждого Python хеши модулей из wheel и
после сборки из sdist совпали до и после добавления extras.

| CPython | Вход | Фактический путь | SHA-256 расширения | E2E | Примеры |
|---|---|---|---|---:|---:|
| 3.12.3 | whl | `target/pre001/final/312-whl/lib/python3.12/site-packages/ruxcel/ruxcel.cpython-312-x86_64-linux-gnu.so` | `18a523149d22258115f5b9b9e47f660b36e476af3596fb1f6e43159cab34b6cf` | 2984 | 17 |
| 3.12.3 | gz | `target/pre001/final/312-gz/lib/python3.12/site-packages/ruxcel/ruxcel.cpython-312-x86_64-linux-gnu.so` | `18a523149d22258115f5b9b9e47f660b36e476af3596fb1f6e43159cab34b6cf` | 2984 | 17 |
| 3.13.7 | whl | `target/pre001/final/313-whl/lib/python3.13/site-packages/ruxcel/ruxcel.cpython-313-x86_64-linux-gnu.so` | `b208d30cc51c83b17b66c64f315a7f993debf0813196542ef432a6197758d449` | 2984 | 17 |
| 3.13.7 | gz | `target/pre001/final/313-gz/lib/python3.13/site-packages/ruxcel/ruxcel.cpython-313-x86_64-linux-gnu.so` | `b208d30cc51c83b17b66c64f315a7f993debf0813196542ef432a6197758d449` | 2984 | 17 |
| 3.14.0 | whl | `target/pre001/final/314-whl/lib/python3.14/site-packages/ruxcel/ruxcel.cpython-314-x86_64-linux-gnu.so` | `f346c83b6ddb98fb031429be01c56c18104b67bbea82020816dc58ecc293db23` | 2984 | 17 |
| 3.14.0 | gz | `target/pre001/final/314-gz/lib/python3.14/site-packages/ruxcel/ruxcel.cpython-314-x86_64-linux-gnu.so` | `f346c83b6ddb98fb031429be01c56c18104b67bbea82020816dc58ecc293db23` | 2984 | 17 |

Всего 17 904 исполнения одного набора из 2 984 E2E и 102 исполнения
17 примеров. Ошибок и пропусков нет. Для внешних установок использованы
pytest 9.2.0, NumPy 2.5.5, pyarrow 26.0.1, pandas 3.1.2, polars 2.2.0,
tzdata 2026.6. Тесты запускались вне дерева исходников с python -I.

## Воспроизведение

Нужны Rust 1.88.0, uv 0.8.14 и три интерпретатора. Для чистого прогона
использовать новые каталоги и абсолютные пути к Python, если требуемый
python3.X недоступен в PATH.

```bash
set -eu
rev=1adccb854ad0b1d6b946b8865b9d318003d241a1
base=$(mktemp -d)
mkdir "$base/source"
git archive "$rev" | tar -xf - -C "$base/source"
cd "$base/source"
uv tool run --from maturin==1.16.0 maturin build --locked --release --compatibility pypi --auditwheel check --out "$base/dist" --interpreter python3.14 python3.12 python3.13
uv build --sdist --python 3.14 -o "$base/dist" .
uv sync --locked --group docs
uv run --no-sync python scripts/check_release.py --source . "$base"/dist/*
sha256sum "$base"/dist/*
for tag in 312 313 314; do
  for archive in "$base"/dist/*cp"$tag"*.whl "$base"/dist/*.tar.gz; do
    work="$base/$tag-${archive##*.}"
    uv venv --python "python3.${tag#3}" "$work"
    py="$work/bin/python"
    uv pip install --reinstall-package ruxcel --python "$py" "$archive"
    uv pip check --python "$py"
    "$py" -I scripts/verify_installation.py "$archive"
    mkdir "$work/out"
    (
      cd "$work/out"
      for name in create read edit templates; do
        "$py" -I "$base/source/examples/$name.py"
      done
    )
    uv pip install --python "$py" "ruxcel[arrow,pandas,polars] @ file://$archive" numpy pytest tzdata
    uv pip check --python "$py"
    "$py" -I scripts/verify_installation.py "$archive"
    (cd "$work/out" && "$py" -I -m pytest -q "$base"/source/tests/e2e/installed/*.py --junitxml="$work/results.xml")
    "$py" -I scripts/run_docs_examples.py
  done
done
```

[Нативная проверка Windows и macOS](../../../.github/CONTRIBUTING.md#test-a-native-distribution)
остаётся для всех трёх версий CPython. После смены версии нужны новый
снимок, девять wheels, один sdist и повторное утверждение полного набора
через check_release.py --release. Этот режим на трёх Linux wheels не применялся.
