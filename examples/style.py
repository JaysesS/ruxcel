from ruxcel import Font, Style, Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
rows: list[list[str | int]] = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
sheet.write_matrix("A1", rows)
header = Style(font=Font(bold=True))
amount = Style(number_format="0.00")
sheet.range("A1:C1").set_style(header)
sheet.range("C2:C4").set_style(amount)
book.save("bugs.xlsx")
