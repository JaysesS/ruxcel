from ruxcel import Template, Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
sheet.write("A1", text="Bug")
sheet.write("B1", text="Reports")
sheet.write("A2", text="{{ root.bug }}")
sheet.write("B2", text="{{ root.reports }}")

template = Template.compile(book)
report = template.render({"bug": "Off by one", "reports": 24})
report.save("report.xlsx")
