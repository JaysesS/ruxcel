import numpy as np

from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
values = np.array([[24, 48], [18, 36], [32, 96]], dtype=np.int32)
sheet.write_matrix("B2", values)
book.save("bugs.xlsx")
