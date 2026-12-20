# Что остаётся владельцу для Ruxcel 0.0.1

Состояние на 20 декабря 2026 года. [Отчёт](preflight-0.0.1.md) ·
[состояние выпуска](release-readiness.md) · [релизные проверки](../../.github/CONTRIBUTING.md).
Команды публикации ниже приведены для владельца. Они не запускались.
Текущая проверенная локальная версия 0.1.0. Загружать эти файлы как 0.0.1 нельзя.

## 1. Завершить проверку Excel

- [ ] Взять локальный архив `target/pre001/final/desktop-excel.zip` из раздела E46 отчёта. Распаковать в новый
  каталог на Windows 11 с актуальным desktop Excel. Сравнить хеш архива
  через `Get-FileHash .\desktop-excel.zip -Algorithm SHA256` и хеши книг
  через `Get-FileHash *.xlsx -Algorithm SHA256` с SHA256SUMS. Сохранить
  BUILD.txt. При расхождении получить исходный комплект заново.
- [ ] Сделать копии, заполнить results.txt и [протокол](excel-engine/desktop-excel-checklist.md).
  Записать сборки Windows, Excel, дату и исполнителя. Проверить открытие
  без repair, Ctrl+Alt+F9, обновление Pivot, формулы, таблицы и sortState,
  ссылки, закрепление, вставки до, внутри и после диапазонов, объединения,
  стили, сохранение под новым именем и повторное открытие. Сохранить
  журналы восстановления и выходные книги. Проверить обе ветви малых
  ZIP64 по отдельности. Шесть образцов подготовлены специально для проверки.
- [ ] Для нативного Pivot передать excel-source.xlsx по [инструкции](excel-engine/desktop-excel-checklist.md#контроль-с-исходной-сводной-таблицей-excel).
  Получить три native-*.xlsx для второй части проверки. При потере данных,
  восстановлении или отказе оставить случай открытым, завести ошибку и
  повторить проверку после исправления. Закрыть [E46](excel-engine/issues/46-desktop-excel-acceptance.md)
  только после заполнения всех результатов. После E46 отдельно применить
  условия [E53](excel-engine/issues/53-conditional-zip64-output.md). Пока хотя бы
  одна ветвь не подтверждена, сохранить [атомарный отказ](excel-engine/spec.md#большие-части-xlsx-и-zip64). I8 в эту приёмку не входит.

## 2. Зафиксировать версию кандидата

- [ ] До упаковки проверить GitHub в обеих темах и доступность обложки,
  статусов и ссылок через публичные HTTPS без авторизации. Заменить
  относительные URL в описании пакета на проверенные абсолютные адреса.
  При 404 выбрать доступное размещение до выпуска. Пройти проверки
  [README 07](readme/issues/07-portable-readme.md), затем закрыть 07 и 01.
- [ ] После приёмки кода подготовить совпадающие версии в четырёх Cargo.toml
  (корень, src/adapters, src/application, src/domain). Поменять только
  package.version на 0.0.1. В одноимённых каталогах синхронизировать
  Cargo.lock только у локальных пакетов. Точный состав указан ниже.

| Файл | Имена записей с новой версией |
|---|---|
| Cargo.lock | ruxcel, ruxcel-adapters, ruxcel-application, ruxcel-domain |
| src/adapters/Cargo.lock | ruxcel-adapters, ruxcel-application, ruxcel-domain |
| src/application/Cargo.lock | ruxcel-application, ruxcel-domain |
| src/domain/Cargo.lock | ruxcel-domain |

- [ ] Проверить изменения. pyproject.toml получает версию динамически,
  src/lib.rs экспортирует CARGO_PKG_VERSION. В uv.lock у editable ruxcel
  отсутствует отдельная версия. Не менять версии сторонних зависимостей,
  тестовые имена в scripts/test_check_release.py, прошлые отчёты и исходные
  измерения. В новых формах Excel брать номер из BUILD.txt. Для документации
  выпуска установить RUXCEL_DOCS_RELEASE=0.0.1 на этапе подготовки сайта.

```bash
for manifest in Cargo.toml src/{domain,application,adapters}/Cargo.toml; do
  cargo metadata --format-version 1 --locked --manifest-path "$manifest" > /dev/null || exit 1
done
uv lock --check
git diff --stat
uv sync --locked --group docs
make lint && make test-infra && make test && make docs && make docs-browser
```

- [ ] Сверить Python __version__, metadata и названия архивов. При
  расхождении остановиться. Сохранить точный Git SHA проверенного снимка.
  До выпуска проверить достигнутые результаты Actions в интерфейсе GitHub.
  Решение об интеграции в main и сама интеграция остаются у владельца.
  Если итоговый коммит отличается от проверенного, собрать и проверить
  артефакты уже для итогового SHA. Повторить затронутые сценарии Excel.

## 3. Собрать релизную матрицу и проверить состав

[Release](../../.github/workflows/release.yml) запускается вручную для выбранной
ревизии. После прохождения матрицы в артефакте `ruxcel-<SHA>` будут `dist/`,
`revision.txt` и `release.sha256`. Сверить SHA и выполнить `sha256sum -c release.sha256`
из корня распакованного артефакта. Публикация выполняется отдельно.
Ниже приведены команды для воспроизведения сборки вручную.

- [ ] На чистом снимке одного SHA использовать Rust 1.88.0 и uv 0.8.14.
  Подготовить один sdist. Выпускать девять wheels для CPython 3.12, 3.13,
  3.14 на Linux x86_64, Windows x86_64, macOS arm64. Избегать подмены
  архитектуры при запуске Python. Проверить `python -c "import platform,sys; print(platform.machine(),sys.version)"`.
  Нужны компилятор и системные средства сборки соответствующего хоста.

```bash
git archive --format=tar --output=source.tar HEAD
mkdir source
tar -xf source.tar -C source
cd source
uv build --sdist --out-dir dist
uv tool run --from maturin==1.16.0 maturin build --locked --release --compatibility pypi --auditwheel check --out dist --interpreter python3.12 python3.13 python3.14
```

На Windows и macOS передать вместо python3.X пути к нативным Python.
Для них опустить Linux-флаги `--compatibility pypi --auditwheel check`.
Проверить минимальную glibc у Linux wheel. Тег linux_x86_64 без manylinux
для выпуска не подходит. Передать неизменный sdist на каждый хост.

- [ ] Для каждой комбинации выполнить [проверку установки](../../.github/CONTRIBUTING.md#test-a-native-distribution)
  подходящего wheel и общего sdist. Ожидаются ноль ошибок и пропусков,
  совпадение версий, хешей, пути импорта и всех результатов примеров.
  На целевой сборке повторить тесты типов и сценарий Excel при изменении
  кода. Записать версии хоста и проверки. Локальный Linux не покрывает
  бинарную совместимость Windows или macOS.
- [ ] Сложить строго десять согласованных файлов в пустой dist. В корне
  снимка проверить архивы по списку и утвердить README, MIT, metadata,
  stubs, py.typed и публичное описание. Не использовать архивы с локальными
  файлами, лишними таргетами, изменившимся RECORD или ошибками Markdown.

```bash
uv sync --locked --group docs
uv run --no-sync python scripts/check_release.py --source . --release dist/*.whl dist/*.tar.gz
uv tool run --from twine twine check --strict dist/*
sha256sum dist/* > release.sha256
```

## 4. Проверить TestPyPI

- [ ] После утверждения хешей проверить доступ владельца к проекту ruxcel
  и доступность номера 0.0.1. Через настроенную аутентификацию для
  TestPyPI загрузить утверждённые файлы. Ниже команды для Bash на Linux.
  Создавать чистые окружения вне checkout, при повторе использовать новые пути.

```bash
sha256sum -c release.sha256
uv tool run --from twine twine upload --repository testpypi dist/*
python3.14 -m venv ../test-index
../test-index/bin/python -m pip install --no-cache-dir --only-binary=:all: --no-deps --index-url https://test.pypi.org/simple/ ruxcel==0.0.1
../test-index/bin/python -I -c 'import ruxcel; assert ruxcel.__version__ == "0.0.1"; print(ruxcel.__file__)'
```

- [ ] Сверить десять файлов и SHA-256 в TestPyPI с release.sha256, посмотреть
  README на карточке, выполнить Quickstart из пустой папки. При проблемах
  с тегами, отображением SVG, именем или доступом не переходить к production.
  Устранить расхождение, заново утвердить файлы и версию. Закрыть E41
  после подтверждения всех платформ и тестового индекса.

## 5. Выпустить пакет и зафиксировать исходники

- [ ] Владелец подтверждает отсутствие известного нарушения контракта по [условиям выпуска](release-readiness.md),
  проверяет E41, SHA на main, доступ к проекту, версию и полный список
  файлов. Использовать утверждённые артефакты без пересборки. При неполной
  загрузке сначала сверить опубликованные хеши. Не перезаписывать
  существующий выпуск и не передвигать теги.

```bash
sha256sum -c release.sha256
uv tool run --from twine twine upload --repository pypi dist/*
python3.14 -m venv ../production-index
../production-index/bin/python -m pip install --no-cache-dir --index-url https://pypi.org/simple/ ruxcel==0.0.1
../production-index/bin/python -I -c 'import ruxcel; assert ruxcel.__version__ == "0.0.1"; print(ruxcel.__file__)'
```

- [ ] Сверить файл из PyPI с release.sha256, запустить пример в новой папке,
  проверить метаданные, README, extras и наличие всех платформ. Закрыть E42.
  Зафиксировать тег на точном одобренном коммите. Сохранить его полный SHA в RELEASE_SHA. Сверить
  `git rev-parse 'v0.0.1^{}'` с полным SHA исходников. При наличии тега
  сначала проверить, что он верный. Создать GitHub Release из этого
  тега в интерфейсе GitHub либо через настроенный gh. Проверить версию,
  ссылки, ограничения и контрольные суммы в release-notes.md перед запуском.

```bash
git tag -a v0.0.1 "$RELEASE_SHA" -m 'Ruxcel 0.0.1'
git rev-parse 'v0.0.1^{}'
git push origin refs/tags/v0.0.1
gh release create v0.0.1 --verify-tag --title 'Ruxcel 0.0.1' --notes-file release-notes.md
```

## 6. Включить сайт и заменить ссылки

- [ ] После E42 и [приёмки сайта](tech-debt/docs-site/spec.md#testing-decisions) применить [инструкции D46](tech-debt/docs-site/publishing.md).
  Нужны защищённые ветки, разрешение на Pages, реестр ревизий и хешей
  production wheel. Проверить корень, latest/, 0.0.1/, dev/, поиск,
  версии, API, переходы Create и мобильный экран. Зафиксировать адрес
  и проверенный способ восстановления. При неподтверждённой сводке W1
  оставить методику. Локальные измерения 0.1.0 не являются данными 0.0.1.
- [ ] После подтверждения PyPI заменить в README pending и установку из
  исходников на опубликованный пакет и extras. Сверить Quickstart и все
  четыре табличных входа в чистых окружениях, закрыть README 08.
  После D46 заменить статусы сайта на проверенные URL latest и закрыть
  README 09. Повторить проверку SVG и ссылок в опубликованном описании.
  Описание загруженного дистрибутива соответствует его собственному README.
  Правка файла в Git не обновляет уже загруженный архив.

## Что можно перенести

T31, I8, изменение вывода ZIP64 по результатам E53 и повторные измерения
для публичных графиков идут отдельно от технического допуска пакета.
Проверка E46 остаётся обязательной частью текущей ручной приёмки.
