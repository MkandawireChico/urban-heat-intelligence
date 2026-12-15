# Blantyre City 2018 Ward Population Reference

## Dataset

`data/reference/blantyre_city_2018_ward_population.csv` contains a structured transcription of Table 1.1, "Population Distribution for Blantyre City, Malawi 2018", in the National Statistical Office's 2018 Malawi Population and Housing Census: Blantyre City Report (published February 2021).

Source PDF: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf

The report lists 23 city wards. The 23 ward total-population values sum to 800,264, matching the report's Blantyre City total. This arithmetic reconciliation checks transcription consistency only; it does not validate boundary geometry or establish comparability with another spatial dataset.

## Fields

| Field | Meaning |
|---|---|
| ward_name | Ward label as transcribed from the NSO table |
| total_population_2018 | Total population enumerated in the 2018 census |
| percent_of_city_2018 | Reported percentage of the city population; rounded by NSO |
| male_population_2018 | Reported male population |
| female_population_2018 | Reported female population |
| sex_ratio_males_per_100_females | Reported sex ratio |

## Use restrictions

- These are historical 2018 census counts, not current population estimates.
- Preserve the ward names as source labels. Do not silently harmonise spelling or merge wards.
- The CSV contains no geometry and does not prove that any 2018 or later boundary file uses identical ward extents.
- Join to spatial data only after a documented ward-name/code crosswalk has been reviewed and the boundary vintage and administrative purpose are compatible.
- Do not treat the counts as contemporaneous with 2025/2026 WorldPop modelled estimates.
- Percentages are reported rounded values and need not sum to exactly 100%.
- The dataset is a manually transcribed reference extract, not a replacement for the original NSO publication. Cite the NSO report in every downstream publication and retain this provenance note.
- No demographic attribute should be inferred beyond the reported aggregate counts.

## Verification performed

- 23 ward records are present.
- Sum of `total_population_2018` = 800,264.
- Sum of male counts = 401,172.
- Sum of female counts = 399,092.
- Male plus female counts = 800,264.
- These sums match the NSO city-level totals in Table 1.1.

The checks above were computed from the transcribed rows. Independent transcription review is still recommended before publication.
