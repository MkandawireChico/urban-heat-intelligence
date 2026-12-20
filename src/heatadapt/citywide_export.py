"""Export a provisional city-wide screening report to PDF and CSV."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display(value: Any, suffix: str = "") -> str:
    if value is None or isinstance(value, bool):
        return "Not available" if value is None else str(value)
    if isinstance(value, (int, float)):
        return f"{value:,.2f}{suffix}"
    return str(value)


def _display_fraction(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "Not available"
    return f"{value * 100:.1f}%"


def export_citywide_screening_report(
    source_report_path: str | Path,
    pdf_output_path: str | Path,
    csv_output_path: str | Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    source = Path(source_report_path)
    pdf_output = Path(pdf_output_path)
    csv_output = Path(csv_output_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    outputs = {pdf_output.resolve(), csv_output.resolve()}
    if len(outputs) != 2 or source.resolve() in outputs:
        raise ValueError("Source report, PDF and CSV paths must be different")
    if not force and (pdf_output.exists() or csv_output.exists()):
        raise FileExistsError("One or more export files already exist")

    report = json.loads(source.read_text(encoding="utf-8"))
    if (
        not isinstance(report, dict)
        or report.get("record_type") != "provisional_citywide_population_weighted_lst_screen"
    ):
        raise ValueError("Input is not a provisional city-wide screening report")
    result_value = report.get("citywide_result")
    if result_value is not None and not isinstance(result_value, dict):
        raise ValueError("Screening report city-wide result must be an object or null")
    result = result_value or {}

    pdf_output.parent.mkdir(parents=True, exist_ok=True)
    csv_output.parent.mkdir(parents=True, exist_ok=True)
    pdf_temp: str | None = None
    csv_temp: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=pdf_output.parent, prefix=f".{pdf_output.name}.", suffix=".tmp.pdf", delete=False
        ) as temporary:
            pdf_temp = temporary.name
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=csv_output.parent,
            prefix=f".{csv_output.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            csv_temp = temporary.name
            fields = [
                "report_status",
                "study_area",
                "boundary_status",
                "boundary_source",
                "population_source",
                "population_year",
                "population_weighted_lst_celsius",
                "represented_population_people",
                "valid_population_people",
                "population_support_fraction",
                "minimum_population_support_fraction",
                "target_lst_valid_fraction",
                "minimum_lst_valid_fraction",
                "joint_valid_pixels",
                "analysis_grid_crs",
                "analysis_grid_resolution_m",
                "boundary_sha256",
                "population_sha256",
                "composite_sha256",
                "source_report_sha256",
            ]
            writer = csv.DictWriter(temporary, fieldnames=fields)
            writer.writeheader()
            writer.writerow({
                "report_status": report.get("status"),
                "study_area": report.get("study_area"),
                "boundary_status": report.get("boundary", {}).get("status"),
                "boundary_source": report.get("boundary", {}).get("source", {}).get("provider"),
                "population_source": report.get("population", {}).get("data_source"),
                "population_year": report.get("population", {}).get("year"),
                "population_weighted_lst_celsius": result.get("population_weighted_lst_celsius"),
                "represented_population_people": result.get("represented_population_people"),
                "valid_population_people": result.get("valid_population_people"),
                "population_support_fraction": result.get("population_support_fraction"),
                "minimum_population_support_fraction": report.get("minimum_population_support_fraction"),
                "target_lst_valid_fraction": report.get("temperature_alignment", {}).get("target_valid_fraction"),
                "minimum_lst_valid_fraction": report.get("minimum_lst_valid_fraction"),
                "joint_valid_pixels": result.get("joint_valid_pixels"),
                "analysis_grid_crs": report.get("grid", {}).get("crs"),
                "analysis_grid_resolution_m": report.get("grid", {}).get("resolution_m"),
                "boundary_sha256": report.get("boundary", {}).get("sha256"),
                "population_sha256": report.get("population", {}).get("sha256"),
                "composite_sha256": report.get("temperature", {}).get("sha256"),
                "source_report_sha256": _sha256(source),
            })

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#18324F"),
            spaceAfter=4 * mm,
        )
        body_style = ParagraphStyle(
            "ReportBody",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#394B5F"),
        )
        small_style = ParagraphStyle(
            "ReportSmall",
            parent=body_style,
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#68798B"),
        )
        heading_style = ParagraphStyle(
            "ReportHeading",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#23486D"),
            spaceBefore=4 * mm,
            spaceAfter=2 * mm,
        )

        boundary = report.get("boundary", {})
        population = report.get("population", {})
        temperature = report.get("temperature", {})
        grid = report.get("grid", {})
        lst_alignment = report.get("temperature_alignment", {})
        status = str(report.get("status", "unknown")).replace("_", " ").upper()
        status_colour = "#A66A15" if report.get("status") == "review_required" else "#B44E45"

        story: list[Any] = [
            Paragraph("Urban Heat Intelligence", title_style),
            Paragraph("Blantyre city-wide population-weighted LST screening", styles["Heading2"]),
            Spacer(1, 2 * mm),
            Paragraph(
                f'<font color="{status_colour}"><b>{escape(status)}</b></font>',
                body_style,
            ),
            Spacer(1, 2 * mm),
            Paragraph(escape(str(report.get("study_area", "Blantyre provisional study area"))), body_style),
            Paragraph(
                "This report presents a provisional spatial screening statistic. "
                "It is not an official ward estimate, personal heat-exposure measure, "
                "clinical risk estimate or measured cooling outcome.",
                body_style,
            ),
            HRFlowable(width="100%", thickness=0.7, color=colors.HexColor("#DCE4EC"), spaceBefore=4 * mm, spaceAfter=2 * mm),
            Paragraph("Screening result", heading_style),
        ]

        metric_data = [
            ["Indicator", "Value"],
            ["Population-weighted satellite LST", _display(result.get("population_weighted_lst_celsius"), " °C")],
            ["Represented modelled population", _display(result.get("represented_population_people"), " people")],
            ["Valid population in study area", _display(result.get("valid_population_people"), " people")],
            ["Population support fraction", _display_fraction(result.get("population_support_fraction"))],
            ["Minimum population support required", _display_fraction(report.get("minimum_population_support_fraction"))],
            ["Valid LST target-grid fraction", _display_fraction(lst_alignment.get("target_valid_fraction"))],
            ["Minimum LST support required", _display_fraction(report.get("minimum_lst_valid_fraction"))],
            ["Joint valid pixels", _display(result.get("joint_valid_pixels"))],
        ]
        metrics = Table(metric_data, colWidths=[86 * mm, 80 * mm], repeatRows=1)
        metrics.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF1F8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#294C70")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E1E7ED")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([
            metrics,
            Paragraph("Source and spatial provenance", heading_style),
        ])
        provenance_rows = [
            ["Item", "Recorded value"],
            ["Boundary", boundary.get("file", "Not recorded")],
            ["Boundary status", boundary.get("status", "Not recorded")],
            ["Boundary provider", boundary.get("source", {}).get("provider", "Not recorded")],
            ["Population source", population.get("data_source", "Not recorded")],
            ["Population year", _display(population.get("year"))],
            ["Temperature input", temperature.get("file", "Not recorded")],
            ["Analysis CRS", grid.get("crs", "Not recorded")],
            ["Grid resolution", _display(grid.get("resolution_m"), " m")],
        ]
        provenance_table = Table(provenance_rows, colWidths=[48 * mm, 118 * mm], repeatRows=1)
        provenance_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F5F8")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E1E7ED")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([
            provenance_table,
            Paragraph("Interpretation and limitations", heading_style),
        ])
        for item in report.get("limitations", []):
            story.append(Paragraph(f"• {escape(str(item))}", small_style))
            story.append(Spacer(1, 1 * mm))
        story.extend([
            Spacer(1, 3 * mm),
            Paragraph(
                f"Source report: {escape(source.name)}<br/>"
                f"Source report SHA-256: {escape(_sha256(source))}<br/>"
                f"Generated UTC: {datetime.now(UTC).isoformat()}",
                small_style,
            ),
        ])

        document = SimpleDocTemplate(
            pdf_temp,
            pagesize=A4,
            rightMargin=20 * mm,
            leftMargin=20 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title="Blantyre city-wide population-weighted LST screening",
            author="Urban Heat Intelligence",
        )
        document.build(story)
        os.replace(pdf_temp, pdf_output)
        pdf_temp = None
        os.replace(csv_temp, csv_output)
        csv_temp = None
    finally:
        for temporary in (pdf_temp, csv_temp):
            if temporary:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass

    return {
        "pdf_output": str(pdf_output),
        "csv_output": str(csv_output),
        "source_report_sha256": _sha256(source),
        "pdf_sha256": _sha256(pdf_output),
        "csv_sha256": _sha256(csv_output),
        "status": report.get("status"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-report", required=True, type=Path)
    parser.add_argument("--pdf-output", required=True, type=Path)
    parser.add_argument("--csv-output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = export_citywide_screening_report(
            args.source_report,
            args.pdf_output,
            args.csv_output,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"City-wide report export failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
