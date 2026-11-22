import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Globe2, Info, Layers3, Map } from "lucide-react";

type Position = [number, number];
type PolygonGeometry = { type: "Polygon"; coordinates: Position[][] };
type MultiPolygonGeometry = { type: "MultiPolygon"; coordinates: Position[][][] };
type BoundaryGeometry = PolygonGeometry | MultiPolygonGeometry;
type Feature = { type: "Feature"; properties: Record<string, unknown> | null; geometry: BoundaryGeometry };
type FeatureCollection = { type: "FeatureCollection"; features: Feature[] };
type BoundaryPayload = {
  status: "missing" | "available" | "invalid";
  name: string;
  source_name: string;
  source_url: string;
  licence: string;
  authority_note: string;
  validation_note: string;
  feature_count: number | null;
  bounds_wgs84: [number, number, number, number] | null;
  geojson: FeatureCollection | null;
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const WIDTH = 720;
const HEIGHT = 390;
const PADDING = 34;

function ringsForFeature(geometry: BoundaryGeometry): Position[][] {
  return geometry.type === "Polygon"
    ? geometry.coordinates
    : geometry.coordinates.flat();
}

function project(position: Position, bounds: [number, number, number, number]): [number, number] {
  const [minX, minY, maxX, maxY] = bounds;
  const usableWidth = WIDTH - PADDING * 2;
  const usableHeight = HEIGHT - PADDING * 2;
  const spanX = Math.max(maxX - minX, 0.000001);
  const spanY = Math.max(maxY - minY, 0.000001);
  const scale = Math.min(usableWidth / spanX, usableHeight / spanY);
  const drawnWidth = spanX * scale;
  const drawnHeight = spanY * scale;
  const offsetX = (WIDTH - drawnWidth) / 2;
  const offsetY = (HEIGHT - drawnHeight) / 2;
  return [
    offsetX + (position[0] - minX) * scale,
    HEIGHT - offsetY - (position[1] - minY) * scale,
  ];
}

function geometryPath(geometry: BoundaryGeometry, bounds: [number, number, number, number]): string {
  return ringsForFeature(geometry).map(ring => {
    return ring.map((position, index) => {
      const [x, y] = project(position, bounds);
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    }).join(" ") + " Z";
  }).join(" ");
}

export default function BoundaryMap() {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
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

  const paths = useMemo(() => {
    if (!boundary?.geojson || !boundary.bounds_wgs84) return [];
    return boundary.geojson.features.map(feature => geometryPath(feature.geometry, boundary.bounds_wgs84!));
  }, [boundary]);

  const available = boundary?.status === "available" && paths.length > 0;
  return <div className="map-panel">
    <div className="map-toolbar">
      <div className="map-toolbar-title"><Globe2 size={16}/><span>Blantyre spatial overview</span>
        <span className={available ? "status status--provisional" : "status status--pending"}>
          <span className="status-dot"/>{available ? "Provisional boundary" : "Geometry unavailable"}
        </span>
      </div>
      <button className="icon-button" aria-label="Map layer information" title="Boundary layer only" disabled><Layers3 size={17}/></button>
    </div>
    {available ? <div className="boundary-map-canvas" role="img" aria-label="Provisional Blantyre ward boundary polygons">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="xMidYMid meet">
        <defs><pattern id="boundary-grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M 36 0 L 0 0 0 36" fill="none" stroke="#e9eef5" strokeWidth="1"/></pattern></defs>
        <rect width={WIDTH} height={HEIGHT} fill="url(#boundary-grid)"/>
        {paths.map((path, index) => <path key={index} d={path} fill="#dceafb" fillOpacity=".8" stroke="#3977b9" strokeWidth="1.35" vectorEffect="non-scaling-stroke" fillRule="evenodd"/>)}
      </svg>
      <div className="boundary-map-legend"><span/><div><strong>Ward boundaries</strong><small>{boundary.feature_count} features · provisional source</small></div></div>
    </div> : <div className="map-empty">
      <div className="map-grid"/>
      <div className="map-empty-content">
        <div className="map-empty-icon"><Map size={24}/></div>
        <h3>{failed ? "Spatial service unavailable" : boundary?.status === "invalid" ? "Boundary validation failed" : "Spatial data is not connected yet"}</h3>
        <p>{failed ? "The API did not return boundary metadata. No geometry is displayed." : boundary?.validation_note ?? "Checking for a locally configured and validated boundary file."}</p>
        {boundary && <p className="boundary-source-note">Source: {boundary.source_name} · {boundary.licence}</p>}
        {boundary?.status === "invalid" && <div className="boundary-warning"><AlertCircle size={14}/> The boundary file must pass structural validation before rendering.</div>}
      </div>
    </div>}
    <div className="map-footer">
      <span><Info size={13}/>{available ? boundary.authority_note : "No spatial geometry is currently rendered."}</span>
      <span>{available ? <a href={boundary.source_url} target="_blank" rel="noreferrer">Source record</a> : "Blantyre, Malawi"}</span>
    </div>
  </div>;
}
