"""Reading official files: CSV (plain, or gzip-compressed whatever the file name says)
and Excel.

Dubai Data serves its registers as gzip-compressed CSV, and a browser may save one as
".csv" without decompressing it, so compression is detected from the file's first
bytes, not from its name. The text encoding is detected once from the start of the
file and used for the whole file; if a later part of the file is not readable in it,
the run fails and says so rather than guessing.

Every column is read as text: types are decided by each pipeline, not inferred here.
"""

from __future__ import annotations

import gzip
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ENCODINGS = ("utf-8-sig", "cp1256")  # cp1256 decodes any byte, so nothing after it is ever reached
EXCEL_SUFFIXES = {".xlsx"}  # legacy .xls needs an engine that is not installed
TABLE_SUFFIXES = {".csv", ".gz", ".txt", *EXCEL_SUFFIXES}
SNIFF_BYTES = 1 << 20
DEFAULT_CHUNK_ROWS = 100_000


def is_gzip(path: Path) -> bool:
    with Path(path).open("rb") as fh:
        return fh.read(2) == b"\x1f\x8b"


def _head(path: Path, size: int = SNIFF_BYTES) -> bytes:
    if is_gzip(path):
        with gzip.open(path, "rb") as fh:
            return fh.read(size)
    with Path(path).open("rb") as fh:
        return fh.read(size)


def sniff_encoding(path: Path) -> str:
    """The first encoding in ENCODINGS that decodes the start of the file."""
    head = _head(path)
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\x00" in head:
        raise ValueError("The file contains NUL bytes: it is not a text CSV (UTF-16 without a byte-order mark?).")
    if len(head) == SNIFF_BYTES:  # do not cut a multi-byte character in half at the sample's end
        cut = head.rfind(b"\n")
        head = head[: cut + 1] if cut > 0 else head
    for encoding in ENCODINGS:
        try:
            head.decode(encoding)
        except UnicodeDecodeError:
            continue
        return encoding
    raise ValueError("The file is not readable as UTF-8 or Windows-1256 text.")


@dataclass(frozen=True)
class TableFile:
    path: Path
    kind: str  # csv | excel
    compression: str | None  # "gzip" or None
    encoding: str | None

    @property
    def description(self) -> str:
        if self.kind == "excel":
            return "Excel workbook"
        return f"CSV, {self.encoding}" + (", gzip-compressed" if self.compression else "")


def open_table(path: Path) -> TableFile:
    path = Path(path)
    if path.suffix.lower() in EXCEL_SUFFIXES:
        return TableFile(path, "excel", None, None)
    return TableFile(path, "csv", "gzip" if is_gzip(path) else None, sniff_encoding(path))


def read_header(table: TableFile) -> list[str]:
    if table.kind == "excel":
        return [str(c) for c in pd.read_excel(table.path, nrows=0).columns]
    frame = pd.read_csv(table.path, nrows=0, encoding=table.encoding, compression=table.compression)
    return [str(c) for c in frame.columns]


def iter_chunks(table: TableFile, chunk_rows: int = DEFAULT_CHUNK_ROWS) -> Iterator[pd.DataFrame]:
    """Yield the file in chunks of text columns. Row labels count rows from 0 across the
    whole file, so a row's number in a validation report is its line in the file minus 2."""
    if table.kind == "excel":
        frame = pd.read_excel(table.path, dtype=str)
        frame.columns = [str(c) for c in frame.columns]
        yield frame
        return
    reader = pd.read_csv(
        table.path, dtype=str, encoding=table.encoding, compression=table.compression, chunksize=chunk_rows
    )
    try:
        yield from reader
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"Part of the file is not valid {table.encoding} text, although its start is ({exc.reason})."
        ) from exc
    finally:
        reader.close()


def read_all(table: TableFile) -> pd.DataFrame:
    """The whole file as one frame (for datasets small enough to clean in memory)."""
    chunks = list(iter_chunks(table))
    if not chunks:  # a header without rows
        return pd.DataFrame(columns=read_header(table), dtype="string")
    return chunks[0] if len(chunks) == 1 else pd.concat(chunks)
