import pyarrow as pa

from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
data: dict[str, list[str | int | None]] = {
    "Bug": ["Off by one", "CSS gremlin", "Haunted CI"],
    "Reports": [24, 18, 32],
    "Coffees": [48, None, 96],
}
frame = pa.record_batch(data)
sheet.write_dataframe("A1", frame)
book.save("bugs.xlsx")
