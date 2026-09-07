# Правила зависимостей Pivot table

Ruxcel следует наблюдаемому поведению Excel: переименование Excel Table,
служащей источником Pivot, обновляет source в зависимых Pivot caches, а её
удаление запрещено. `Worksheet.clear()` удаляет Pivot tables на очищаемом листе
и неиспользуемые caches, но отказывает, если удаляемая Table остаётся источником
Pivot на другом листе. `Worksheet.insert_rows()` отказывает при пересечении
Excel Table или области вывода Pivot; отдельного API вставки строк Excel Table
нет.
