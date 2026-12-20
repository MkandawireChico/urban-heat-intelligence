# Export city-wide screening reports

The exporter creates a PDF summary and a one-row CSV from a provisional city-wide population-weighted LST JSON report.

## Run

```powershell
heatadapt-export-citywide-screening --source-report data/processed/citywide_population_weighted_lst_2025.json --pdf-output data/processed/reports/blantyre_citywide_lst_screening_2025.pdf --csv-output data/processed/reports/blantyre_citywide_lst_screening_2025.csv
```

Use `--force` only when replacing reviewed exports.

## Contents

The PDF includes:
- Report status and study-area description.
- Population-weighted satellite LST and represented population.
- Population and valid-LST support fractions and their thresholds.
- Boundary source and provisional status.
- WorldPop source and year.
- Composite and analysis-grid details.
- Interpretation limits and source report checksum.

The CSV contains one machine-readable city-wide record with the main indicator, support metrics, data year, grid, source identifiers and checksums.

## Reporting limits

The exporter does not upgrade a held or review-required result to an approved result. The PDF and CSV preserve the source report status. They do not create ward estimates, official population counts, air-temperature measurements, personal heat exposure, clinical risk or measured cooling effects.
