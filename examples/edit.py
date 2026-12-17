from ruxcel import Workbook

sample = Workbook.new()
sample.add_worksheet("Stock").write_row("A1", ["Pencils", 12])
sample.save("sample.xlsx")

workbook = Workbook.open_edit("sample.xlsx")
stock = workbook.worksheet("Stock")
stock.write("B1", number=15)
workbook.save("revised.xlsx")

original = Workbook.open_read("sample.xlsx").worksheet("Stock")
revised = Workbook.open_read("revised.xlsx").worksheet("Stock")
assert original.cell("B1").number == 12
assert revised.cell("B1").number == 15
assert revised.cell("A1").value == "Pencils"
