import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Map as MapIcon, Search, ShieldCheck } from "lucide-react";

type Position = [number, number];
type PolygonGeometry = { type: "Polygon"; coordinates: Position[][] };
type MultiPolygonGeometry = { type: "MultiPolygon"; coordinates: Position[][][] };
type WardFeature = {
  type: "Feature";
  properties: Record<string, unknown> | null;
  geometry: PolygonGeometry | MultiPolygonGeometry;
};
type BoundaryPayload = {
  status: "missing" | "available" | "invalid";
  name: string;
  authority_note: string;
  validation_note: string;
  feature_count: number | null;
  geojson: { type: "FeatureCollection"; features: WardFeature[] } | null;
};
type IntegratedRecord = {
  ID_: string;
  worldpop_population_estimate_people: number | null;
  worldpop_population_density_people_per_km2: number | null;
  worldpop_valid_fraction: number | null;
  ndvi_oct_mean: number | null;
  ndvi_oct_valid_pixel_fraction: number | null;
  worldcover_class_10_fraction: number | null;
  worldcover_class_50_fraction: number | null;
  worldpop_status: string;
  ndvi_oct_status: string;
  worldcover_status: string;
  [key: string]: unknown;
};
type IntegratedPayload = {
  record_type: "blantyre_planning_area_integrated_dataset";
  geographic_unit: "planning_area";
  overall_status: "review_required";
  area_count: number;
  area_id_field: "ID_";
  records: IntegratedRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validPosition(value: unknown): value is Position {
  return Array.isArray(value) && value.length >= 2 &&
    typeof value[0] === "number" && Number.isFinite(value[0]) && value[0] >= -180 && value[0] <= 180 &&
    typeof value[1] === "number" && Number.isFinite(value[1]) && value[1] >= -90 && value[1] <= 90;
}

function validRing(value: unknown): value is Position[] {
  if (!Array.isArray(value) || value.length < 4 || !value.every(validPosition)) return false;
  const first = value[0], last = value[value.length - 1];
  return first[0] === last[0] && first[1] === last[1];
}

function validateBoundary(value: unknown): BoundaryPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Boundary service returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (!["missing", "available", "invalid"].includes(String(payload.status)) ||
      typeof payload.name !== "string" || typeof payload.authority_note !== "string" ||
      typeof payload.validation_note !== "string") {
    throw new Error("Boundary metadata is incomplete or has an unknown status.");
  }
  if (payload.status !== "available") {
    if (payload.geojson !== null && payload.geojson !== undefined) {
      throw new Error("Unavailable boundary metadata unexpectedly includes geometry.");
    }
    return payload as unknown as BoundaryPayload;
  }
  const collection = payload.geojson as Record<string, unknown> | null;
  if (!collection || collection.type !== "FeatureCollection" ||
      !Array.isArray(collection.features) || collection.features.length === 0 ||
      !Number.isInteger(payload.feature_count) || payload.feature_count !== collection.features.length) {
    throw new Error("Boundary feature collection or feature count failed validation.");
  }
  for (const [index, item] of collection.features.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Boundary feature ${index + 1} is invalid.`);
    }
    const feature = item as Record<string, unknown>;
    const geometry = feature.geometry as Record<string, unknown> | null;
    const coordinates = geometry?.coordinates;
    const validGeometry = geometry?.type === "Polygon"
      ? Array.isArray(coordinates) && coordinates.length > 0 && coordinates.every(validRing)
      : geometry?.type === "MultiPolygon"
        ? Array.isArray(coordinates) && coordinates.length > 0 &&
          coordinates.every(polygon => Array.isArray(polygon) && polygon.length > 0 && polygon.every(validRing))
        : false;
    if (feature.type !== "Feature" ||
        (feature.properties !== null && (typeof feature.properties !== "object" || Array.isArray(feature.properties))) ||
        !validGeometry) {
      throw new Error(`Boundary feature ${index + 1} has invalid GeoJSON geometry or properties.`);
    }
  }
  return payload as unknown as BoundaryPayload;
}

function sourceValue(properties: Record<string, unknown> | null, key: string): string | null {
  const value = properties?.[key];
  return typeof value === "string" || typeof value === "number" ? String(value) : null;
}

function formatNumber(value: unknown, fractionDigits = 0): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not available";
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: fractionDigits,
    minimumFractionDigits: fractionDigits,
  }).format(value);
}

function formatPercent(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${formatNumber(value * 100, 1)}%`
    : "Not available";
}

function validateIntegratedDataset(value: unknown): IntegratedPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Integrated contextual dataset returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "blantyre_planning_area_integrated_dataset" ||
    payload.geographic_unit !== "planning_area" ||
    payload.overall_status !== "review_required" ||
    payload.area_id_field !== "ID_" ||
    !Number.isInteger(payload.area_count) ||
    (payload.area_count as number) < 1 ||
    !Array.isArray(payload.records) ||
    payload.records.length !== payload.area_count ||
    !Array.isArray(payload.limitations) ||
    !payload.limitations.every(item => typeof item === "string")
  ) throw new Error("Integrated contextual dataset failed metadata validation.");

  const identifiers = new Set<string>();
  const numericFields = [
    "worldpop_population_estimate_people",
    "worldpop_population_density_people_per_km2",
    "worldpop_valid_fraction",
    "ndvi_oct_mean",
    "ndvi_oct_valid_pixel_fraction",
    "worldcover_class_10_fraction",
    "worldcover_class_50_fraction",
  ];
  for (const [index, item] of payload.records.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Integrated planning-area record ${index + 1} is invalid.`);
    }
    const record = item as Record<string, unknown>;
    if (typeof record.ID_ !== "string" || !record.ID_.trim() || identifiers.has(record.ID_)) {
      throw new Error("Integrated planning-area identifiers are missing or duplicated.");
    }
    identifiers.add(record.ID_);
    for (const field of numericFields) {
      const metric = record[field];
      if (metric !== null && metric !== undefined &&
        (typeof metric !== "number" || !Number.isFinite(metric))) {
        throw new Error(`Integrated planning-area record ${index + 1} has an invalid ${field} value.`);
      }
    }
  }
  return payload as unknown as IntegratedPayload;
}

export default function WardProfiles() {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [integrated, setIntegrated] = useState<IntegratedPayload | null>(null);
  const [integratedMessage, setIntegratedMessage] = useState("Loading available contextual indicators…");
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setFailed(false);
    setBoundary(null);
    setIntegrated(null);
    setIntegratedMessage("Loading available contextual indicators…");

    fetch(`${API_BASE}/api/v1/boundary`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<unknown>;
      })
      .then(payload => { if (active) setBoundary(validateBoundary(payload)); })
      .catch(() => { if (active && !controller.signal.aborted) setFailed(true); });

    fetch(`${API_BASE}/api/v1/integrated-dataset`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Integrated contextual dataset request failed");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        const payload = validateIntegratedDataset(value);
        if (active) {
          setIntegrated(payload);
          setIntegratedMessage(`Contextual dataset loaded · ${payload.area_count} planning areas · review required`);
        }
      })
      .catch(() => {
        if (active && !controller.signal.aborted) setIntegratedMessage("Contextual indicators are unavailable. Retry to load the latest published dataset.");
      });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);

  const areas = useMemo(() => {
    if (!boundary?.geojson) return [];
    return boundary.geojson.features.map((feature, index) => ({
      index,
      name: sourceValue(feature.properties, "TA_NAME") ?? sourceValue(feature.properties, "NAME1_"),
      sourceId: sourceValue(feature.properties, "ID_"),
      area: sourceValue(feature.properties, "AREA"),
      geometryType: feature.geometry.type,
    }));
  }, [boundary]);

  const recordsByArea = useMemo(() => {
    const records = new globalThis.Map<string, IntegratedRecord>();
    for (const record of integrated?.records ?? []) records.set(record.ID_, record);
    return records;
  }, [integrated]);

  const filtered = areas.filter(area => {
    const text = `${area.name ?? ""} ${area.sourceId ?? ""}`.toLowerCase();
    return text.includes(query.trim().toLowerCase());
  });

  if (failed) return <section className="panel ward-state" role="alert"><AlertCircle size={20}/><h2>Area profiles could not load</h2><p>The spatial service did not return the Blantyre boundary.</p><button type="button" className="button button--secondary" onClick={() => setRetryKey(value => value + 1)}>Retry area profiles</button></section>;
  if (!boundary) return <section className="panel ward-state" role="status" aria-live="polite">Loading validated planning-area boundary…</section>;
  if (boundary.status !== "available" || !boundary.geojson) return <section className="panel ward-state" role="status"><MapIcon size={22}/><h2>Area geometry is not ready</h2><p>{boundary.validation_note}</p><span className="ward-authority-note">{boundary.authority_note}</span><button type="button" className="button button--secondary" onClick={() => setRetryKey(value => value + 1)}>Retry area profiles</button></section>;

  return <section className="panel ward-workspace" aria-busy={!boundary}>
    <div className="ward-workspace-heading"><div><h2>Planning-area profiles</h2><p>Browse source geography and the population, vegetation and land-cover evidence available for each area.</p></div><span className="ward-count"><MapIcon size={14}/>{areas.length} source areas</span></div>
    <div className={integrated ? "ward-analytics-note ward-analytics-note--available" : "ward-analytics-note"} role="status" aria-live="polite">
      <ShieldCheck size={15}/><span>{integratedMessage}</span>
    </div>
    <div className="ward-toolbar" aria-live="polite"><label className="ward-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search planning-area name or ID" aria-label="Search planning areas"/></label><span>{filtered.length} shown</span></div>
    <div className="ward-grid" aria-label="Planning-area records">{filtered.map(area => {
      const record = area.sourceId ? recordsByArea.get(area.sourceId) : undefined;
      return <article className="ward-card" key={area.sourceId ?? area.index}>
        <div className="ward-card-top"><span className="ward-number">{String(area.index + 1).padStart(2, "0")}</span><span className="ward-source-id">{area.sourceId ? `Source ID ${area.sourceId}` : "Source ID unavailable"}</span></div>
        <h3>{area.name ?? `Unnamed source area ${area.index + 1}`}</h3>
        <div className="ward-attributes"><span><small>Source area field</small><strong>{area.area ?? "Not supplied"}</strong></span><span><small>Geometry</small><strong>{area.geometryType}</strong></span></div>
        {record ? <>
          <div className="ward-indicator-grid">
            <div><small>Modelled population · 2024</small><strong>{formatNumber(record.worldpop_population_estimate_people)}</strong></div>
            <div><small>NDVI mean · 16 Oct 2025</small><strong>{formatNumber(record.ndvi_oct_mean, 3)}</strong></div>
            <div><small>Tree cover · WorldCover 2021</small><strong>{formatPercent(record.worldcover_class_10_fraction)}</strong></div>
            <div><small>Built-up · WorldCover 2021</small><strong>{formatPercent(record.worldcover_class_50_fraction)}</strong></div>
          </div>
          <div className="ward-record-status">Source review: WorldPop {record.worldpop_status.replaceAll("_", " ")} · NDVI {record.ndvi_oct_status.replaceAll("_", " ")} · WorldCover {record.worldcover_status.replaceAll("_", " ")}</div>
        </> : <div className="ward-no-indicators"><ShieldCheck size={13}/> {integrated ? "No matching contextual record for this source ID" : integratedMessage}</div>}
      </article>;
    })}</div>
    {filtered.length === 0 && <div className="ward-empty">No planning areas match your search.</div>}
    <p className="map-indicator-caveat">These are provisional 2018 source planning areas, not confirmed census wards. Population values are modelled estimates. NDVI measures satellite-observed greenness, not shade or cooling. WorldCover class fractions describe mapped land cover, not verified ground conditions. All indicators require review.</p>
  </section>;
}
