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
  if (
    payload.indicator_count !== 15
    || payload.overall_review_status !== "review_required"
    || !Array.isArray(payload.indicators)
    || payload.indicators.length !== 15
  ) {
    throw new Error("Indicator catalogue failed validation.");
  }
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
  ) {
    throw new Error("Indicator readiness metadata failed validation.");
  }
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
  const [indicatorId, setIndicatorId] = useState("worldpop_population_estimate");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setError("");
    Promise.all([
      fetch(`${API_BASE}/api/v1/boundary`).then(async response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<BoundaryPayload>;
      }),
      fetch(`${API_BASE}/api/v1/integrated-dataset`).then(async response => {
        if (!response.ok) throw new Error("Integrated dataset request failed");
        return response.json() as Promise<IntegratedPayload>;
      }),
      fetch(`${API_BASE}/api/v1/indicator-catalogue`).then(async response => {
        if (!response.ok) throw new Error("Indicator catalogue request failed");
        return response.json() as Promise<CataloguePayload>;
      }),
      fetch(`${API_BASE}/api/v1/indicator-readiness`).then(async response => {
        if (!response.ok) throw new Error("Indicator readiness request failed");
        return response.json() as Promise<ReadinessPayload>;
      }),
    ]).then(([boundaryValue, integratedValue, catalogueValue, readinessValue]) => {
      if (!active) return;
      if (boundaryValue.status !== "available") throw new Error("Planning-area boundary is unavailable");
      setBoundary(boundaryValue);
      setIntegrated(validateIntegratedPayload(integratedValue));
      setCatalogue(validateCataloguePayload(catalogueValue));
      setReadiness(validateReadinessPayload(readinessValue));
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : "Integrated data unavailable");
    });
    return () => { active = false; };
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

  if (error) {
    return <section className="panel integrated-workspace-state">
      <AlertCircle size={20}/>
      <h2>Integrated indicator workspace unavailable</h2>
      <p>{error}</p>
      <button type="button" className="button button--secondary" onClick={() => setRetry(value => value + 1)}>Retry</button>
    </section>;
  }
  if (!boundary || !integrated || !catalogue || !readiness) {
    return <section className="panel integrated-workspace-state" role="status" aria-live="polite">Loading validated integrated indicators…</section>;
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
          <div><h2>Planning-area spatial explorer</h2><p>{indicator?.name ?? "Select an indicator"}</p></div>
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
        <svg className="integrated-map" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Blantyre planning-area thematic map">
          {boundary.geojson.features.map((feature, index) => {
            const id = String(feature.properties?.ID_ ?? "");
            const record = records.find(item => item.ID_ === id);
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
              aria-label={`Planning area ${id}`}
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
            <dt>Built-up fraction</dt><dd>{formatValue(selected.worldcover_class_50_fraction, "fraction")}</dd>
            <dt>Mapped building footprint</dt><dd>{formatValue(selected.osm_mapped_building_footprint_fraction, "fraction")}</dd>
            <dt>Mapped road density</dt><dd>{formatValue(selected.osm_mapped_road_length_km_per_km2, "km_per_km2")}</dd>
          </dl>
        </> : <p>Select a planning-area polygon to inspect the available source indicators.</p>}
      </aside>
    </div>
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
