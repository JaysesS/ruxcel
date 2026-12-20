from array import array

from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
flat = array("i", [24, 48, 18, 36, 32, 96])
raw = memoryview(flat).cast("B")
values = raw.cast("i", shape=[3, 2])
sheet.write_matrix("B2", values)
book.save("bugs.xlsx")
