# Materialize the entire WriteBlock on the first overlapping read

A WriteBlock owns a snapshot of the batch input until commit. Materialize
the entire block on the first overlapping Cell read, any overlapping mutation,
commit or serialization. This keeps changes immediately visible in the Workbook
and preserves Python call order without a separate per-cell overlay.
