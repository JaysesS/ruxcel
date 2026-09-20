# Materialize WriteBlock целиком при первом пересекающемся чтении

WriteBlock владеет snapshot batch-ввода до commit. При первом чтении
пересекающейся Cell, любой пересекающейся mutation, commit или сериализации
блок materialize целиком; это сохраняет немедленную наблюдаемость Workbook и
порядок Python-вызовов без отдельного overlay-слоя для ячеек.
