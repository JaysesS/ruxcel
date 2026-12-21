# Formula-aware row insertion

`Worksheet.insert_rows` updates only recognized A1 references and ranges,
including absolute and mixed references and quoted sheet names. It rejects
external workbook references, 3D references and other unrecognized formula
constructs before making changes. It never guesses how to rewrite them.
