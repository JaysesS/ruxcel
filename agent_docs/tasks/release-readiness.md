# Первый выпуск Ruxcel 0.1.0

**Владелец утвердил `0.1.0` для первого публичного релиза.** Пакет в PyPI —
`ruxcel==0.1.0`, тег Git — `v0.1.0`. Версия библиотеки уже совпадает с целевой.

**Кандидат на выпуск** — `0798f2c3ded341d4613065142dd4f95499afae43`.
В [TestPyPI](https://test.pypi.org/project/ruxcel/0.1.0/) проверены все десять
файлов. Для основного PyPI использовать тот же комплект.
Порядок и команды приведены в [чек-листе владельца](owner-checklist.md).

1. Владелец [подтвердил проверку в Excel](excel-engine/issues/46-desktop-excel-acceptance.md#answer).
   [Проверка README](readme/issues/07-portable-readme.md#answer) пройдена. До подтверждения
   обеих ветвей записи при переполнении обычного ZIP сохраняется атомарный отказ.
2. При закрытии [E41](excel-engine/issues/41-prepare-pypi-release.md) сверить
   версию и ревизию с [результатом Release](https://github.com/JaysesS/ruxcel/actions/runs/50677036808).
   SHA-256 девяти wheel и sdist в TestPyPI совпали с `release.sha256`.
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
