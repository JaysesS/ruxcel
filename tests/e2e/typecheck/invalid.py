import ruxcel

worksheet = ruxcel.Workbook.new().add_worksheet("Report")
worksheet.write("A1")
worksheet.write("A1", text="text", number=1)
worksheet.write("A1", unknown="value")
worksheet.write_dataframe("A1", ["not a dataframe"])
