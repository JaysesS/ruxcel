from ruxcel import CellType, Workbook

sample = Workbook.new()
sample.add_worksheet("Stock").write_row("A1", ["Pencils", 12])
data = sample.to_bytes()

workbook = Workbook.open_read_bytes(data)
stock = workbook.worksheet("Stock")
product = stock.cell("A1").value
quantity = stock.cell("B1")
if quantity.type != CellType.NUMBER:
    raise ValueError("Expected a number in Stock!B1")

assert product == "Pencils"
assert quantity.number == 12
print(f"{product} in stock = {quantity.number:g}")
