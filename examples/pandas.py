import pandas as pd

from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
data: dict[str, list[str | int | None]] = {
    "Bug": ["Off by one", "CSS gremlin", "Haunted CI"],
    "Reports": [24, 18, 32],
    "Coffees": [48, None, 96],
}
frame = pd.DataFrame(data)
frame["Coffees"] = frame["Coffees"].astype("Int64")
frame.index.name = "id"
sheet.write_dataframe("A1", frame)
book.save("bugs.xlsx")
