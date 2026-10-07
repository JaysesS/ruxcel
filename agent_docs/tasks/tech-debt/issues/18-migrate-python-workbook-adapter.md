# 18: Переключить PyO3 API на application-сценарии

Type: task
Status: ready-for-agent
Blocked by: 16, 17

## Context

После готовности независимых слоёв `lib.rs` должен стать Python-адаптером:
преобразовывать Python values и ошибки, вызывать application service и
регистрировать PyO3-классы. Переход требуется делать по существующим
публичным сценариям без изменения контракта.

## Scope

Перевести `Workbook`, `Worksheet`, `Range`, `Cell`, Template и batch-facing
входы на application/domain; оставить в Python-слое только PyO3 conversions и
mapping ошибок. Старый путь временно сохраняется лишь там, где ещё нужен для
миграции, с точным списком оставшихся вызовов.

## Acceptance criteria

- [ ] Python boundary не содержит OOXML/ZIP/XML или файлового I/O.
- [ ] Все публичные open/new/edit/save/to_bytes сценарии используют service.
- [ ] Типы исключений и сообщения публичного API сохраняются.
- [ ] Существующие e2e tests проходят; для каждого временно сохранённого
  старого вызова указан следующий шаг удаления.

## Notes

Это миграционный инкремент, но не финальный cutover: удаление legacy-пути
принадлежит 19.
