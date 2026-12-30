import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Globe2, Info, Layers3, Map as MapIcon } from "lucide-react";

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
type IntegratedPayload = {
  record_type: "blantyre_planning_area_integrated_dataset";
  area_count: number;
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
type OSMKind = "none" | "road" | "amenity";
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
  { value: "road", label: "Mapped roads (simplified)" },
  { value: "amenity", label: "Mapped amenities and health facilities" },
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
    if (!["Point", "LineString", "MultiLineString", "Polygon", "MultiPolygon"].includes(String(geometry.type))) throw new Error(`OSM feature ${index + 1} has unsupported geometry.`);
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
  if (geometry.type === "LineString" || geometry.type === "MultiLineString") {
    const lines = geometry.type === "LineString"
      ? [geometry.coordinates as unknown[]]
      : geometry.coordinates as unknown[][];
    return lines.map(line => line.filter(validCoordinate).map((point, index) => {
      const [x, y] = project(point, bounds);
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    }).join(" ")).join(" ");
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
  if (kind === "road") return typeof tags.highway === "string";
  if (kind === "amenity") return typeof tags.amenity === "string" || typeof tags.healthcare === "string";
  return false;
}

type MetricKey =
  | "boundary"
  | "lst_mean_celsius"
  | "population_estimate_people"
  | "population_weighted_lst_celsius"
  | "population_density_people_per_km2"
  | "worldpop_valid_fraction"
  | "osm_mapped_building_footprint_fraction"
  | "osm_mapped_road_length_km_per_km2"
  | "osm_mapped_building_count_per_km2"
  | "osm_mapped_amenity_count_per_km2"
  | "ndvi_mean"
  | "landcover_10" | "landcover_20" | "landcover_30" | "landcover_40"
  | "landcover_50" | "landcover_60" | "landcover_70" | "landcover_80"
  | "landcover_90" | "landcover_95" | "landcover_100";

const METRICS: { value: MetricKey; label: string }[] = [
  { value: "boundary", label: "Boundary only" },
  { value: "lst_mean_celsius", label: "Mean surface temperature" },
  { value: "population_estimate_people", label: "Modelled population" },
  { value: "population_weighted_lst_celsius", label: "Population-weighted LST" },
  { value: "population_density_people_per_km2", label: "WorldPop population density" },
  { value: "worldpop_valid_fraction", label: "WorldPop valid pixel coverage (%)" },
  { value: "osm_mapped_building_footprint_fraction", label: "OSM mapped building footprint (%)" },
  { value: "osm_mapped_building_count_per_km2", label: "OSM mapped buildings per km²" },
  { value: "osm_mapped_road_length_km_per_km2", label: "OSM mapped road length (km/km²)" },
  { value: "osm_mapped_amenity_count_per_km2", label: "OSM mapped amenities per km²" },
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
const INTEGRATED_METRIC_FIELDS: Partial<Record<MetricKey, string>> = {
  population_estimate_people: "worldpop_population_estimate_people",
  population_density_people_per_km2: "worldpop_population_density_people_per_km2",
  worldpop_valid_fraction: "worldpop_valid_fraction",
  osm_mapped_building_footprint_fraction: "osm_mapped_building_footprint_fraction",
  osm_mapped_road_length_km_per_km2: "osm_mapped_road_length_km_per_km2",
  osm_mapped_building_count_per_km2: "osm_mapped_building_count_per_km2",
  osm_mapped_amenity_count_per_km2: "osm_mapped_amenity_count_per_km2",
};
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
  if (metric.startsWith("landcover_") || metric.endsWith("_fraction")) {
    const fraction = metric.endsWith("_fraction") ? value * 100 : value;
    return `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(fraction)}%`;
  }
  if (metric === "population_density_people_per_km2") return `${formatted} people/km²`;
  if (metric === "osm_mapped_road_length_km_per_km2") return `${formatted} km/km²`;
  if (metric.endsWith("_per_km2")) return `${formatted} per km²`;
  return metric === "lst_mean_celsius" || metric === "population_weighted_lst_celsius"
    ? `${formatted} °C`
    : formatted;
}

export default function BoundaryMap({ initialMetric = "boundary" }: { initialMetric?: MetricKey }) {
  const [boundary, setBoundary] = useState<BoundaryPayload | null>(null);
  const [screening, setScreening] = useState<ScreeningPayload | null>(null);
  const [integrated, setIntegrated] = useState<IntegratedPayload | null>(null);
  const [osm, setOsm] = useState<OSMPayload | null>(null);
  const [vegetation, setVegetation] = useState<VegetationPayload | null>(null);
  const [, setVegetationMessage] = useState("Sentinel-2 vegetation summary is not published.");
  const [landCover, setLandCover] = useState<LandCoverPayload | null>(null);
  const [, setLandCoverMessage] = useState("ESA WorldCover summary is not published.");
  const [osmLayer, setOsmLayer] = useState<OSMKind>("none");
  const [osmMessage, setOsmMessage] = useState("Checking optional OpenStreetMap map geometry…");
  const [metric, setMetric] = useState<MetricKey>(initialMetric);
  const [failed, setFailed] = useState(false);
  const [boundaryLoading, setBoundaryLoading] = useState(true);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setFailed(false);
    setBoundaryLoading(true);
    setBoundary(null);
    setScreening(null);
    setIntegrated(null);
    setVegetation(null);
    setLandCover(null);
    setOsm(null);
    setOsmMessage("Checking optional OpenStreetMap map geometry…");
    fetch(`${API_BASE}/api/v1/boundary` , { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Boundary request failed");
        return response.json() as Promise<unknown>;
      })
      .then(payload => { if (active) setBoundary(validateBoundaryPayload(payload)); })
      .catch(() => { if (active) setFailed(true); })
      .finally(() => { if (active) setBoundaryLoading(false); });
    fetch(`${API_BASE}/api/v1/integrated-dataset` , { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("Integrated indicator dataset is unavailable.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        if (!active || typeof value !== "object" || value === null || Array.isArray(value)) return;
        const payload = value as Record<string, unknown>;
        if (payload.record_type !== "blantyre_planning_area_integrated_dataset" ||
          typeof payload.area_id_field !== "string" || payload.area_id_field !== "ID_" ||
          !Array.isArray(payload.records) || payload.area_count !== payload.records.length) {
          throw new Error("Integrated indicator dataset failed validation.");
        }
        const ids = payload.records.map((row, index) => {
          if (typeof row !== "object" || row === null || Array.isArray(row)) {
            throw new Error(`Integrated indicator record ${index + 1} is invalid.`);
          }
          const id = (row as Record<string, unknown>).ID_;
          if (typeof id !== "string" || !id.trim()) {
            throw new Error(`Integrated indicator record ${index + 1} has no planning-area ID.`);
          }
          return id;
        });
        if (new Set(ids).size !== ids.length) throw new Error("Integrated indicator dataset has duplicate area IDs.");
        setIntegrated(payload as unknown as IntegratedPayload);
      })
      .catch(() => { if (active) setIntegrated(null); });
    fetch(`${API_BASE}/api/v1/vegetation-indicators` , { signal: controller.signal })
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
      .catch(() => { if (active) setVegetationMessage("Vegetation data could not be loaded. Refresh to try again."); });
    fetch(`${API_BASE}/api/v1/worldcover-indicators` , { signal: controller.signal })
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
      .catch(() => { if (active) setLandCoverMessage("Land-cover data could not be loaded. Refresh to try again."); });
        fetch(`${API_BASE}/api/v1/analytical-screening` , { signal: controller.signal })
      .then(async response => {
        if (response.status === 503 || response.status === 404) {
          return null;
        }
        if (response.status === 409) {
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
      .catch(() => {});
    return () => { active = false; controller.abort(); };
  }, [retryKey]);

  useEffect(() => {
    if (osmLayer === "none") {
      setOsm(null);
      setOsmMessage("Choose an OpenStreetMap layer to load optional mapped features.");
      return;
    }
    let active = true;
    const controller = new AbortController();
    setOsm(null);
    setOsmMessage("Loading the selected OpenStreetMap overlay…");
    fetch(`${API_BASE}/api/v1/osm-context-geometry`, { signal: controller.signal })
      .then(async response => {
        if (response.status === 503) {
          const unavailable = await response.json().catch(() => null) as { detail?: unknown } | null;
          const detail = typeof unavailable?.detail === "string" ? unavailable.detail : "";
          const message = detail.includes("memory-safe payload limit")
            ? "The simplified OSM roads and amenities layer exceeds the safe payload limit on this service. Area-level OSM indicators remain available."
            : "No acquired OSM geometry extract is published.";
          if (active) setOsmMessage(message);
          return null;
        }
        if (response.status === 409) {
          if (active) setOsmMessage("OSM geometry withheld because its boundary version is stale.");
          return null;
        }
        if (!response.ok) throw new Error("OSM geometry failed provenance validation.");
        return response.json() as Promise<unknown>;
      })
      .then(payload => {
        if (active && payload) {
          const validated = validateOSMPayload(payload);
          setOsm(validated);
          setOsmMessage(`${validated.feature_count} OpenStreetMap geometry features loaded · review required`);
        }
      })
      .catch(() => {
        if (active) setOsmMessage("Map overlay data could not be loaded. Other indicators remain available.");
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [osmLayer, retryKey]);

  useEffect(() => {
    if (metric === "lst_mean_celsius" && screening === null && vegetation !== null) {
      setMetric("ndvi_mean");
    }
  }, [metric, screening, vegetation]);

  const recordsByArea = useMemo(() => {
    const records = new globalThis.Map<string, ScreeningRecord>();
    for (const record of integrated?.records ?? []) {
      const identifier = record[integrated?.area_id_field ?? "ID_"];
      if (typeof identifier === "string") records.set(identifier, record);
    }
    for (const record of screening?.records ?? []) {
      const identifier = record[screening?.area_id_field ?? ""];
      if (typeof identifier === "string") records.set(identifier, { ...records.get(identifier), ...record });
    }
    return records;
  }, [integrated, screening]);

  const features = useMemo(() => {
    if (!boundary?.geojson || !boundary.bounds_wgs84) return [];
    return boundary.geojson.features.map(feature => {
      const areaId = sourceValue(feature.properties, screening?.area_id_field ?? integrated?.area_id_field ?? "ID_");
      const record = areaId ? recordsByArea.get(areaId) : undefined;
      const vegetationAreaIdField = vegetation?.area_id_field;
      const vegetationAreaId = vegetationAreaIdField ? sourceValue(feature.properties, vegetationAreaIdField) : null;
      const vegetationRecord = vegetationAreaId ? vegetation?.records.find(row => row[vegetationAreaIdField!] === vegetationAreaId) : undefined;
      const landCoverAreaIdField = landCover?.area_id_field;
      const landCoverAreaId = landCoverAreaIdField ? sourceValue(feature.properties, landCoverAreaIdField) : null;
      const landCoverRecord = landCoverAreaId ? landCover?.records.find(row => row[landCoverAreaIdField!] === landCoverAreaId) : undefined;
      const classCode = metric.startsWith("landcover_") ? metric.slice("landcover_".length) : null;
      const fraction = classCode ? landCoverRecord?.class_fraction?.[classCode] : null;
      const integratedField = INTEGRATED_METRIC_FIELDS[metric];
      const rawValue = metric === "boundary" ? null : metric === "ndvi_mean" ? vegetationRecord?.ndvi_mean : classCode ? (typeof fraction === "number" ? fraction * 100 : null) : record?.[integratedField ?? metric];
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
  }, [boundary, metric, recordsByArea, screening, integrated, vegetation, landCover]);

  const validValues = features.flatMap(feature => feature.value === null ? [] : [feature.value]);
  const minimum = validValues.length ? Math.min(...validValues) : null;
  const maximum = validValues.length ? Math.max(...validValues) : null;
  const available = boundary?.status === "available" && features.length > 0;
  const isLandCoverMetric = metric.startsWith("landcover_");
  const metricSelected = metric !== "boundary" && (metric === "ndvi_mean" ? vegetation !== null : isLandCoverMetric ? landCover !== null : INTEGRATED_METRIC_FIELDS[metric] ? integrated !== null : screening !== null);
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
        <span className={available ? "status status--provisional" : failed ? "status status--error" : "status status--pending"} role="status" aria-live="polite">
          <span className="status-dot"/>{available ? "Provisional boundary" : boundaryLoading ? "Loading spatial data" : failed ? "Spatial service unavailable" : "Boundary not published"}
        </span>
      </div>
      <label className="map-layer-select"><Layers3 size={14}/><select value={osmLayer} onChange={event => setOsmLayer(event.target.value as OSMKind)} aria-label="Select OpenStreetMap feature geometry overlay">
        {OSM_LAYERS.map(option => <option key={option.value} value={option.value} >
          {option.label}
        </option>)}
      </select></label>
      {(screening || integrated || vegetation || landCover) && <label className="map-layer-select"><Layers3 size={14}/><select value={metric} onChange={event => setMetric(event.target.value as MetricKey)} aria-label="Select map indicator layer">
        {METRICS.filter(option => option.value === "boundary" || (option.value === "ndvi_mean" ? vegetation !== null : option.value.startsWith("landcover_") ? landCover !== null : INTEGRATED_METRIC_FIELDS[option.value] ? integrated !== null : screening !== null)).map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select></label>}
      <button type="button" className="map-layer-pending" title="Reload boundary, satellite, land-cover and analytical indicators" disabled={boundaryLoading} aria-busy={boundaryLoading} onClick={() => setRetryKey(current => current + 1)}><Layers3 size={14}/> {boundaryLoading ? "Loading layers…" : "Refresh layers"}</button>
    </div>
    <p className="map-indicator-caveat" role="status" aria-live="polite">{osmMessage}</p>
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
          const title = String(tags.highway ?? tags.amenity ?? tags.healthcare ?? "Mapped OSM feature");
          if (geometry.type === "Point") {
            const point = geometry.coordinates as Position;
            const [x, y] = project(point, boundary.bounds_wgs84!);
            return <circle key={String(feature.properties.osm_reference ?? index)} cx={x} cy={y} r="3.1" fill="#b45309" stroke="#fff" strokeWidth="1"><title>{title}</title></circle>;
          }
          return <path key={String(feature.properties.osm_reference ?? index)}
            d={osmPath(feature, boundary.bounds_wgs84!)}
            fill="none"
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
        <div className="map-empty-icon"><MapIcon size={24}/></div>
        <h3>{boundaryLoading ? "Loading Blantyre spatial data" : failed ? "Spatial service unavailable" : boundary?.status === "invalid" ? "Boundary validation failed" : "Boundary data not published"}</h3>
        <p>{boundaryLoading ? "Checking boundary metadata and validating the source geometry." : failed ? "We could not connect to the spatial data service. Try again shortly." : boundary?.validation_note ?? "Boundary files are being prepared for this workspace."}</p>
        {boundary && <p className="boundary-source-note">Source: {boundary.source_name} · {boundary.licence}</p>}
        {boundary?.status === "invalid" && <div className="boundary-warning"><AlertCircle size={14}/> The boundary file must pass structural validation before rendering.</div>}
        <button type="button" className="button button--secondary" disabled={boundaryLoading} aria-busy={boundaryLoading} onClick={() => setRetryKey(current => current + 1)}>{boundaryLoading ? "Loading spatial services…" : "Retry spatial services"}</button>
      </div>
    </div>}
    <div className="map-footer">
      <span><Info size={13}/>{available ? boundary.source_name : "No spatial geometry is currently rendered."}</span>
      <span>{available ? <a href={boundary.source_url} target="_blank" rel="noreferrer">Source record</a> : "Blantyre, Malawi"}</span>
    </div>
    {osmLayer !== "none" && <p className="map-indicator-caveat">© OpenStreetMap contributors · ODbL. Road and amenity geometries are simplified for city-scale display. Individual building footprints are omitted; use the area-level OSM building indicators for footprint coverage and density.</p>}
    {metric.startsWith("osm_") && <p className="map-indicator-caveat">OpenStreetMap coverage and positional accuracy are unknown. These values describe mapped features, not complete counts of real-world buildings, roads or services.</p>}
    {initialMetric === "lst_mean_celsius" && screening === null && metric === "ndvi_mean" && <p className="map-indicator-caveat">The Landsat surface-temperature layer is withheld. The five-scene audit found 0.138% post-QA support across the study grid. Valid ST_B10 pixels coincide with valid ST_EMIS and ST_EMSD support. This map shows vegetation context, not heat measurements.</p>}
    {metric.startsWith("worldpop_") && <p className="map-indicator-caveat">WorldPop values are modelled population estimates for 2024. Valid-pixel coverage varies by planning area. Review coverage before comparing areas.</p>}
    {vegetation && <p className="map-indicator-caveat"><a href={`${API_BASE}/api/v1/vegetation-indicators.csv`}>Download Sentinel-2 NDVI planning-area statistics (CSV)</a></p>}
    {landCover && <p className="map-indicator-caveat"><a href={`${API_BASE}/api/v1/worldcover-indicators.csv`}>Download all planning-area class proportions (CSV)</a></p>}
  </div>;
}
