import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, MapPinned, Search } from "lucide-react";

type OSMRecord = {
  [key: string]: unknown;
  record_status: "review_required";
  mapped_building_count?: number;
  mapped_building_footprint_percent?: number | null;
  mapped_road_length_km_per_km2?: number | null;
  mapped_amenity_count?: number;
  osm_completeness_status: "unknown_volunteered_geographic_information";
};
type OSMPayload = {
  record_type: "planning_area_osm_context_indicators";
  geographic_unit: "planning_area";
  area_id_field: string;
  area_count: number;
  overall_status: "review_required";
  provenance: Record<string, unknown>;
  records: OSMRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validatePayload(value: unknown): OSMPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("OSM indicator service returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "planning_area_osm_context_indicators" ||
    payload.geographic_unit !== "planning_area" ||
    payload.overall_status !== "review_required" ||
    typeof payload.area_id_field !== "string" ||
    !Number.isInteger(payload.area_count) || (payload.area_count as number) < 1 ||
    !Array.isArray(payload.records) || payload.records.length !== payload.area_count ||
    !Array.isArray(payload.limitations) ||
    typeof payload.provenance !== "object" || payload.provenance === null
  ) throw new Error("OSM indicator metadata or record count failed validation.");

  const provenance = payload.provenance as Record<string, unknown>;
  const hashes = [
    "osm_geojson_sha256", "osm_metadata_sha256", "planning_areas_sha256",
    "planning_areas_metadata_sha256", "osm_study_boundary_sha256",
  ];
  if (hashes.some(key => typeof provenance[key] !== "string" ||
    !/^[a-f0-9]{64}$/.test(provenance[key] as string))) {
    throw new Error("OSM indicator source checksums failed validation.");
  }
  if (
    provenance.osm_attribution !== "© OpenStreetMap contributors" ||
    provenance.osm_licence !== "Open Database License (ODbL)"
  ) throw new Error("OSM attribution or licence metadata is missing.");

  const ids = payload.records.map((record, index) => {
    if (typeof record !== "object" || record === null || Array.isArray(record)) {
      throw new Error(`OSM indicator record ${index + 1} is invalid.`);
    }
    const row = record as Record<string, unknown>;
    const id = row[payload.area_id_field as string];
    if (
      typeof id !== "string" || !id.trim() ||
      row.record_status !== "review_required" ||
      row.osm_completeness_status !== "unknown_volunteered_geographic_information"
    ) throw new Error(`OSM indicator record ${index + 1} failed review-state validation.`);
    const countFields = ["mapped_building_count", "mapped_amenity_count"];
    for (const key of countFields) {
      const count = row[key];
      if (count !== undefined && (typeof count !== "number" || !Number.isSafeInteger(count) || count < 0)) {
        throw new Error(`OSM indicator record ${index + 1} has an invalid ${key}.`);
      }
    }
    const measureFields = ["mapped_building_footprint_percent", "mapped_road_length_km_per_km2"];
    for (const key of measureFields) {
      const measure = row[key];
      if (measure !== undefined && measure !== null &&
        (typeof measure !== "number" || !Number.isFinite(measure) || measure < 0 ||
          (key === "mapped_building_footprint_percent" && measure > 100))) {
        throw new Error(`OSM indicator record ${index + 1} has an invalid ${key}.`);
      }
    }
    return id;
  });
  if (new Set(ids).size !== ids.length) {
    throw new Error("OSM indicator report contains duplicate planning-area identifiers.");
  }
  return payload as unknown as OSMPayload;
}

function numeric(value: unknown, digits = 1): string {
  return typeof value === "number" && Number.isFinite(value)
    ? new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(value)
    : "Not available";
}

export default function OSMContextIndicators() {
  const [payload, setPayload] = useState<OSMPayload | null>(null);
  const [message, setMessage] = useState("Loading separately published OSM context indicators…");
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setPayload(null);
    setMessage("Loading separately published OSM context indicators…");
    fetch(`${API_BASE}/api/v1/osm-area-indicators`)
      .then(async response => {
        if (!response.ok) {
          const detail = response.status === 503
            ? "No OSM indicator report has been published."
            : response.status === 409
              ? "OSM indicators use a different study-boundary version and have been withheld."
              : response.status === 422
                ? "The OSM indicator report failed provenance or structure checks."
                : "The OSM indicator service is unavailable.";
          throw new Error(detail);
        }
        return response.json();
      })
      .then(data => { if (active) setPayload(validatePayload(data)); })
      .catch(error => {
        if (active) setMessage(error instanceof Error ? error.message : "OSM indicator service unavailable.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [retry]);

  const filtered = useMemo(() => {
    if (!payload) return [];
    const term = query.trim().toLowerCase();
    return payload.records
      .map(record => ({ record, id: String(record[payload.area_id_field]) }))
      .filter(item => item.id.toLowerCase().includes(term))
      .sort((a, b) => a.id.localeCompare(b.id));
  }, [payload, query]);

  return <section className="panel spatial-screening-workbench osm-context-workbench" aria-busy={loading}>
    <div className="spatial-screening-heading">
      <div>
        <h2><MapPinned size={18}/> OpenStreetMap context indicators</h2>
        <p>Review mapped buildings, roads, amenities and land-use tags. OpenStreetMap coverage is incomplete, so mapped features are contextual evidence, not a complete inventory.</p>
      </div>
      {payload && <a className="spatial-screening-export" href={`${API_BASE}/api/v1/osm-area-indicators.csv`}><Download size={14}/> Export CSV</a>}
    </div>
    {!payload ? <div className="spatial-screening-state" role={loading ? "status" : "alert"} aria-live="polite">
      {loading ? <span className="loading-dot" aria-hidden="true"/> : <AlertCircle size={18}/>}
      <p>{message}</p>
      {!loading && <button type="button" className="button button--secondary" onClick={() => setRetry(value => value + 1)}>Retry OSM report loading</button>}
    </div> : <>
      <div className="spatial-screening-status"><AlertCircle size={15}/><span>{payload.area_count} planning areas · review required · OSM completeness unknown</span></div>
      <div className="spatial-screening-summary osm-context-summary">
        <div><small>Areas in report</small><strong>{payload.area_count}</strong></div>
        <div><small>Areas with mapped buildings</small><strong>{payload.records.filter(row => (row.mapped_building_count ?? 0) > 0).length}</strong></div>
        <div><small>Areas with mapped amenities</small><strong>{payload.records.filter(row => (row.mapped_amenity_count ?? 0) > 0).length}</strong></div>
      </div>
      <label className="spatial-screening-search">
        <Search size={15}/>
        <input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by planning-area ID" aria-label="Filter OpenStreetMap planning areas"/>
      </label>
      <div className="spatial-screening-table-wrap">
        <table className="spatial-screening-table">
          <thead><tr><th>Planning area</th><th>Mapped buildings</th><th>Mapped footprint</th><th>Mapped road km/km²</th><th>Mapped amenities</th><th>Review state</th></tr></thead>
          <tbody>{filtered.map(({record: row, id}) => <tr key={id}>
            <td>{String(row[payload.area_id_field])}</td>
            <td>{numeric(row.mapped_building_count, 0)}</td>
            <td>{row.mapped_building_footprint_percent == null ? "Not available" : `${numeric(row.mapped_building_footprint_percent)}%`}</td>
            <td>{numeric(row.mapped_road_length_km_per_km2, 2)}</td>
            <td>{numeric(row.mapped_amenity_count, 0)}</td>
            <td>Review required</td>
          </tr>)}</tbody>
        </table>
        {filtered.length === 0 && <p className="spatial-screening-empty">No planning-area identifiers match your filter.</p>}
      </div>
      <div className="spatial-screening-limitations">
        <strong>Interpretation limits</strong>
        <p>OSM coverage is incomplete and varies by place and feature type. Zero mapped features do not mean zero real-world features. Building, road and amenity counts do not measure occupancy, service quality, road condition or accessibility. These indicators do not measure heat exposure or health risk.</p>
        <p>{payload.limitations.join(" ")}</p>
        <p>© OpenStreetMap contributors · Open Database License (ODbL)</p>
      </div>
      <details className="spatial-screening-provenance">
        <summary>OSM source checksums and retrieval metadata</summary>
        <div className="spatial-provenance-hashes">
          {Object.entries(payload.provenance).map(([key, value]) => <div key={key}>
            <span>{key.replaceAll("_", " ")}</span><code>{String(value ?? "Not supplied")}</code>
          </div>)}
        </div>
      </details>
    </>}
  </section>;
}
