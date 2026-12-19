"""Re-check every unpacked XML byte against a fully validated W1 warmup."""

import hashlib
import zlib
from io import BytesIO
from xml.parsers.expat import ExpatError, ParserCreate
from zipfile import BadZipFile, ZipFile

from common.data import matrix_hash
from common.validate import validate_matrix, validate_sheet


def _xml_digest(data: bytes, input_hash: str) -> str:
    """Bind all part names and uncompressed XML to a single typed input.

    Parse XML and check CRC even for exact matches. Core document properties
    can change between runs, so check their XML independently on each pass.
    They never supply cell types, values, styles or relationship targets.
    """
    digest = hashlib.sha256(input_hash.encode("ascii"))
    with ZipFile(BytesIO(data)) as archive:
        for part in sorted(archive.infolist(), key=lambda i: i.filename):
            digest.update(part.filename.encode("utf-8") + b"\x00")
            parser = ParserCreate(namespace_separator="|")
            content = hashlib.sha256()
            with archive.open(part) as stream:
                while block := stream.read(1 << 18):
                    parser.Parse(block, False)
                    content.update(block)
                parser.Parse(b"", True)
            if part.filename != "docProps/core.xml":
                digest.update(content.digest())
    return digest.hexdigest()


def verify(
    data: bytes,
    rows: list[list[object]],
    expected_hash: str,
    warmup_digest: str | None,
    *,
    reopen: bool,
) -> tuple[str, str]:
    """A changed XML byte triggers a fresh semantic check, never automatic failure."""
    if matrix_hash(rows) != expected_hash:
        raise ValueError("The writer mutated the input")
    try:
        digest = _xml_digest(data, expected_hash)
    except (BadZipFile, ExpatError, OSError, RuntimeError, zlib.error) as error:
        raise ValueError(f"Invalid XLSX: {error}") from error
    if digest != warmup_digest:
        validate_matrix(data, rows, reopen=reopen)
        return digest, "semantic"
    if reopen:
        from ruxcel import Workbook

        try:
            validate_sheet(Workbook.open_read_bytes(data).worksheet("Data"), rows)
        except (OSError, TypeError, ValueError) as error:
            raise ValueError(f"Ruxcel round trip failed: {error}") from error
    return digest, "identical-xml"
