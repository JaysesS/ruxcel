# Patching existing XLSX packages

Ruxcel writes new Workbooks with rust_xlsxwriter. For an existing XLSX file,
the OOXML Patcher changes only supported parts of the original package. This
preserves Pivot tables and sortState without requiring a full OOXML round trip.
Unsupported artifacts carry no compatibility guarantee.

The patcher keeps existing IDs and appends new package parts. A Template compiled
from an existing Workbook passes the original package information to every
independent render result so the patcher also handles those results.
