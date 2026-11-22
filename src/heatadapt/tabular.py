"""File-aware CSV inspection for reproducible tabular data intake."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CSVInspection:
    """Structural CSV inspection; does not establish semantic validity or source authority."""

    file_size_bytes: int
    sha256: str
    delimiter: str
    headers: tuple[str, ...]
    row_count: int
    blank_row_count: int
    malformed_row_count: int
    missing_cell_count: int
    extra_cell_count: int
    blank_cell_count: int
    missing_required_columns: tuple[str, ...]
    duplicate_key_count: int
    duplicate_headers: tuple[str, ...]
    empty_headers: tuple[int, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-compatible summary."""
        return asdict(self)


def inspect_csv(
    path: str | Path,
    *,
    required_columns: tuple[str, ...] = (),
    key_columns: tuple[str, ...] = (),
    delimiter: str | None = None,
) -> CSVInspection:
    """Inspect CSV bytes, headers, row shape, missingness and optional duplicate keys."""
    source = Path(path)
    digest = hashlib.sha256()
    with source.open("rb") as binary_file:
        for chunk in iter(lambda: binary_file.read(1024 * 1024), b""):
            digest.update(chunk)
    file_size = source.stat().st_size

    with source.open("r", encoding="utf-8-sig", newline="") as text_file:
        sample = text_file.read(65536)
        if delimiter is None:
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                selected_delimiter = dialect.delimiter
            except csv.Error:
                selected_delimiter = ","
        else:
            if delimiter not in {",", ";", "\t", "|"}:
                raise ValueError("delimiter must be comma, semicolon, tab or pipe")
            selected_delimiter = delimiter

    with source.open("r", encoding="utf-8-sig", newline="") as text_file:
        reader = csv.reader(text_file, delimiter=selected_delimiter, strict=True)
        try:
            raw_headers = next(reader)
        except StopIteration:
            raise ValueError("CSV file is empty") from None
        except csv.Error as error:
            raise ValueError(f"Could not read CSV header: {error}") from error

        headers = tuple(header.strip() for header in raw_headers)
        empty_headers = tuple(index for index, header in enumerate(headers) if not header)
        duplicates = tuple(sorted({
            header for header in headers if header and headers.count(header) > 1
        }))
        if duplicates:
            raise ValueError(f"CSV contains duplicate header names: {', '.join(duplicates)}")
        if empty_headers:
            raise ValueError("CSV contains empty header names")
        if not headers:
            raise ValueError("CSV has no columns")

        missing_required = tuple(sorted(set(required_columns) - set(headers)))
        missing_keys = set(key_columns) - set(headers)
        if missing_keys:
            raise ValueError(
                f"Key columns not found in CSV header: {', '.join(sorted(missing_keys))}"
            )

        row_count = 0
        blank_rows = 0
        malformed_rows = 0
        missing_cells = 0
        extra_cells = 0
        blank_cells = 0
        duplicate_keys = 0
        seen_keys: set[tuple[str, ...]] = set()
        key_indexes = tuple(headers.index(name) for name in key_columns)

        try:
            for row in reader:
                if not row or all(not value.strip() for value in row):
                    blank_rows += 1
                    continue
                row_count += 1
                if len(row) < len(headers):
                    malformed_rows += 1
                    missing_cells += len(headers) - len(row)
                elif len(row) > len(headers):
                    malformed_rows += 1
                    extra_cells += len(row) - len(headers)
                blank_cells += sum(
                    1 for value in row[: len(headers)] if not value.strip()
                )
                if key_indexes and len(row) >= len(headers):
                    key = tuple(row[index].strip() for index in key_indexes)
                    if all(key):
                        if key in seen_keys:
                            duplicate_keys += 1
                        else:
                            seen_keys.add(key)
        except csv.Error as error:
            message = f"Malformed CSV content near line {reader.line_num}: {error}"
            raise ValueError(message) from error

    return CSVInspection(
        file_size_bytes=file_size,
        sha256=digest.hexdigest(),
        delimiter=selected_delimiter,
        headers=headers,
        row_count=row_count,
        blank_row_count=blank_rows,
        malformed_row_count=malformed_rows,
        missing_cell_count=missing_cells,
        extra_cell_count=extra_cells,
        blank_cell_count=blank_cells,
        missing_required_columns=missing_required,
        duplicate_key_count=duplicate_keys,
        duplicate_headers=duplicates,
        empty_headers=empty_headers,
    )
