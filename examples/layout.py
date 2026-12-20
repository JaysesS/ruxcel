from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
rows: list[list[str | int]] = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
sheet.merge("A1:C1")
sheet.write("A1", text="Bugs and coffee")
sheet.write_matrix("A2", rows)
sheet.set_column_width("A", 18)
sheet.freeze_panes(2, 0)
book.save("bugs.xlsx")
