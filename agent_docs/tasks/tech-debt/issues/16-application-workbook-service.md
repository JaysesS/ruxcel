# 16: Ввести application-сценарии Workbook и порты

Type: task
Status: ready-for-agent
Blocked by: 15

## Context

Python API не должен оркестрировать чтение, запись и filesystem напрямую.
Нужна одна application-точка для create/open/edit/save, зависящая от domain и
явных портов чтения/записи и хранения.

## Scope

Создать `application::workbook_service` и минимальные порты, действительно
нужные текущим XLSX- и filesystem-сценариям. Определить команды и результаты,
включая внешние ошибки до преобразования в Python.

## Acceptance criteria

- [ ] Application зависит только от domain и собственных портов.
- [ ] Создание, открытие, редактирование и сохранение проходят через service.
- [ ] Порты выражают существующие различия reader/writer/storage и не вводят
  спекулятивных реализаций или конфигурации.
- [ ] Сценарии application тестируются fake-адаптерами без PyO3 и OOXML.

## Notes

Конкретные OOXML и filesystem реализации появятся в следующей задаче.
