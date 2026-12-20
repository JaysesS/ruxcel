from ruxcel import TableSpec, Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
rows: list[list[str | int]] = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
spec = TableSpec(name="BugStats", header_first_row=True)
sheet.write_matrix("A1", rows, table=spec)
book.save("bugs.xlsx")
