# Первый выпуск Ruxcel 0.1.0

**Владелец утвердил `0.1.0` для первого публичного релиза.** Пакет в PyPI —
`ruxcel==0.1.0`, тег Git — `v0.1.0`. Версия библиотеки уже совпадает с целевой.

**Выпуск пока заблокирован.** [Локальная проверка](preflight-0.1.0.md)
охватывает только Linux. Для выпуска нужен полный комплект из одного принятого коммита.
Порядок и команды приведены в [чек-листе владельца](owner-checklist.md).

1. Завершить [проверку в Excel](excel-engine/issues/46-desktop-excel-acceptance.md).
   [Проверка README](readme/issues/07-portable-readme.md#answer) пройдена. До подтверждения
   обеих ветвей записи при переполнении обычного ZIP сохраняется атомарный отказ.
2. Сверить версию 0.1.0 в Cargo.toml и Cargo.lock. Проверить CI на итоговой
   ревизии. Вручную запустить [Release](../../.github/workflows/release.yml).
   [Подготовка пакета](excel-engine/issues/41-prepare-pypi-release.md) включает
   девять wheel, один sdist и отдельную проверку в TestPyPI.
3. Подтвердить [выпуск в PyPI](excel-engine/issues/42-publish-first-release-to-pypi.md).
   Любое известное воспроизводимое нарушение публичного контракта блокирует
   публикацию. Владелец проверяет установку и создаёт тег и GitHub Release.
4. После проверки PyPI включить [Pages](tech-debt/docs-site/issues/46-enable-pages.md)
   и обновить [публичные ссылки](readme/map.md).

[Сравнения](../../benchmarks/results/pre001.md), необязательные оптимизации,
[рефакторинг](tech-debt/issues/31-architecture-refactoring.md) и
[разовая проверка больших книг](benchmarks/issues/11-large-xlsx-4gb.md)
не блокируют выпуск. Для публикации чисел на сайте нужен отдельный допуск W1
именно для публикуемого пакета.
