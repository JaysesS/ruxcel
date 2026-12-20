# 120. Исключить исследовательские материалы из sdist

Type: task
Status: resolved
Blocked by: none

В [T30](../../tech-debt/issues/30-strict-lint.md) при сверке состава пакета
команда `python scripts/check_release.py --source . dist/*.tar.gz` после `uv build --sdist`
возвращает unexpected (3). В sdist на a911802 попадают RUXCEL_MEMORY_HANDOFF.md,
RUXCEL_MEMORY_IMPLEMENTATION.txt и RUXCEL_PERFORMANCE_RESEARCH.txt.
Рабочие материалы не входят в контракт исходного дистрибутива, проверка выпуска падает.

Приёмка — повторить сборку и сверку существующим валидатором без изменения ожидаемых
файлов. Сохранить исходные материалы в репозитории и убедиться в наличии актуального stub.

## Answer

В tool.maturin.exclude явно перечислены три файла исследования.
Исходные материалы сохранены. Валидация списка и байтов файлов осталась
прежней. Команды `uv build --sdist` и `uv build --wheel` с общим
`--out-dir`, затем `python scripts/check_release.py --source . <sdist> <wheel>`
дали OK для обоих архивов CPython 3.14 Linux x86_64. Установленные stubs
побайтово совпадают с ruxcel.pyi. При одном запуске сверки ещё существовал
временный отрицательный Rust-пример, поэтому проверка заметила лишний
исходник в дереве. После его удаления те же архивы прошли проверку.
