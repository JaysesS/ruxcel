# Pivot table dependencies

Ruxcel follows observed Excel behavior. Renaming an Excel Table used as a Pivot
source updates the source in dependent Pivot caches. Deleting that Table is
prohibited. `Worksheet.clear()` removes Pivot tables on the cleared sheet and
unused caches. It fails if a Table it would remove still supplies a Pivot table
on another sheet. `Worksheet.insert_rows()` rejects insertions that intersect
an Excel Table or Pivot output range. There is no separate API for inserting
rows into an Excel Table.
