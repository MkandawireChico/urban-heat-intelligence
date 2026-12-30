import { useEffect, useMemo, useState } from "react";
import { AlertCircle, ShieldCheck } from "lucide-react";

type BoundaryGeometry =
  | { type: "Polygon"; coordinates: number[][][] }
  | { type: "MultiPolygon"; coordinates: number[][][][] };
type BoundaryFeature = {
  type: "Feature";
  properties: Record<string, unknown> | null;
  geometry: BoundaryGeometry;
};
type BoundaryPayload = {
  status: "available";
  bounds_wgs84: [number, number, number, number];
  feature_count: number;
  geojson: { type: "FeatureCollection"; features: BoundaryFeature[] };
  authority_note: string;
  validation_note: string;
};
type IntegratedRecord = Record<string, unknown> & { ID_: string };
type IntegratedPayload = {
  record_type: "blantyre_planning_area_integrated_dataset";
  area_count: number;
  overall_status: "review_required";
  records: IntegratedRecord[];
  limitations: string[];
};
type Sentinel3AreaSummary = {
  ID_: string;
  area_name: string;
  valid_pixel_observations: number;
  valid_scene_count: number;
  mean_of_scene_means_c: number | null;
  median_of_scene_means_c: number | null;
  status: string;
};
type Sentinel3Summary = {
  record_type: "sentinel3_slstr_lst_planning_area_screening";
  status: "review_required";
  observation_count: number;
  valid_pixel_observations: number;
  planning_areas_with_observations: number;
  planning_area_summary: Sentinel3AreaSummary[];
};
type Indicator = {
  indicator_id: string;
  name: string;
  domain: string;
  unit: string;
  reference_period: string;
  source_id: string;
  spatial_method: string;
  limitations: string[];
  review_status: string;
};
type CataloguePayload = {
  indicator_count: number;
  overall_review_status: string;
  indicators: Indicator[];
};
type ReadinessPayload = {
  status: "review_required";
  indicator_count: number;
  comparison_readiness: {
    approved_comparisons: number;
    pairwise_results: unknown[];
  };
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validPosition(value: unknown): value is number[] {
  return Array.isArray(value) && value.length >= 2 &&
    typeof value[0] === "number" && Number.isFinite(value[0]) && value[0] >= -180 && value[0] <= 180 &&
    typeof value[1] === "number" && Number.isFinite(value[1]) && value[1] >= -90 && value[1] <= 90;
}

function validRing(value: unknown): value is number[][] {
  if (!Array.isArray(value) || value.length < 4 || !value.every(validPosition)) return false;
  const first = value[0];
  const last = value[value.length - 1];
  return first[0] === last[0] && first[1] === last[1];
}

function validateBoundaryPayload(value: unknown): BoundaryPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Planning-area boundary response is invalid.");
  }
  const payload = value as Record<string, unknown>;
  const bounds = payload.bounds_wgs84;
  const geojson = payload.geojson as Record<string, unknown> | null;
  if (
    payload.status !== "available" ||
    typeof payload.authority_note !== "string" ||
    typeof payload.validation_note !== "string" ||
    !Array.isArray(bounds) || bounds.length !== 4 ||
    !bounds.every(item => typeof item === "number" && Number.isFinite(item)) ||
    bounds[0] < -180 || bounds[1] < -90 || bounds[2] > 180 || bounds[3] > 90 ||
    bounds[0] >= bounds[2] || bounds[1] >= bounds[3] ||
    !geojson || geojson.type !== "FeatureCollection" ||
    !Array.isArray(geojson.features) || !geojson.features.length ||
    payload.feature_count !== geojson.features.length
  ) throw new Error("Planning-area boundary metadata, feature count or WGS84 bounds failed validation.");

  const identifiers: string[] = [];
  for (const [index, item] of geojson.features.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Boundary feature ${index + 1} is invalid.`);
    }
    const feature = item as Record<string, unknown>;
    const properties = feature.properties;
    const geometry = feature.geometry as Record<string, unknown> | null;
    if (
      feature.type !== "Feature" ||
      (properties !== null && (typeof properties !== "object" || Array.isArray(properties))) ||
      !geometry || typeof geometry !== "object"
    ) throw new Error(`Boundary feature ${index + 1} has invalid properties or geometry.`);
    const validPolygon = (coordinates: unknown): boolean =>
      Array.isArray(coordinates) && coordinates.length > 0 && coordinates.every(validRing);
    const validGeometry = geometry.type === "Polygon"
      ? validPolygon(geometry.coordinates)
      : geometry.type === "MultiPolygon" &&
        Array.isArray(geometry.coordinates) && geometry.coordinates.length > 0 &&
        geometry.coordinates.every(validPolygon);
    if (!validGeometry) throw new Error(`Boundary feature ${index + 1} has invalid or unclosed polygon rings.`);
    const id = (properties as Record<string, unknown> | null)?.ID_;
    if (typeof id !== "string" || !id.trim()) {
      throw new Error(`Boundary feature ${index + 1} has no planning-area identifier.`);
    }
    identifiers.push(id);
  }
  if (new Set(identifiers).size !== identifiers.length) {
    throw new Error("Planning-area boundary contains duplicate identifiers.");
  }
  return payload as unknown as BoundaryPayload;
}

function validateIntegratedPayload(value: unknown): IntegratedPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Integrated dataset response is invalid.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "blantyre_planning_area_integrated_dataset"
    || payload.area_count !== 26
    || payload.overall_status !== "review_required"
    || !Array.isArray(payload.records)
    || payload.records.length !== 26
  ) {
    throw new Error("Integrated dataset metadata or record count failed validation.");
  }
  const ids = payload.records.map((record, index) => {
    if (typeof record !== "object" || record === null) {
      throw new Error(`Integrated planning-area record ${index + 1} is invalid.`);
    }
    const id = (record as Record<string, unknown>).ID_;
    if (typeof id !== "string" || !id.trim()) {
      throw new Error(`Integrated planning-area record ${index + 1} has no ID_.`);
    }
    return id;
  });
  if (new Set(ids).size !== 26) {
    throw new Error("Integrated dataset contains duplicate planning-area IDs.");
  }
  return payload as unknown as IntegratedPayload;
}

function validateCataloguePayload(value: unknown): CataloguePayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Indicator catalogue response is invalid.");
  }
  const payload = value as Record<string, unknown>;
  if (payload.indicator_count !== 15 || payload.overall_review_status !== "review_required" ||
    !Array.isArray(payload.indicators) || payload.indicators.length !== 15) throw new Error("Indicator catalogue failed validation.");
  const ids = payload.indicators.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error("Indicator catalogue entry " + (index + 1) + " is invalid.");
    const item = entry as Record<string, unknown>;
    const fields = ["indicator_id", "name", "domain", "unit", "reference_period", "source_id", "spatial_method", "review_status"];
    if (fields.some(field => typeof item[field] !== "string" || !(item[field] as string).trim()) ||
      !Array.isArray(item.limitations) || !item.limitations.every(note => typeof note === "string" && note.trim())) {
      throw new Error("Indicator catalogue entry " + (index + 1) + " has incomplete metadata.");
    }
    const indicatorId = item.indicator_id as string;
    if (!(indicatorId in FIELD_BY_INDICATOR)) throw new Error("Indicator catalogue contains an unsupported indicator field.");
    return indicatorId;
  });
  if (new Set(ids).size !== ids.length) throw new Error("Indicator catalogue contains duplicate identifiers.");
  return payload as unknown as CataloguePayload;
}

function validateReadinessPayload(value: unknown): ReadinessPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Indicator readiness response is invalid.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.status !== "review_required"
    || payload.indicator_count !== 15
    || typeof payload.comparison_readiness !== "object"
    || payload.comparison_readiness === null
  ) throw new Error("Indicator readiness metadata failed validation.");
  const comparison = payload.comparison_readiness as Record<string, unknown>;
  if (!Number.isInteger(comparison.approved_comparisons) || (comparison.approved_comparisons as number) < 0 ||
    !Array.isArray(comparison.pairwise_results)) throw new Error("Indicator comparison-readiness summary failed validation.");
  return payload as unknown as ReadinessPayload;
}

const FIELD_BY_INDICATOR: Record<string, string> = {
  worldpop_population_estimate: "worldpop_population_estimate_people",
  worldpop_population_density: "worldpop_population_density_people_per_km2",
  ndvi_sep_mean: "ndvi_sep_mean",
  ndvi_oct_mean: "ndvi_oct_mean",
  worldcover_tree_cover_fraction: "worldcover_class_10_fraction",
  worldcover_shrubland_fraction: "worldcover_class_20_fraction",
  worldcover_grassland_fraction: "worldcover_class_30_fraction",
  worldcover_cropland_fraction: "worldcover_class_40_fraction",
  worldcover_built_up_fraction: "worldcover_class_50_fraction",
  worldcover_bare_sparse_fraction: "worldcover_class_60_fraction",
  worldcover_water_fraction: "worldcover_class_80_fraction",
  osm_building_footprint_fraction: "osm_mapped_building_footprint_fraction",
  osm_road_length_density: "osm_mapped_road_length_km_per_km2",
  osm_building_density: "osm_mapped_building_count_per_km2",
  osm_amenity_density: "osm_mapped_amenity_count_per_km2",
};

function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function formatValue(value: unknown, unit: string): string {
  const number = finiteNumber(value);
  if (number === null) return "Not available";
  if (unit === "fraction") return `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(number * 100)}%`;
  if (unit === "NDVI") return number.toFixed(3);
  if (unit === "celsius") return `${number.toFixed(1)} °C`;
  if (unit === "people") return new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(number);
  if (unit === "people_per_km2") return `${new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(number)} people/km²`;
  if (unit === "km_per_km2") return `${number.toFixed(2)} km/km²`;
  if (unit === "buildings_per_km2") return `${number.toFixed(1)} buildings/km²`;
  if (unit === "amenities_per_km2") return `${number.toFixed(2)} amenities/km²`;
  return String(number);
}

function rings(geometry: BoundaryGeometry): number[][][] {
  if (geometry.type === "Polygon") return geometry.coordinates;
  return geometry.coordinates.flat();
}

function project(
  point: number[],
  bounds: [number, number, number, number],
  width: number,
  height: number,
): [number, number] {
  const [minX, minY, maxX, maxY] = bounds;
  const scale = Math.min(
    (width - 40) / Math.max(maxX - minX, 0.000001),
    (height - 40) / Math.max(maxY - minY, 0.000001),
  );
  const drawnWidth = (maxX - minX) * scale;
  const drawnHeight = (maxY - minY) * scale;
  const offsetX = (width - drawnWidth) / 2;
  const offsetY = (height - drawnHeight) / 2;
  return [
    offsetX + (point[0] - minX) * scale,
    height - offsetY - (point[1] - minY) * scale,
  ];
}

function pathFor(
  geometry: BoundaryGeometry,
  bounds: [number, number, number, number],
  width: number,
  height: number,
): string {
  return rings(geometry).map(ring =>
    ring.map((point, index) => {
      const [x, y] = project(point, bounds, width, height);
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    }).join(" ") + " Z",
  ).join(" ");
}

export default function IntegratedIndicatorsWorkspace() {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [integrated, setIntegrated] = useState<IntegratedPayload | null>(null);
  const [catalogue, setCatalogue] = useState<CataloguePayload | null>(null);
  const [readiness, setReadiness] = useState<ReadinessPayload | null>(null);
  const [sentinel3, setSentinel3] = useState<Sentinel3Summary | null>(null);
  const [indicatorId, setIndicatorId] = useState("worldpop_population_estimate");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setError("");
    Promise.all([
      fetch(`${API_BASE}/api/v1/boundary`, { signal: controller.signal }).then(async response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<unknown>;
      }),
      fetch(`${API_BASE}/api/v1/integrated-dataset`, { signal: controller.signal }).then(async response => {
        if (!response.ok) throw new Error("Integrated dataset request failed");
        return response.json() as Promise<IntegratedPayload>;
      }),
      fetch(`${API_BASE}/api/v1/indicator-catalogue`, { signal: controller.signal }).then(async response => {
        if (!response.ok) throw new Error("Indicator catalogue request failed");
        return response.json() as Promise<CataloguePayload>;
      }),
      fetch(`${API_BASE}/api/v1/indicator-readiness`, { signal: controller.signal }).then(async response => {
        if (!response.ok) throw new Error("Indicator readiness request failed");
        return response.json() as Promise<ReadinessPayload>;
      }),
    ]).then(([boundaryValue, integratedValue, catalogueValue, readinessValue]) => {
      if (!active) return;
      setBoundary(validateBoundaryPayload(boundaryValue));
      setIntegrated(validateIntegratedPayload(integratedValue));
      setCatalogue(validateCataloguePayload(catalogueValue));
      setReadiness(validateReadinessPayload(readinessValue));
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : "Integrated data unavailable");
    });
    return () => { active = false; controller.abort(); };
  }, [retry]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setSentinel3(null);
    fetch("/data/sentinel3_slstr_lst_2025_planning_areas.json", { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("Sentinel-3 artifact unavailable");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Invalid Sentinel-3 artifact");
        const payload = value as Record<string, unknown>;
        if (payload.record_type !== "sentinel3_slstr_lst_planning_area_screening" || payload.status !== "review_required" ||
          !Number.isInteger(payload.observation_count) || (payload.observation_count as number) < 0 ||
          !Number.isInteger(payload.valid_pixel_observations) || (payload.valid_pixel_observations as number) < 0 ||
          !Number.isInteger(payload.planning_areas_with_observations) ||
          (payload.planning_areas_with_observations as number) < 0 || (payload.planning_areas_with_observations as number) > 26 ||
          !Array.isArray(payload.planning_area_summary) || payload.planning_area_summary.length !== 26) {
          throw new Error("Sentinel-3 artifact failed validation");
        }
        const ids = payload.planning_area_summary.map((entry, index) => {
          if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error("Sentinel-3 area " + (index + 1) + " is invalid.");
          const area = entry as Record<string, unknown>;
          if (typeof area.ID_ !== "string" || !area.ID_.trim() || typeof area.area_name !== "string" || !area.area_name.trim() ||
            !Number.isInteger(area.valid_pixel_observations) || (area.valid_pixel_observations as number) < 0 ||
            !Number.isInteger(area.valid_scene_count) || (area.valid_scene_count as number) < 0 ||
            (area.mean_of_scene_means_c !== null && (typeof area.mean_of_scene_means_c !== "number" || !Number.isFinite(area.mean_of_scene_means_c))) ||
            (area.median_of_scene_means_c !== null && (typeof area.median_of_scene_means_c !== "number" || !Number.isFinite(area.median_of_scene_means_c))) ||
            typeof area.status !== "string") throw new Error("Sentinel-3 area " + (index + 1) + " failed validation.");
          return area.ID_;
        });
        if (new Set(ids).size !== 26) throw new Error("Sentinel-3 artifact contains duplicate planning-area identifiers.");
        if (active) setSentinel3(payload as unknown as Sentinel3Summary);
      })
      .catch(() => { if (active) setSentinel3(null); });
    return () => { active = false; controller.abort(); };
  }, [retry]);

  const indicator = useMemo(
    () => catalogue?.indicators.find(item => item.indicator_id === indicatorId) ?? null,
    [catalogue, indicatorId],
  );

  const records = useMemo(
    () => integrated?.records ?? [],
    [integrated],
  );

  const values = useMemo(() => {
    if (!indicator) return [];
    const field = FIELD_BY_INDICATOR[indicator.indicator_id];
    return records.map(record => ({
      id: record.ID_,
      value: finiteNumber(record[field]),
    })).filter(item => item.value !== null);
  }, [indicator, records]);

  const range = useMemo(() => {
    if (!values.length) return null;
    return {
      min: Math.min(...values.map(item => item.value as number)),
      max: Math.max(...values.map(item => item.value as number)),
    };
  }, [values]);

  const selected = useMemo(
    () => records.find(record => record.ID_ === selectedId) ?? null,
    [records, selectedId],
  );
  const selectedSentinel3 = useMemo(
    () => sentinel3?.planning_area_summary.find(record => record.ID_ === selectedId) ?? null,
    [sentinel3, selectedId],
  );

  if (error) {
    return <section className="panel integrated-workspace-state">
      <AlertCircle size={20}/>
      <h2>Indicator data could not be loaded</h2>
      <p>{error}</p>
      <button type="button" className="button button--secondary" onClick={() => setRetry(value => value + 1)}>Retry</button>
    </section>;
  }
  if (!boundary || !integrated || !catalogue || !readiness) {
    return <section className="panel integrated-workspace-state" role="status" aria-live="polite">Loading indicator data…</section>;
  }

  const bounds = boundary.bounds_wgs84;
  const width = 720;
  const height = 410;
  const field = indicator ? FIELD_BY_INDICATOR[indicator.indicator_id] : null;

  function colorFor(record: IntegratedRecord): string {
    if (!field) return "#dbe6f3";
    const value = finiteNumber(record[field]);
    if (value === null || !range) return "#edf0f4";
    const ratio = range.max === range.min ? 0.5 : (value - range.min) / (range.max - range.min);
    const colors = ["#eaf2ff", "#bdd4f5", "#82ace6", "#4b82c3", "#225a99"];
    return colors[Math.min(colors.length - 1, Math.floor(ratio * colors.length))];
  }

  return <section className="integrated-workspace" aria-busy={!boundary || !integrated || !catalogue || !readiness}>
    <div className="integrated-warning" role="status">
      <ShieldCheck size={17}/>
    <div><strong>{readiness.status.replaceAll("_", " ")}</strong><span>{catalogue.indicator_count} registered indicators · {readiness.comparison_readiness.approved_comparisons} approved comparisons · no composite risk score</span></div>
    </div>
    <div className="integrated-grid">
      <section className="panel integrated-map-panel">
        <div className="integrated-heading">
          <div><h2>Explore indicators by planning area</h2><p>{indicator?.name ?? "Select an indicator"}</p></div>
          <div className="integrated-heading-actions">
            <select value={indicatorId} onChange={event => setIndicatorId(event.target.value)} aria-label="Select indicator">
              {catalogue.indicators.map(item => <option key={item.indicator_id} value={item.indicator_id}>{item.name}</option>)}
            </select>
            <a
              className="button button--secondary"
              href={`${API_BASE}/api/v1/integrated-dataset.csv`}
              download="blantyre_26_area_integrated_dataset.csv"
            >
              Export CSV
            </a>
          </div>
        </div>
        {indicator && <div className="integrated-map-label">
          <span>{indicator.unit}</span>
          <span>Review status: {indicator.review_status.replaceAll("_", " ")}</span>
        </div>}
        <svg className="integrated-map" viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`Blantyre planning-area selector. Choose an area to inspect ${indicator?.name ?? "indicator"} values.`}>
          {boundary.geojson.features.map((feature, index) => {
            const id = String(feature.properties?.ID_ ?? "");
            const record = records.find(item => item.ID_ === id);
            const areaName = String(feature.properties?.area_name ?? feature.properties?.name ?? id);
            const mapValue = field && record ? formatValue(record[field], indicator?.unit ?? "") : "No linked indicator record";
            return <path
              key={id || index}
              d={pathFor(feature.geometry, bounds, width, height)}
              fill={record ? colorFor(record) : "#edf0f4"}
              stroke="#ffffff"
              strokeWidth="1.2"
              onClick={() => setSelectedId(id)}
              onKeyDown={event => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setSelectedId(id);
                }
              }}
              role="button"
              tabIndex={0}
              aria-label={`Planning area ${areaName}, ${id}. ${indicator?.name ?? "Indicator"}: ${mapValue}` }
              aria-pressed={selectedId === id}
            />;
          })}
        </svg>
        {range && <div className="integrated-legend"><span>{formatValue(range.min, indicator?.unit ?? "")}</span><div/><span>{formatValue(range.max, indicator?.unit ?? "")}</span></div>}
      </section>
      <aside className="panel integrated-detail" aria-live="polite">
        <h2>Planning-area detail</h2>
        {selected ? <>
          <div className="integrated-detail-id">{selected.ID_}</div>
          <dl>
            <dt>Population estimate</dt><dd>{formatValue(selected.worldpop_population_estimate_people, "people")}</dd>
            <dt>Population coverage</dt><dd>{formatValue(selected.worldpop_valid_fraction, "fraction")}</dd>
            {finiteNumber(selected.worldpop_valid_fraction) !== null
              && (finiteNumber(selected.worldpop_valid_fraction) as number) < 0.95
              && <><dt>Population coverage warning</dt><dd>Below 95%; modelled estimate coverage is incomplete.</dd></>}
            <dt>September mean NDVI</dt><dd>{formatValue(selected.ndvi_sep_mean, "NDVI")}</dd>
            <dt>October mean NDVI</dt><dd>{formatValue(selected.ndvi_oct_mean, "NDVI")}</dd>
            <dt>Sentinel-3 morning LST · 1 km</dt><dd>{formatValue(selectedSentinel3?.mean_of_scene_means_c, "celsius")}</dd>
            <dt>Sentinel-3 valid scenes</dt><dd>{selectedSentinel3?.valid_scene_count ?? "Not available"}</dd>
            <dt>Sentinel-3 pixel observations</dt><dd>{selectedSentinel3?.valid_pixel_observations ?? "Not available"}</dd>
            <dt>Built-up fraction</dt><dd>{formatValue(selected.worldcover_class_50_fraction, "fraction")}</dd>
            <dt>Mapped building footprint</dt><dd>{formatValue(selected.osm_mapped_building_footprint_fraction, "fraction")}</dd>
            <dt>Mapped road density</dt><dd>{formatValue(selected.osm_mapped_road_length_km_per_km2, "km_per_km2")}</dd>
          </dl>
        </> : <p>Select a planning-area polygon to inspect the available source indicators.</p>}
      </aside>
    </div>
    <section className="panel integrated-catalogue-detail">
      <h2>Sentinel-3 morning land-surface temperature</h2>
      {sentinel3 ? <>
        <p>The summary uses {sentinel3.observation_count} daytime SLSTR observations collected in September and October 2025. The 1 km data provides city-scale context, not neighbourhood-level detail.</p>
        <div className="integrated-facts">
          <span><small>Nominal resolution</small><strong>1 km</strong></span>
          <span><small>Daytime scenes</small><strong>{sentinel3.observation_count}</strong></span>
          <span><small>Valid pixel observations</small><strong>{sentinel3.valid_pixel_observations.toLocaleString("en")}</strong></span>
          <span><small>Areas with observations</small><strong>{sentinel3.planning_areas_with_observations} / 26</strong></span>
          <span><small>Review status</small><strong>Review required</strong></span>
        </div>
      </> : <p>Sentinel-3 screening evidence is not available in this deployment.</p>}
      <a className="button button--secondary" href="/data/sentinel3_slstr_lst_2025_planning_areas.csv" download="sentinel3_slstr_lst_2025_planning_areas.csv">Export Sentinel-3 area summary</a>
      <p className="integrated-method"><strong>Interpretation limits</strong> These morning land-surface temperature snapshots do not represent daily maximum heat, near-surface air temperature, indoor temperature or personal heat exposure. The 1 km grid is too coarse for 30 m neighbourhood-level interpretation. Landsat-based temperature and population-weighted LST remain held.</p>
    </section>
    {indicator && <section className="panel integrated-catalogue-detail">
      <h2>{indicator.name}</h2>
      <div className="integrated-facts">
        <span><small>Domain</small><strong>{indicator.domain}</strong></span>
        <span><small>Unit</small><strong>{indicator.unit}</strong></span>
        <span><small>Reference period</small><strong>{indicator.reference_period}</strong></span>
        <span><small>Source</small><strong>{indicator.source_id}</strong></span>
        <span><small>Review</small><strong>{indicator.review_status}</strong></span>
      </div>
      <p className="integrated-method"><strong>Spatial method</strong> {indicator.spatial_method}</p>
      <details className="integrated-limit-details"><summary>Method notes</summary>{indicator.limitations.map((limitation, index) => <p className="integrated-limit" key={index}>{limitation}</p>)}</details>
    </section>}
  </section>;
}
