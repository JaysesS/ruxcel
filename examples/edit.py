from ruxcel import Workbook

book = Workbook.open_edit("bugs.xlsx")
sheet = book.worksheet("Bugs")
sheet.write("B2", number=25)
book.save("revised.xlsx")
