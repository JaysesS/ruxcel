from ruxcel import Workbook

workbook = Workbook.new()
stock = workbook.add_worksheet("Stock")

stock.write("A1", text="Pencils")
stock.write("B1", number=12)
workbook.save("stock.xlsx")

saved = Workbook.open_read("stock.xlsx").worksheet("Stock")
assert saved.cell("A1").value == "Pencils"
assert saved.cell("B1").number == 12
