from ruxcel import Workbook

book = Workbook.open_read("bugs.xlsx")
sheet = book.worksheet("Bugs")
print(sheet.cell("B2").number)
print(sheet.cell("A3").value)
