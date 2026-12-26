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
type ScreeningRecord = {
  record_status?: string;
  population_estimate_people?: number | null;
  lst_mean_celsius?: number | null;
  population_weighted_lst_celsius?: number | null;
  population_support_fraction?: number | null;
  [key: string]: unknown;
};
type ScreeningPayload = {
  record_type: "planning_area_analytical_screening_dataset";
  geographic_unit: "planning_area";
  ward_equivalence_confirmed: false;
  overall_status: "ready_for_review" | "review_required" | "hold";
  area_count: number;
  area_id_field: string;
  records: ScreeningRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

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

function formatTemperature(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${formatNumber(value, 1)} °C`
    : "Not available";
}

export default function WardProfiles() {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [screening, setScreening] = useState<ScreeningPayload | null>(null);
  const [screeningMessage, setScreeningMessage] = useState("Checking for a compiled analytical screening report…");
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    setFailed(false);
    setBoundary(null);
    setScreening(null);
    setScreeningMessage("Loading area statistics…");
    fetch(`${API_BASE}/api/v1/boundary`)
      .then(response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<BoundaryPayload>;
      })
      .then(payload => { if (active) setBoundary(payload); })
      .catch(() => { if (active) setFailed(true); });
    fetch(`${API_BASE}/api/v1/analytical-screening`)
      .then(response => {
        if (response.status === 503 || response.status === 404) {
          if (active) setScreeningMessage("No compiled analytical screening report is published.");
          return null;
        }
        if (response.status === 409) {
          if (active) setScreeningMessage("The published report uses a different boundary version and has been withheld.");
          return null;
        }
        if (response.status === 422) {
          if (active) setScreeningMessage("The published screening report failed API validation and has been withheld.");
          return null;
        }
        if (!response.ok) throw new Error("Analytical screening request failed");
        return response.json() as Promise<ScreeningPayload>;
      })
      .then(payload => {
        if (active && payload) setScreening(payload);
      })
      .catch(() => { if (active) setScreeningMessage("Analytical screening service is unavailable."); });
    return () => { active = false; };
  }, [retryKey]);

  const wards = useMemo(() => {
    if (!boundary?.geojson) return [];
    return boundary.geojson.features.map((feature, index) => {
      const sourceId = sourceValue(feature.properties, "ID_");
      const areaId = sourceValue(
        feature.properties,
        screening?.area_id_field ?? "ID_",
      ) ?? sourceId;
      return {
        index,
        name: sourceValue(feature.properties, "TA_NAME") ?? sourceValue(feature.properties, "NAME1_"),
        sourceId,
        areaId,
        area: sourceValue(feature.properties, "AREA"),
        geometryType: feature.geometry.type,
      };
    });
  }, [boundary, screening]);

  const recordsByArea = useMemo(() => {
    const records = new globalThis.Map<string, ScreeningRecord>();
    for (const record of screening?.records ?? []) {
      const identifier = record[screening?.area_id_field ?? ""];
      if (typeof identifier === "string") records.set(identifier, record);
    }
    return records;
  }, [screening]);

  const filtered = wards.filter(ward => {
    const text = `${ward.name ?? ""} ${ward.sourceId ?? ""}`.toLowerCase();
    return text.includes(query.trim().toLowerCase());
  });

  if (failed) return <section className="panel ward-state" role="alert"><AlertCircle size={20}/><h2>Area profiles could not load</h2><p>The spatial service did not return the Blantyre boundary.</p><button type="button" className="button button--secondary" onClick={() => setRetryKey(value => value + 1)}>Retry area profiles</button></section>;
  if (!boundary) return <section className="panel ward-state" role="status" aria-live="polite">Loading validated ward boundary…</section>;
  if (boundary.status !== "available" || !boundary.geojson) return <section className="panel ward-state" role="status"><MapIcon size={22}/><h2>Area geometry is not ready</h2><p>{boundary.validation_note}</p><span className="ward-authority-note">{boundary.authority_note}</span><button type="button" className="button button--secondary" onClick={() => setRetryKey(value => value + 1)}>Retry area profiles</button></section>;

  return <section className="panel ward-workspace" aria-busy={!boundary}>
    <div className="ward-workspace-heading"><div><h2>Source-area inventory</h2><p>Browse source geography, area attributes and available analytical records.</p></div><span className="ward-count"><MapIcon size={14}/>{wards.length} source features</span></div>
    <div className={screening ? "ward-analytics-note ward-analytics-note--available" : "ward-analytics-note"} role="status" aria-live="polite">
      <ShieldCheck size={15}/>
      <span>{screening
        ? `Analytical screening report loaded · ${screening.area_count} areas · ${screening.overall_status.replaceAll("_", " ")}`
        : screeningMessage}
      </span>
    </div>
    <div className="ward-toolbar" aria-live="polite"><label className="ward-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search source-area name or ID" aria-label="Search source areas"/></label><span>{filtered.length} shown</span></div>
    <div className="ward-grid" aria-label="Source-area records">{filtered.map(ward => {
      const record = ward.areaId ? recordsByArea.get(ward.areaId) : undefined;
      return <article className="ward-card" key={ward.sourceId ?? ward.index}>
        <div className="ward-card-top"><span className="ward-number">{String(ward.index + 1).padStart(2, "0")}</span><span className="ward-source-id">{ward.sourceId ? `Source ID ${ward.sourceId}` : "Source ID unavailable"}</span></div>
        <h3>{ward.name ?? `Unnamed source feature ${ward.index + 1}`}</h3>
        <div className="ward-attributes"><span><small>Source area field</small><strong>{ward.area ?? "Not supplied"}</strong></span><span><small>Geometry</small><strong>{ward.geometryType}</strong></span></div>
        {record ? <>
          <div className="ward-indicator-grid">
            <div><small>Modelled population</small><strong>{formatNumber(record.population_estimate_people)}</strong></div>
            <div><small>Mean surface temperature</small><strong>{formatTemperature(record.lst_mean_celsius)}</strong></div>
            <div><small>Population-weighted LST</small><strong>{formatTemperature(record.population_weighted_lst_celsius)}</strong></div>
            <div><small>Population support</small><strong>{typeof record.population_support_fraction === "number" ? `${formatNumber(record.population_support_fraction * 100, 1)}%` : "Not available"}</strong></div>
          </div>
          <div className="ward-record-status">Record status: {record.record_status?.replaceAll("_", " ") ?? "Not supplied"}</div>
        </> : <div className="ward-no-indicators"><ShieldCheck size={13}/> {screening ? "No matching analytical record for this source ID" : "Analytical statistics are not available for this area"}</div>}
      </article>;
    })}</div>
    {filtered.length === 0 && <div className="ward-empty">No ward names match your search.</div>}
    <div className="ward-authority-note">{boundary.authority_note} {boundary.validation_note} {screening?.limitations.join(" ")}</div>
  </section>;
}
