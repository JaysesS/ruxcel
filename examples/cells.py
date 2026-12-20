from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
sheet.write("B2", number=24)
sheet.write("A3", text="CSS gremlin")
book.save("bugs.xlsx")
