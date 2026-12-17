from ruxcel import Font, Style, Workbook

workbook = Workbook.new()
stock = workbook.add_worksheet("Stock")

stock.write_row("A1", ["Product", "Quantity", "Unit price"])
stock.write_matrix("A2", [("Pencils", 12, 0.5), ("Notebooks", 4, 2.75)])
stock.range("A1:C1").patch_style(Style(font=Font(bold=True)))
stock.range("C2:C3").patch_style(Style(number_format="0.00"))
workbook.save("inventory.xlsx")

saved = Workbook.open_read("inventory.xlsx").worksheet("Stock")
assert saved.cell("B3").number == 4
assert saved.cell("C2").number == 0.5
assert saved.cell("C2").style.number_format == "0.00"
