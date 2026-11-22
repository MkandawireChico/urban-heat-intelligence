import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Map, Search, ShieldCheck } from "lucide-react";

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

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function sourceValue(properties: Record<string, unknown> | null, key: string): string | null {
  const value = properties?.[key];
  return typeof value === "string" || typeof value === "number" ? String(value) : null;
}

export default function WardProfiles() {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/boundary`)
      .then(response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<BoundaryPayload>;
      })
      .then(payload => { if (active) setBoundary(payload); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);

  const wards = useMemo(() => {
    if (!boundary?.geojson) return [];
    return boundary.geojson.features.map((feature, index) => ({
      index,
      name: sourceValue(feature.properties, "TA_NAME") ?? sourceValue(feature.properties, "NAME1_"),
      sourceId: sourceValue(feature.properties, "ID_"),
      area: sourceValue(feature.properties, "AREA"),
      geometryType: feature.geometry.type,
    }));
  }, [boundary]);

  const filtered = wards.filter(ward => {
    const text = `${ward.name ?? ""} ${ward.sourceId ?? ""}`.toLowerCase();
    return text.includes(query.trim().toLowerCase());
  });

  if (failed) return <section className="panel ward-state"><AlertCircle size={20}/><h2>Spatial service unavailable</h2><p>Ward records were not loaded. No ward indicators are inferred.</p></section>;
  if (!boundary) return <section className="panel ward-state">Loading validated ward boundary…</section>;
  if (boundary.status !== "available" || !boundary.geojson) return <section className="panel ward-state"><Map size={22}/><h2>Ward geometry is not ready</h2><p>{boundary.validation_note}</p><span className="ward-authority-note">{boundary.authority_note}</span></section>;

  return <section className="panel ward-workspace">
    <div className="ward-workspace-heading"><div><h2>Ward inventory</h2><p>Source attributes from the provisional boundary. No population or heat indicators are attached yet.</p></div><span className="ward-count"><Map size={14}/>{wards.length} source features</span></div>
    <div className="ward-toolbar"><label className="ward-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search ward name or source ID" aria-label="Search wards"/></label><span>{filtered.length} shown</span></div>
    <div className="ward-grid">{filtered.map(ward => <article className="ward-card" key={ward.sourceId ?? ward.index}>
      <div className="ward-card-top"><span className="ward-number">{String(ward.index + 1).padStart(2, "0")}</span><span className="ward-source-id">{ward.sourceId ? `Source ID ${ward.sourceId}` : "Source ID unavailable"}</span></div>
      <h3>{ward.name ?? `Unnamed source feature ${ward.index + 1}`}</h3>
      <div className="ward-attributes"><span><small>Source area field</small><strong>{ward.area ?? "Not supplied"}</strong></span><span><small>Geometry</small><strong>{ward.geometryType}</strong></span></div>
      <div className="ward-no-indicators"><ShieldCheck size={13}/> Heat and population indicators not yet connected</div>
    </article>)}</div>
    {filtered.length === 0 && <div className="ward-empty">No ward names match your search.</div>}
    <div className="ward-authority-note">{boundary.authority_note} {boundary.validation_note}</div>
  </section>;
}
