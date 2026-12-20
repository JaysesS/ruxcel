from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
book.save("bugs.xlsx")
