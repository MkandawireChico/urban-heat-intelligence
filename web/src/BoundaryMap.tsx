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
type ScreeningRecord = {
  [key: string]: unknown;
};
type ScreeningPayload = {
  area_id_field: string;
  records: ScreeningRecord[];
  limitations: string[];
};

type OSMGeometry = { type: string; coordinates: unknown };
type OSMFeature = { type: "Feature"; properties: Record<string, unknown>; geometry: OSMGeometry };
type OSMPayload = {
  type: "FeatureCollection";
  status: "review_required";
  features: OSMFeature[];
  feature_count: number;
  provenance: { attribution: string; licence: string; osm_base_timestamp?: string | null };
  limitations: string[];
};
type OSMKind = "none" | "building" | "road" | "amenity";
type VegetationRecord = { [key: string]: unknown; ndvi_mean: number | null; status: "review_required" | "no_valid_ndvi_pixels" };
type VegetationPayload = {
  record_type: "sentinel2_planning_area_ndvi_summary";
  status: "review_required";
  area_id_field: string;
  area_count: number;
  records: VegetationRecord[];
  provenance: { scene_id?: string; acquired_at?: string; boundary_sha256: string };
  limitations: string[];
};
type LandCoverRecord = { [key: string]: unknown; class_fraction: Record<string, number | null>; status: "review_required" | "no_valid_land_cover_pixels" };
type LandCoverPayload = {
  record_type: "esa_worldcover_planning_area_summary";
  status: "review_required";
  area_id_field: string;
  area_count: number;
  reference_year: 2021;
  product_version: "v200";
  records: LandCoverRecord[];
  provenance: { boundary_sha256: string };
  class_legend: Record<string, string>;
  limitations: string[];
};
const OSM_LAYERS: { value: OSMKind; label: string }[] = [
  { value: "none", label: "No OSM overlay" },
  { value: "building", label: "Mapped building footprints" },
  { value: "road", label: "Mapped roads" },
  { value: "amenity", label: "Mapped amenities" },
];

function validCoordinate(value: unknown): value is Position {
  return Array.isArray(value) && value.length >= 2 &&
    typeof value[0] === "number" && Number.isFinite(value[0]) &&
    typeof value[1] === "number" && Number.isFinite(value[1]) &&
    value[0] >= -180 && value[0] <= 180 && value[1] >= -90 && value[1] <= 90;
}

function validateOSMPayload(value: unknown): OSMPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("OSM map response is invalid.");
  const payload = value as Record<string, unknown>;
  const provenance = payload.provenance as Record<string, unknown> | null;
  if (
    payload.record_type !== "openstreetmap_context_geometry" ||
    payload.status !== "review_required" ||
    payload.type !== "FeatureCollection" ||
    !Array.isArray(payload.features) ||
    payload.feature_count !== payload.features.length ||
    !provenance ||
    provenance.attribution !== "© OpenStreetMap contributors" ||
    provenance.licence !== "Open Database License (ODbL)"
  ) throw new Error("OSM map metadata or attribution failed validation.");
  for (const [index, item] of payload.features.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) throw new Error(`OSM feature ${index + 1} is invalid.`);
    const feature = item as Record<string, unknown>;
    if (feature.type !== "Feature" || typeof feature.properties !== "object" || feature.properties === null ||
      typeof feature.geometry !== "object" || feature.geometry === null) throw new Error(`OSM feature ${index + 1} lacks geometry or tags.`);
    const geometry = feature.geometry as Record<string, unknown>;
    if (!["Point", "LineString", "Polygon", "MultiPolygon"].includes(String(geometry.type))) throw new Error(`OSM feature ${index + 1} has unsupported geometry.`);
    const visit = (node: unknown): boolean => {
      if (validCoordinate(node)) return true;
      return Array.isArray(node) && node.length > 0 && node.every(visit);
    };
    if (!visit(geometry.coordinates)) throw new Error(`OSM feature ${index + 1} has invalid WGS84 coordinates.`);
  }
  return payload as unknown as OSMPayload;
}


function osmPath(feature: OSMFeature, bounds: [number, number, number, number]): string {
  const geometry = feature.geometry;
  if (geometry.type === "Point") return "";
  if (geometry.type === "LineString") {
    const points = (geometry.coordinates as unknown[]).filter(validCoordinate);
    return points.map((point, index) => {
      const [x, y] = project(point, bounds);
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    }).join(" ");
  }
  const polygons = geometry.type === "Polygon"
    ? [geometry.coordinates]
    : geometry.coordinates as unknown[];
  return (polygons as unknown[][]).map(polygon =>
    (polygon as unknown[][]).map(ring => {
      const points = ring.filter(validCoordinate);
      return points.map((point, index) => {
        const [x, y] = project(point, bounds);
        return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
      }).join(" ") + " Z";
    }).join(" ")
  ).join(" ");
}

function osmMatches(feature: OSMFeature, kind: OSMKind): boolean {
  const tags = feature.properties.tags as Record<string, unknown> | undefined;
  if (!tags) return false;
  if (kind === "building") return typeof tags.building === "string";
  if (kind === "road") return typeof tags.highway === "string";
  if (kind === "amenity") return typeof tags.amenity === "string";
  return false;
}

type MetricKey =
  | "boundary"
  | "lst_mean_celsius"
  | "population_estimate_people"
  | "population_weighted_lst_celsius"
  | "ndvi_mean"
  | "landcover_10" | "landcover_20" | "landcover_30" | "landcover_40"
  | "landcover_50" | "landcover_60" | "landcover_70" | "landcover_80"
  | "landcover_90" | "landcover_95" | "landcover_100";

const METRICS: { value: MetricKey; label: string }[] = [
  { value: "boundary", label: "Boundary only" },
  { value: "lst_mean_celsius", label: "Mean surface temperature" },
  { value: "population_estimate_people", label: "Modelled population" },
  { value: "population_weighted_lst_celsius", label: "Population-weighted LST" },
  { value: "ndvi_mean", label: "Sentinel-2 vegetation greenness (NDVI)" },
  { value: "landcover_10", label: "WorldCover · Tree cover (%)" },
  { value: "landcover_20", label: "WorldCover · Shrubland (%)" },
  { value: "landcover_30", label: "WorldCover · Grassland (%)" },
  { value: "landcover_40", label: "WorldCover · Cropland (%)" },
  { value: "landcover_50", label: "WorldCover · Built-up (%)" },
  { value: "landcover_60", label: "WorldCover · Bare or sparse vegetation (%)" },
  { value: "landcover_70", label: "WorldCover · Snow and ice (%)" },
  { value: "landcover_80", label: "WorldCover · Permanent water (%)" },
  { value: "landcover_90", label: "WorldCover · Herbaceous wetland (%)" },
  { value: "landcover_95", label: "WorldCover · Mangroves (%)" },
  { value: "landcover_100", label: "WorldCover · Moss and lichen (%)" },
];
const COLORS = ["#dbeafe", "#bfdbfe", "#93c5fd", "#60a5fa", "#2563eb"];
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const WIDTH = 720;
const HEIGHT = 390;
const PADDING = 34;

function isFinitePosition(value: unknown): value is Position {
  return Array.isArray(value) && value.length >= 2 &&
    typeof value[0] === "number" && Number.isFinite(value[0]) &&
    typeof value[1] === "number" && Number.isFinite(value[1]) &&
    value[0] >= -180 && value[0] <= 180 &&
    value[1] >= -90 && value[1] <= 90;
}

function validateRing(value: unknown): value is Position[] {
  if (!Array.isArray(value) || value.length < 4 || !value.every(isFinitePosition)) return false;
  const first = value[0];
  const last = value[value.length - 1];
  return first[0] === last[0] && first[1] === last[1];
}

function validateGeometry(value: unknown): value is BoundaryGeometry {
  if (typeof value !== "object" || value === null) return false;
  const geometry = value as Record<string, unknown>;
  if (geometry.type === "Polygon") {
    return Array.isArray(geometry.coordinates) && geometry.coordinates.length > 0 &&
      geometry.coordinates.every(validateRing);
  }
  if (geometry.type === "MultiPolygon") {
    return Array.isArray(geometry.coordinates) && geometry.coordinates.length > 0 &&
      geometry.coordinates.every(polygon =>
        Array.isArray(polygon) && polygon.length > 0 && polygon.every(validateRing)
      );
  }
  return false;
}

function validateBoundaryPayload(value: unknown): BoundaryPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Boundary API returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    !["missing", "available", "invalid"].includes(String(payload.status)) ||
    typeof payload.name !== "string" ||
    typeof payload.source_name !== "string" ||
    typeof payload.source_url !== "string" ||
    typeof payload.licence !== "string" ||
    typeof payload.authority_note !== "string" ||
    typeof payload.validation_note !== "string"
  ) throw new Error("Boundary metadata is incomplete or has an unknown status.");

  if (payload.status !== "available") {
    if (payload.geojson !== null && payload.geojson !== undefined) {
      throw new Error("Unavailable boundary metadata unexpectedly includes geometry.");
    }
    return payload as unknown as BoundaryPayload;
  }

  const geojson = payload.geojson as Record<string, unknown> | null;
  const bounds = payload.bounds_wgs84;
  if (
    !geojson || geojson.type !== "FeatureCollection" ||
    !Array.isArray(geojson.features) || geojson.features.length === 0 ||
    !Number.isInteger(payload.feature_count) ||
    payload.feature_count !== geojson.features.length ||
    !Array.isArray(bounds) || bounds.length !== 4 ||
    !bounds.every(item => typeof item === "number" && Number.isFinite(item)) ||
    bounds[0] < -180 || bounds[1] < -90 || bounds[2] > 180 || bounds[3] > 90 ||
    bounds[0] >= bounds[2] || bounds[1] >= bounds[3]
  ) throw new Error("Boundary geometry, feature count or WGS84 bounds failed validation.");

  const features = geojson.features as unknown[];
  for (const [index, item] of features.entries()) {
    if (typeof item !== "object" || item === null) {
      throw new Error(`Boundary feature ${index + 1} is invalid.`);
    }
    const feature = item as Record<string, unknown>;
    if (
      feature.type !== "Feature" ||
      (feature.properties !== null && (typeof feature.properties !== "object" || Array.isArray(feature.properties))) ||
      !validateGeometry(feature.geometry)
    ) throw new Error(`Boundary feature ${index + 1} has invalid GeoJSON geometry or properties.`);
  }
  return payload as unknown as BoundaryPayload;
}

function sourceValue(properties: Record<string, unknown> | null, key: string): string | null {
  const value = properties?.[key];
  return typeof value === "string" || typeof value === "number" ? String(value) : null;
}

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

function displayValue(value: number, metric: MetricKey): string {
  const formatted = new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(value);
  if (metric.startsWith("landcover_")) return `${formatted}%`;
  return metric === "lst_mean_celsius" || metric === "population_weighted_lst_celsius"
    ? `${formatted} °C`
    : formatted;
}

export default function BoundaryMap({ initialMetric = "boundary" }: { initialMetric?: MetricKey }) {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [screening, setScreening] = useState<ScreeningPayload | null>(null);
  const [osm, setOsm] = useState<OSMPayload | null>(null);
  const [vegetation, setVegetation] = useState<VegetationPayload | null>(null);
  const [vegetationMessage, setVegetationMessage] = useState("Sentinel-2 vegetation summary is not published.");
  const [landCover, setLandCover] = useState<LandCoverPayload | null>(null);
  const [landCoverMessage, setLandCoverMessage] = useState("ESA WorldCover summary is not published.");
  const [osmLayer, setOsmLayer] = useState<OSMKind>("none");
  const [osmMessage, setOsmMessage] = useState("OSM geometry is not published.");
  const [metric, setMetric] = useState<MetricKey>(initialMetric);
  const [failed, setFailed] = useState(false);
  const [screeningMessage, setScreeningMessage] = useState("Analytical indicator layers are not published.");
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    setFailed(false);
    setBoundary(null);
    setScreening(null);
    setVegetation(null);
    setLandCover(null);
    setScreeningMessage("Loading analytical indicator layers…");
    fetch(`${API_BASE}/api/v1/boundary`)
      .then(response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<unknown>;
      })
      .then(payload => { if (active) setBoundary(validateBoundaryPayload(payload)); })
      .catch(() => { if (active) setFailed(true); });
    fetch(`${API_BASE}/api/v1/vegetation-indicators`)
      .then(async response => {
        if (response.status === 503) {
          if (active) setVegetationMessage("No Sentinel-2 vegetation summary is published.");
          return null;
        }
        if (response.status === 409) {
          if (active) setVegetationMessage("Vegetation summary withheld because its boundary version is stale.");
          return null;
        }
        if (!response.ok) throw new Error("Sentinel-2 vegetation summary failed validation.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        if (!active || !value) return;
        if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Vegetation response is invalid.");
        const payload = value as Record<string, unknown>;
        if (
          payload.record_type !== "sentinel2_planning_area_ndvi_summary" ||
          payload.status !== "review_required" ||
          typeof payload.area_id_field !== "string" ||
          !Array.isArray(payload.records) ||
          payload.area_count !== payload.records.length ||
          typeof payload.provenance !== "object" || payload.provenance === null
        ) throw new Error("Vegetation summary metadata failed validation.");
        const ids = payload.records.map((row, index) => {
          if (typeof row !== "object" || row === null || Array.isArray(row)) throw new Error(`Vegetation record ${index + 1} is invalid.`);
          const record = row as Record<string, unknown>;
          const id = record[payload.area_id_field as string];
          if (typeof id !== "string" || !id.trim() ||
            !["review_required", "no_valid_ndvi_pixels"].includes(String(record.status)) ||
            (record.ndvi_mean !== null && (typeof record.ndvi_mean !== "number" || !Number.isFinite(record.ndvi_mean) || record.ndvi_mean < -1 || record.ndvi_mean > 1))) {
            throw new Error(`Vegetation record ${index + 1} failed validation.`);
          }
          return id;
        });
        if (new Set(ids).size !== ids.length) throw new Error("Vegetation report contains duplicate planning-area identifiers.");
        setVegetation(payload as unknown as VegetationPayload);
      })
      .catch(error => { if (active) setVegetationMessage(error instanceof Error ? error.message : "Vegetation summary unavailable."); });
    fetch(`${API_BASE}/api/v1/worldcover-indicators`)
      .then(async response => {
        if (response.status === 503) {
          if (active) setLandCoverMessage("No ESA WorldCover planning-area summary is published.");
          return null;
        }
        if (response.status === 409) {
          if (active) setLandCoverMessage("WorldCover summary withheld because its boundary version is stale.");
          return null;
        }
        if (!response.ok) throw new Error("ESA WorldCover summary failed provenance validation.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        if (!active || !value) return;
        if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("WorldCover response is invalid.");
        const payload = value as Record<string, unknown>;
        if (payload.record_type !== "esa_worldcover_planning_area_summary" ||
          payload.status !== "review_required" || payload.reference_year !== 2021 ||
          payload.product_version !== "v200" || typeof payload.area_id_field !== "string" ||
          !Array.isArray(payload.records) || payload.area_count !== payload.records.length ||
          typeof payload.class_legend !== "object" || payload.class_legend === null ||
          typeof payload.provenance !== "object" || payload.provenance === null) {
          throw new Error("WorldCover summary metadata failed validation.");
        }
        const ids = payload.records.map((row, index) => {
          if (typeof row !== "object" || row === null || Array.isArray(row)) throw new Error(`WorldCover record ${index + 1} is invalid.`);
          const record = row as Record<string, unknown>;
          const id = record[payload.area_id_field as string];
          const fractions = record.class_fraction as Record<string, unknown> | null;
          if (typeof id !== "string" || !id.trim() || !fractions ||
            !["review_required", "no_valid_land_cover_pixels"].includes(String(record.status)) ||
            Object.values(fractions).some(fraction => fraction !== null &&
              (typeof fraction !== "number" || !Number.isFinite(fraction) || fraction < 0 || fraction > 1))) {
            throw new Error(`WorldCover record ${index + 1} failed validation.`);
          }
          return id;
        });
        if (new Set(ids).size !== ids.length) throw new Error("WorldCover report contains duplicate planning-area identifiers.");
        setLandCover(payload as unknown as LandCoverPayload);
      })
      .catch(error => { if (active) setLandCoverMessage(error instanceof Error ? error.message : "WorldCover summary unavailable."); });
    fetch(`${API_BASE}/api/v1/osm-context-geometry`)
      .then(async response => {
        if (response.status === 503) {
          if (active) setOsmMessage("No acquired OSM geometry extract is published.");
          return null;
        }
        if (response.status === 409) {
          if (active) setOsmMessage("OSM geometry withheld because its boundary version is stale.");
          return null;
        }
        if (!response.ok) throw new Error("OSM geometry failed provenance validation.");
        return response.json() as Promise<unknown>;
      })
      .then(payload => { if (active && payload) setOsm(validateOSMPayload(payload)); })
      .catch(error => { if (active) setOsmMessage(error instanceof Error ? error.message : "OSM geometry unavailable."); });
        fetch(`${API_BASE}/api/v1/analytical-screening`)
      .then(async response => {
        if (response.status === 503 || response.status === 404) {
          if (active) setScreeningMessage("No compiled indicator report is published.");
          return null;
        }
        if (response.status === 409) {
          if (active) setScreeningMessage("Indicator report withheld because its boundary version is stale.");
          return null;
        }
        if (!response.ok) throw new Error("Analytical indicator report failed validation.");
        return response.json() as Promise<ScreeningPayload>;
      })
      .then(payload => {
        if (active && payload) {
          if (
            typeof payload.area_id_field !== "string" ||
            !payload.area_id_field.trim() ||
            !Array.isArray(payload.records) ||
            payload.records.some(record => typeof record[payload.area_id_field] !== "string") ||
            new Set(payload.records.map(record => String(record[payload.area_id_field]))).size !== payload.records.length
          ) throw new Error("Indicator report contains missing or duplicate area identifiers.");
          setScreening(payload);
        }
      })
      .catch(error => {
        if (active) setScreeningMessage(error instanceof Error ? error.message : "Indicator report unavailable.");
      });
    return () => { active = false; };
  }, [retryKey]);

  const recordsByArea = useMemo(() => {
    const records = new Map<string, ScreeningRecord>();
    for (const record of screening?.records ?? []) {
      const identifier = record[screening?.area_id_field ?? ""];
      if (typeof identifier === "string") records.set(identifier, record);
    }
    return records;
  }, [screening]);

  const features = useMemo(() => {
    if (!boundary?.geojson || !boundary.bounds_wgs84) return [];
    return boundary.geojson.features.map(feature => {
      const areaId = sourceValue(feature.properties, screening?.area_id_field ?? "ID_");
      const record = areaId ? recordsByArea.get(areaId) : undefined;
      const vegetationAreaIdField = vegetation?.area_id_field;
      const vegetationAreaId = vegetationAreaIdField ? sourceValue(feature.properties, vegetationAreaIdField) : null;
      const vegetationRecord = vegetationAreaId ? vegetation?.records.find(row => row[vegetationAreaIdField!] === vegetationAreaId) : undefined;
      const landCoverAreaIdField = landCover?.area_id_field;
      const landCoverAreaId = landCoverAreaIdField ? sourceValue(feature.properties, landCoverAreaIdField) : null;
      const landCoverRecord = landCoverAreaId ? landCover?.records.find(row => row[landCoverAreaIdField!] === landCoverAreaId) : undefined;
      const classCode = metric.startsWith("landcover_") ? metric.slice("landcover_".length) : null;
      const fraction = classCode ? landCoverRecord?.class_fraction?.[classCode] : null;
      const rawValue = metric === "boundary" ? null : metric === "ndvi_mean" ? vegetationRecord?.ndvi_mean : classCode ? (typeof fraction === "number" ? fraction * 100 : null) : record?.[metric];
      const value = typeof rawValue === "number" && Number.isFinite(rawValue)
        ? rawValue
        : null;
      return {
        path: geometryPath(feature.geometry, boundary.bounds_wgs84!),
        areaId,
        value,
        supportFraction: typeof landCoverRecord?.valid_pixel_fraction === "number" ? landCoverRecord.valid_pixel_fraction : null,
        name: sourceValue(feature.properties, "TA_NAME") ?? sourceValue(feature.properties, "NAME1_"),
      };
    });
  }, [boundary, metric, recordsByArea, screening, vegetation, landCover]);

  const validValues = features.flatMap(feature => feature.value === null ? [] : [feature.value]);
  const minimum = validValues.length ? Math.min(...validValues) : null;
  const maximum = validValues.length ? Math.max(...validValues) : null;
  const available = boundary?.status === "available" && features.length > 0;
  const isLandCoverMetric = metric.startsWith("landcover_");
  const metricSelected = metric !== "boundary" && (metric === "ndvi_mean" ? vegetation !== null : isLandCoverMetric ? landCover !== null : screening !== null);
  const metricActive = metricSelected && validValues.length > 0;

  function fillFor(value: number | null): string {
    if (metric === "boundary") return "#dceafb";
    if (value === null || minimum === null || maximum === null) return "#f1f5f9";
    const ratio = maximum === minimum ? 0.5 : (value - minimum) / (maximum - minimum);
    const index = Math.min(COLORS.length - 1, Math.floor(ratio * COLORS.length));
    return COLORS[index];
  }

  return <div className="map-panel">
    <div className="map-toolbar">
      <div className="map-toolbar-title"><Globe2 size={16}/><span>Blantyre spatial overview</span>
        <span className={available ? "status status--provisional" : "status status--pending"}>
          <span className="status-dot"/>{available ? "Provisional boundary" : "Geometry unavailable"}
        </span>
      </div>
      <label className="map-layer-select"><Layers3 size={14}/><select value={osmLayer} onChange={event => setOsmLayer(event.target.value as OSMKind)} aria-label="Select OpenStreetMap overlay layer">
        {OSM_LAYERS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select></label>
      {(screening || vegetation || landCover) && <label className="map-layer-select"><Layers3 size={14}/><select value={metric} onChange={event => setMetric(event.target.value as MetricKey)} aria-label="Select map indicator layer">
        {METRICS.filter(option => option.value === "boundary" || (option.value === "ndvi_mean" ? vegetation !== null : option.value.startsWith("landcover_") ? landCover !== null : screening !== null)).map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select></label>}
      <button type="button" className="map-layer-pending" title="Reload boundary, satellite, land-cover and analytical indicators" onClick={() => setRetryKey(current => current + 1)}><Layers3 size={14}/> Refresh layers</button>
    </div>
    {available ? <div className="boundary-map-canvas" role="img" aria-label={metricActive ? `Provisional Blantyre polygon map showing ${METRICS.find(item => item.value === metric)?.label}` : "Provisional Blantyre study-area polygon boundaries"}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="xMidYMid meet">
        <defs><pattern id="boundary-grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M 36 0 L 0 0 0 36" fill="none" stroke="#e9eef5" strokeWidth="1"/></pattern></defs>
        <rect width={WIDTH} height={HEIGHT} fill="url(#boundary-grid)"/>
        {features.map((feature, index) => <path key={feature.areaId ?? index} d={feature.path} fill={fillFor(feature.value)} fillOpacity=".88" stroke="#3977b9" strokeWidth="1.35" vectorEffect="non-scaling-stroke" fillRule="evenodd">
          <title>{feature.name ?? feature.areaId ?? `Source feature ${index + 1}`}: {feature.value === null ? "No valid indicator value" : displayValue(feature.value, metric)}{isLandCoverMetric ? ` · classified pixel support ${feature.supportFraction === null ? "unavailable" : `${(feature.supportFraction * 100).toFixed(1)}%`}` : ""}</title>
        </path>)}
        {osmLayer !== "none" && osm?.features.filter(feature => osmMatches(feature, osmLayer)).map((feature, index) => {
          const tags = feature.properties.tags as Record<string, unknown>;
          const geometry = feature.geometry;
          const title = String(tags.building ?? tags.highway ?? tags.amenity ?? "Mapped OSM feature");
          if (geometry.type === "Point") {
            const point = geometry.coordinates as Position;
            const [x, y] = project(point, boundary.bounds_wgs84!);
            return <circle key={String(feature.properties.osm_reference ?? index)} cx={x} cy={y} r="3.1" fill="#b45309" stroke="#fff" strokeWidth="1"><title>{title}</title></circle>;
          }
          return <path key={String(feature.properties.osm_reference ?? index)}
            d={osmPath(feature, boundary.bounds_wgs84!)}
            fill={osmLayer === "building" ? "#f59e0b" : "none"}
            fillOpacity=".55"
            stroke={osmLayer === "road" ? "#dc2626" : "#92400e"}
            strokeWidth={osmLayer === "road" ? "1.15" : ".75"}
            vectorEffect="non-scaling-stroke"><title>{title}</title></path>;
        })}
      </svg>
      <div className="boundary-map-legend">
        <span className={metricActive ? "boundary-map-gradient" : ""}/>
        <div><strong>{metricActive ? METRICS.find(item => item.value === metric)?.label : "Source polygons"}</strong>
          <small>{metricActive && minimum !== null && maximum !== null
            ? `${displayValue(minimum, metric)} to ${displayValue(maximum, metric)} · relative range`
            : `${boundary.feature_count} features · provisional source`}</small>
        </div>
        {metricActive && <span className="boundary-map-missing">Grey: no data</span>}
      </div>
    </div> : <div className="map-empty">
      <div className="map-grid"/>
      <div className="map-empty-content">
        <div className="map-empty-icon"><Map size={24}/></div>
        <h3>{failed ? "Spatial service unavailable" : boundary?.status === "invalid" ? "Boundary validation failed" : "Spatial data is not connected yet"}</h3>
        <p>{failed ? "The API did not return boundary metadata. No geometry is displayed." : boundary?.validation_note ?? "Checking for a locally configured and validated boundary file."}</p>
        {boundary && <p className="boundary-source-note">Source: {boundary.source_name} · {boundary.licence}</p>}
        {boundary?.status === "invalid" && <div className="boundary-warning"><AlertCircle size={14}/> The boundary file must pass structural validation before rendering.</div>}
        <button type="button" className="button button--secondary" onClick={() => setRetryKey(current => current + 1)}>Retry spatial services</button>
      </div>
    </div>}
    <div className="map-footer">
      <span><Info size={13}/>{available ? boundary.authority_note : "No spatial geometry is currently rendered."}</span>
      <span>{available ? <a href={boundary.source_url} target="_blank" rel="noreferrer">Source record</a> : "Blantyre, Malawi"}</span>
    </div>
    {osmLayer !== "none" && <p className="map-indicator-caveat">
      {osm ? `Showing ${osm.features.filter(feature => osmMatches(feature, osmLayer)).length} mapped ${osmLayer} features. OSM completeness is unknown; absence on this map does not mean absence on the ground. © OpenStreetMap contributors · ODbL.` : osmMessage}
    </p>}
    {metric === "ndvi_mean" && <p className="map-indicator-caveat">
      {vegetation ? `Sentinel-2 NDVI · scene ${vegetation.provenance.scene_id ?? "not identified"} · ${vegetation.provenance.acquired_at ?? "acquisition date unavailable"}. NDVI describes spectral vegetation greenness, not canopy cover, shade or cooling.` : vegetationMessage}
    </p>}
    {vegetation && <p className="map-indicator-caveat"><a href={`${API_BASE}/api/v1/vegetation-indicators.csv`}>Download Sentinel-2 NDVI planning-area statistics (CSV)</a></p>}
    {isLandCoverMetric && <p className="map-indicator-caveat">
      {landCover ? `ESA WorldCover ${landCover.reference_year} ${landCover.product_version}. Map values show class share of valid classified area, not current field conditions. Polygon tooltips also show the share of polygon pixels with a valid class. Global validation does not establish local Blantyre accuracy.` : landCoverMessage}
    </p>}
    {landCover && <p className="map-indicator-caveat"><a href={`${API_BASE}/api/v1/worldcover-indicators.csv`}>Download all planning-area class proportions (CSV)</a></p>}
    {metricSelected && <p className="map-indicator-caveat">Relative colour scale only. Values are descriptive screening indicators, not heat-risk classes or priority rankings.</p>}
  </div>;
}
