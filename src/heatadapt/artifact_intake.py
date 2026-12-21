"""Bounded structural inspection for tabular and raster intake uploads.

This module deliberately separates file-format checks from scientific validation.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from typing import Any


def inspect_artifact(raw: bytes, suffix: str) -> dict[str, Any]:
    """Inspect CSV structure or a TIFF container header without altering source bytes."""
    digest = hashlib.sha256(raw).hexdigest()
    if suffix == ".csv":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("CSV must use UTF-8 or UTF-8 with BOM encoding") from error
        if not text.strip():
            raise ValueError("CSV file contains no tabular data")
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(io.StringIO(text, newline=""), dialect)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError("CSV header is missing") from error
        if not header or any(not cell.strip() for cell in header):
            raise ValueError("CSV contains an empty header")
        normalised = [cell.strip().casefold() for cell in header]
        if len(set(normalised)) != len(normalised):
            raise ValueError("CSV contains duplicate header names")
        row_count = blank_rows = malformed_rows = blank_cells = 0
        for row in reader:
            if not row or all(not cell.strip() for cell in row):
                blank_rows += 1
                continue
            row_count += 1
            if len(row) != len(header):
                malformed_rows += 1
            blank_cells += sum(not cell.strip() for cell in row)
        return {
            "format": "csv", "sha256": digest, "file_size_bytes": len(raw),
            "encoding": "utf-8-sig-compatible", "delimiter": dialect.delimiter,
            "columns": header, "column_count": len(header), "data_rows": row_count,
            "blank_rows": blank_rows, "malformed_rows": malformed_rows,
            "blank_cells": blank_cells,
            "decision_gate": "hold" if malformed_rows else "review_required",
        }
    if suffix in {".tif", ".tiff"}:
        if len(raw) < 8 or raw[:4] not in {b"II*\\x00", b"MM\\x00*", b"II+\\x00", b"MM\\x00+"}:
            raise ValueError("Raster upload is not a recognised TIFF or BigTIFF container")
        return {
            "format": "geotiff_candidate", "sha256": digest, "file_size_bytes": len(raw),
            "container_header": "tiff_or_bigtiff", "decision_gate": "review_required",
            "raster_metadata_status": "deferred",
        }
    raise ValueError("Supported formats are CSV and GeoTIFF (.tif or .tiff)")
