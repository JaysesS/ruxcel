# Первый выпуск Ruxcel 0.0.1

**Выпуск пока заблокирован.** [Проверенный снимок](preflight-0.0.1.md)
имеет версию 0.1.0. Для 0.0.1 нужен новый комплект из одного принятого коммита.
Порядок и команды приведены в [чек-листе владельца](owner-checklist.md).

1. Завершить [проверку в Excel](excel-engine/issues/46-desktop-excel-acceptance.md)
   и [проверку README](readme/issues/07-portable-readme.md). До подтверждения
   обеих ветвей записи при переполнении обычного ZIP сохраняется атомарный отказ.
2. Согласовать номер в четырёх Cargo.toml и Cargo.lock. Проверить CI на итоговой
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
