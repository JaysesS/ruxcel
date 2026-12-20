# 36. Подготовить Ruxcel 0.1.1

Type: task
Status: resolved

## What to build

Подготовить патч с обновлённым описанием PyPI и ссылками на репозиторий
и сайт. Сверить версию Cargo, метаданные пакета и импорт из wheel.
Не менять записи опубликованного релиза 0.1.0.

## Answer

Версия 0.1.1 согласована в четырёх манифестах и lock-файлах Cargo.
Собраны sdist и wheel для CPython 3.14 на Linux x86_64.
Оба прошли `scripts/check_release.py` и `twine check --strict`.
Проверены README, Source и Documentation в METADATA и PKG-INFO,
чистая установка из wheel и Quickstart. Прошли 17 примеров,
2984 теста установленного пакета и 21 тест из scripts.

Комплект для публикации собирается вручную через [Release](../../../../.github/workflows/release.yml).
Регистрация 0.1.1 в Pages требует подтверждённого wheel с PyPI и SHA релиза.
