import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode, RefObject } from "react";
import BoundaryMap from "./BoundaryMap";




















import { useAuth } from "./auth/AuthContext";

import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  Activity, BarChart3, BookOpen, Check,
  ChevronRight, ClipboardList, Database,
  Download, FileCheck2, Leaf, Map, Menu,
  ShieldCheck, SlidersHorizontal, Sparkles, ThermometerSun,
  Trees, Users, X, AlertCircle, Clock3,
} from "lucide-react";


const DatasetRegister = lazy(() => import("./DatasetRegister"));
const SourceProvenanceWorkbench = lazy(() => import("./SourceProvenanceWorkbench"));
const WardProfiles = lazy(() => import("./WardProfiles"));
const SpatialIndicatorsWorkbench = lazy(() => import("./SpatialIndicatorsWorkbench"));
const PopulationIndicatorsWorkbench = lazy(() => import("./PopulationIndicatorsWorkbench"));
const InterventionLibrary = lazy(() => import("./InterventionLibrary"));
const FeasibilityWorkbench = lazy(() => import("./FeasibilityWorkbench"));
const ScenarioWorkbench = lazy(() => import("./ScenarioWorkbench"));
const EvidenceLibrary = lazy(() => import("./EvidenceLibrary"));
const DataQualityWorkbench = lazy(() => import("./DataQualityWorkbench"));
const DataArtifactIntakeWorkbench = lazy(() => import("./DataArtifactIntakeWorkbench"));
const DatasetStorageWorkbench = lazy(() => import("./DatasetStorageWorkbench"));
const ReviewerAccessAdmin = lazy(() => import("./ReviewerAccessAdmin"));
const InvitationAdmin = lazy(() => import("./InvitationAdmin"));
const AdminGovernance = lazy(() => import("./AdminGovernance"));
const AdminAuditWorkspace = lazy(() => import("./AdminAuditWorkspace"));
const EquityAssessmentWorkbench = lazy(() => import("./EquityAssessmentWorkbench"));
const DecisionLogWorkbench = lazy(() => import("./DecisionLogWorkbench"));
const InterventionMonitoringWorkbench = lazy(() => import("./InterventionMonitoringWorkbench"));
const AdminMfaControls = lazy(() => import("./AdminMfaControls"));
const PasswordRecoveryRequestPage = lazy(() => import("./AccountAccessPages").then(module => ({ default: module.PasswordRecoveryRequestPage })));
const PasswordResetPage = lazy(() => import("./AccountAccessPages").then(module => ({ default: module.PasswordResetPage })));
const AcceptInvitationPage = lazy(() => import("./AccountAccessPages").then(module => ({ default: module.AcceptInvitationPage })));

const IntegratedIndicatorsWorkspace = lazy(
  () => import("./IntegratedIndicatorsWorkspace"),
);

type NavItem = { label: string; path: string; icon: typeof Activity; group: string };
const navItems: NavItem[] = [
  { label: "Overview", path: "/", icon: Activity, group: "WORKSPACE" },
  { label: "Heat & exposure", path: "/heat-exposure", icon: ThermometerSun, group: "WORKSPACE" },
  { label: "Population", path: "/population", icon: Users, group: "WORKSPACE" },
  { label: "Area profiles", path: "/wards", icon: Map, group: "WORKSPACE" },
  { label: "Integrated indicators", path: "/integrated-indicators", icon: BarChart3, group: "WORKSPACE" },
  { label: "Adaptation options", path: "/adaptation", icon: Leaf, group: "PLANNING" },
  { label: "Scenario analysis", path: "/scenarios", icon: SlidersHorizontal, group: "PLANNING" },
  { label: "Equity assessment", path: "/equity", icon: BarChart3, group: "PLANNING" },
  { label: "Evidence library", path: "/evidence", icon: BookOpen, group: "GOVERNANCE" },
  { label: "Decision register", path: "/decisions", icon: FileCheck2, group: "GOVERNANCE" },
  { label: "Monitoring", path: "/monitoring", icon: Activity, group: "GOVERNANCE" },
  { label: "Data sources", path: "/data", icon: Database, group: "GOVERNANCE" },
  { label: "Methodology", path: "/methodology", icon: ClipboardList, group: "GOVERNANCE" },
  { label: "Reviewer access", path: "/admin/reviewers", icon: ShieldCheck, group: "ADMINISTRATION" },
  { label: "Invitations", path: "/admin/invitations", icon: ShieldCheck, group: "ADMINISTRATION" },
  { label: "Recovery & succession", path: "/admin/governance", icon: ShieldCheck, group: "ADMINISTRATION" },
  { label: "Audit workspace", path: "/admin/audit", icon: ShieldCheck, group: "ADMINISTRATION" },
  { label: "Dataset storage", path: "/admin/datasets", icon: Database, group: "ADMINISTRATION" },
];
const pageCopy: Record<string, { eyebrow: string; title: string; description: string; icon: typeof Activity }> = {
  "/integrated-indicators": { eyebrow: "INTEGRATED EVIDENCE", title: "Integrated indicators", description: "Explore the 26-area registry, source coverage and review-gated indicator values.", icon: BarChart3 },
  "/heat-exposure": { eyebrow: "SPATIAL ANALYSIS", title: "Heat & exposure", description: "The five-scene Landsat audit found only 0.138% post-QA support across the study grid. Valid thermal pixels coincide with valid emissivity support, and the selected scenes remain withheld. Sentinel-3 at about 1 km remains broad, review-required context.", icon: ThermometerSun },
  "/population": { eyebrow: "DEMOGRAPHICS", title: "Population analysis", description: "Review modelled population estimates, pixel support and provisional planning-area summaries.", icon: Users },
  "/wards": { eyebrow: "LOCAL CONTEXT", title: "Planning-area profiles", description: "Browse provisional source polygons and available contextual indicators with their coverage and review limitations.", icon: Map },
  "/adaptation": { eyebrow: "INTERVENTION PLANNING", title: "Adaptation options", description: "Compare locally feasible measures using transparent implementation and lifecycle criteria.", icon: Leaf },
  "/scenarios": { eyebrow: "DECISION SUPPORT", title: "Scenario analysis", description: "Compare intervention portfolios under budget, feasibility and uncertainty constraints.", icon: SlidersHorizontal },
  "/equity": { eyebrow: "DISTRIBUTIONAL IMPACT", title: "Equity assessment", description: "Examine how potential benefits, costs and implementation burdens are distributed.", icon: BarChart3 },
  "/evidence": { eyebrow: "RESEARCH GOVERNANCE", title: "Evidence library", description: "Keep source material, analytical decisions and evidence limitations traceable.", icon: BookOpen },
  "/decisions": { eyebrow: "DECISION GOVERNANCE", title: "Decision register", description: "Record planning questions, assumptions, review conditions and decision history.", icon: FileCheck2 },
  "/monitoring": { eyebrow: "IMPLEMENTATION ACCOUNTABILITY", title: "Intervention monitoring", description: "Track site-level indicators, baselines, targets and verified observations without overstating impact.", icon: Activity },
  "/data": { eyebrow: "DATA GOVERNANCE", title: "Data sources", description: "Track source coverage, provenance, quality checks and processing status.", icon: Database },
  "/methodology": { eyebrow: "TRANSPARENCY", title: "Methodology", description: "Understand indicator definitions, scoring rules, assumptions and validation requirements.", icon: ClipboardList },
};

function StatusPill({ status, children }: { status: "pending" | "provisional" | "available" | "warning"; children: ReactNode }) {
  return <span className={`status status--${status}`}><span className="status-dot" />{children}</span>;
}
function MetricCard({ label, value, unit, note, icon: Icon }: { label: string; value: string; unit: string; note: string; icon: typeof Activity }) {
  return <article className="metric-card">
    <div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon size={17} /></span></div>
    <div className={value === "—" ? "metric-value metric-value--empty" : "metric-value"}>{value}</div>
    <div className="metric-bottom"><span>{unit}</span><span className="muted">{note}</span></div>
  </article>;
}
function SectionHeading({ title, detail, action }: { title: string; detail?: string; action?: React.ReactNode }) {
  return <div className="section-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>;
}
function EmptyMap() {
  return <BoundaryMap />;
}
type ReadinessRecord = {
  dataset_id: string;
  title: string;
  status: "planned" | "assessed" | "downloaded" | "verified" | "rejected";
  readiness_label: string;
  note: string;
};
type ReadinessPayload = {
  total_sources: number;
  verified_sources: number;
  downloaded_sources: number;
  assessed_sources: number;
  planned_sources: number;
  items: ReadinessRecord[];
};
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateReadinessPayload(value: unknown): ReadinessPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Data readiness API returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  const countFields = ["total_sources", "verified_sources", "downloaded_sources", "assessed_sources", "planned_sources"] as const;
  if (
    countFields.some(key => !Number.isInteger(payload[key]) || (payload[key] as number) < 0) ||
    !Array.isArray(payload.items) ||
    payload.total_sources !== payload.items.length
  ) throw new Error("Data readiness totals or source list failed validation.");
  const statuses = new Set(["planned", "assessed", "downloaded", "verified", "rejected"]);
  const items = payload.items.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Readiness source ${index + 1} is invalid.`);
    }
    const item = entry as Record<string, unknown>;
    if (
      typeof item.dataset_id !== "string" || !item.dataset_id.trim() ||
      typeof item.title !== "string" || !item.title.trim() ||
      typeof item.status !== "string" || !statuses.has(item.status) ||
      typeof item.readiness_label !== "string" ||
      typeof item.note !== "string"
    ) throw new Error(`Readiness source ${index + 1} has incomplete metadata.`);
    return item as unknown as ReadinessRecord;
  });
  if (new Set(items.map(item => item.dataset_id)).size !== items.length) {
    throw new Error("Data readiness contains duplicate dataset IDs.");
  }
  const actual = {
    verified_sources: items.filter(item => item.status === "verified").length,
    downloaded_sources: items.filter(item => item.status === "downloaded").length,
    assessed_sources: items.filter(item => item.status === "assessed").length,
    planned_sources: items.filter(item => item.status === "planned").length,
  };
  if (Object.entries(actual).some(([key, count]) => payload[key] !== count)) {
    throw new Error("Data readiness summary counts do not match the listed source records.");
  }
  return payload as unknown as ReadinessPayload;
}

function DataReadiness({ showAll = false }: { showAll?: boolean }) {
  const [payload, setPayload] = useState<ReadinessPayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setFailed(false);
    setError("");
    setPayload(null);
    fetch(`${API_BASE}/api/v1/data-readiness`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Readiness request failed");
        return response.json() as Promise<unknown>;
      })
      .then(data => { if (active) setPayload(validateReadinessPayload(data)); })
      .catch(() => {
        if (active) {
          setFailed(true);
          setError("The source register is temporarily unavailable. Please try again.");
        }
      });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);
  if (failed) return <div className="api-empty" role="alert"><AlertCircle size={16}/><div><strong>Source data could not be loaded</strong><span>{error || "Please try again in a moment."}</span><button type="button" className="readiness-export" onClick={() => setRetryKey(value => value + 1)}>Try again</button></div></div>;
  if (!payload) return <div className="api-loading" role="status" aria-live="polite"><span className="loading-dot"/> Loading source register…</div>;
  const priority = ["world-bank-malawi-city-extents", "worldpop-population", "landsat-collection-2-level-2", "malawi-administrative-boundaries"];
  const ordered = [...payload.items].sort((a, b) => {
    const rank = (id: string) => { const index = priority.indexOf(id); return index < 0 ? priority.length : index; };
    return rank(a.dataset_id) - rank(b.dataset_id);
  });
  const visible = showAll ? ordered : ordered.slice(0, 4);
  function exportReadinessSnapshot() {
    const snapshot = {
      exported_at: new Date().toISOString(),
      export_type: "source_readiness_snapshot",
      source: "/api/v1/data-readiness",
      readiness: payload,
      interpretation: "Acquisition and metadata-review states do not certify source authority, completeness or analytical suitability.",
    };
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "urban-heat-data-readiness.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const statusMap = {
    planned: "pending",
    assessed: "pending",
    downloaded: "provisional",
    verified: "available",
    rejected: "warning",
  } as const;
  return <>
    <div className="readiness-list">{visible.map(item => <div className="readiness-row" key={item.dataset_id}>
      <div className="readiness-symbol">{item.status === "downloaded" || item.status === "verified" ? <FileCheck2 size={17}/> : <Clock3 size={17}/>}</div>
      <div className="readiness-copy"><strong>{item.title}</strong><span>{item.note}</span></div>
      <StatusPill status={statusMap[item.status]}>{item.readiness_label}</StatusPill>
    </div>)}</div>
    <div className="readiness-foot"><span className="readiness-count">{payload.verified_sources} verified · {payload.total_sources} registered sources</span><div className="progress-track"><span style={{width:`${payload.total_sources ? (payload.verified_sources / payload.total_sources) * 100 : 0}%`}}/></div><button className="readiness-export" onClick={exportReadinessSnapshot}><Download size={13}/> Export readiness JSON</button></div>
  </>;
}
type DashboardScreeningRecord = {
  population_estimate_people?: number | null;
  lst_mean_celsius?: number | null;
  population_weighted_lst_celsius?: number | null;
};
type DashboardScreening = {
  record_type: "planning_area_analytical_screening_dataset";
  geographic_unit: "planning_area";
  ward_equivalence_confirmed: false;
  schema_version: string;
  overall_status: "ready_for_review" | "review_required" | "hold";
  area_count: number;
  area_id_field: string;
  grid: Record<string, unknown>;
  provenance: Record<string, string>;
  readiness_assessment?: Record<string, unknown> | null;
  records: DashboardScreeningRecord[];
  limitations: string[];
};
function validateDashboardScreening(value: unknown): DashboardScreening {
  if (typeof value !== "object" || value === null) {
    throw new Error("Analytical screening API returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "planning_area_analytical_screening_dataset" ||
    payload.geographic_unit !== "planning_area" ||
    payload.ward_equivalence_confirmed !== false ||
    typeof payload.schema_version !== "string" ||
    !["ready_for_review", "review_required", "hold"].includes(String(payload.overall_status)) ||
    !Number.isInteger(payload.area_count) || (payload.area_count as number) < 1 ||
    typeof payload.area_id_field !== "string" || !payload.area_id_field.trim() ||
    !Array.isArray(payload.records) || payload.records.length !== payload.area_count ||
    typeof payload.grid !== "object" || payload.grid === null || Array.isArray(payload.grid) ||
    typeof payload.provenance !== "object" || payload.provenance === null || Array.isArray(payload.provenance) ||
    !Array.isArray(payload.limitations) || !payload.limitations.every(item => typeof item === "string")
  ) throw new Error("Dashboard screening report failed metadata or record-count validation.");
  const ids = payload.records.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Dashboard screening record ${index + 1} is invalid.`);
    }
    const record = entry as Record<string, unknown>;
    const id = record[payload.area_id_field as string];
    for (const key of ["population_estimate_people", "lst_mean_celsius", "population_weighted_lst_celsius"]) {
      const metric = record[key];
      if (metric !== null && metric !== undefined && (typeof metric !== "number" || !Number.isFinite(metric))) {
        throw new Error(`Dashboard screening record ${index + 1} contains an invalid ${key} value.`);
      }
    }
    if (typeof id !== "string" || !id.trim()) {
      throw new Error(`Dashboard screening record ${index + 1} has no area identifier.`);
    }
    return id;
  });
  if (new Set(ids).size !== ids.length) throw new Error("Dashboard screening report contains duplicate area identifiers.");
  const hashes = Object.values(payload.provenance as Record<string, unknown>);
  if (!hashes.length || hashes.some(hash => typeof hash !== "string" || !/^[a-f0-9]{64}$/i.test(hash))) {
    throw new Error("Dashboard screening provenance is missing or invalid.");
  }
  return payload as unknown as DashboardScreening;
}

function validateSentinel3AreaCount(value: unknown): number {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Sentinel-3 evidence envelope is invalid.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "sentinel3_slstr_lst_planning_area_screening" ||
    payload.status !== "review_required" ||
    !Number.isInteger(payload.observation_count) ||
    !Array.isArray(payload.observations) ||
    payload.observations.length !== payload.observation_count ||
    !Array.isArray(payload.planning_area_summary) ||
    payload.planning_area_summary.length !== 26
  ) throw new Error("Sentinel-3 evidence metadata or area count failed validation.");

  const identifiers = new Set<string>();
  for (const [index, item] of payload.planning_area_summary.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Sentinel-3 planning area ${index + 1} is invalid.`);
    }
    const area = item as Record<string, unknown>;
    if (
      typeof area.ID_ !== "string" || !area.ID_.trim() || identifiers.has(area.ID_) ||
      typeof area.area_name !== "string" || !area.area_name.trim() ||
      typeof area.mean_of_scene_means_c !== "number" || !Number.isFinite(area.mean_of_scene_means_c) ||
      typeof area.median_of_scene_means_c !== "number" || !Number.isFinite(area.median_of_scene_means_c) ||
      !Number.isInteger(area.valid_pixel_observations) || (area.valid_pixel_observations as number) < 0 ||
      !Number.isInteger(area.valid_scene_count) || (area.valid_scene_count as number) < 0 ||
      area.status !== "review_required"
    ) throw new Error(`Sentinel-3 planning area ${index + 1} has incomplete or invalid summary fields.`);
    identifiers.add(area.ID_);
  }
  return identifiers.size;
}

function Dashboard() {
  const [screening, setScreening] = useState<DashboardScreening | null>(null);
  const [screeningError, setScreeningError] = useState("");
  const [screeningLoading, setScreeningLoading] = useState(true);
  const [integratedPopulationAreas, setIntegratedPopulationAreas] = useState<number | null>(null);
  const [sentinel3LSTAreas, setSentinel3LSTAreas] = useState<number | null>(null);
  const [sentinel3Loading, setSentinel3Loading] = useState(true);
  const [integratedLoading, setIntegratedLoading] = useState(true);
  const [retryKey, setRetryKey] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setScreeningLoading(true);
    setScreeningError("");
    setScreening(null);
    fetch(`${API_BASE}/api/v1/analytical-screening`, { signal: controller.signal })
      .then(response => {
        if (response.status === 503) {
          throw new Error("No compiled screening report is published. Citywide Landsat coverage has not met the spatial-support requirement, so heat indicators remain withheld.");
        }
        if (!response.ok) throw new Error("The published analytical report failed to load.");
        return response.json() as Promise<unknown>;
      })
      .then(data => { if (active) setScreening(validateDashboardScreening(data)); })
      .catch(error => {
        if (active) setScreeningError(error instanceof Error ? error.message : "The screening report is unavailable.");
      })
      .finally(() => { if (active) setScreeningLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setIntegratedLoading(true);
    setIntegratedPopulationAreas(null);
    fetch(`${API_BASE}/api/v1/integrated-dataset`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Integrated contextual data is unavailable.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        if (typeof value !== "object" || value === null || Array.isArray(value)) {
          throw new Error("Integrated dataset envelope is invalid.");
        }
        const payload = value as Record<string, unknown>;
        if (
          payload.record_type !== "blantyre_planning_area_integrated_dataset" ||
          payload.area_id_field !== "ID_" ||
          payload.overall_status !== "review_required" ||
          !Number.isInteger(payload.area_count) ||
          !Array.isArray(payload.records) ||
          payload.records.length !== payload.area_count
        ) throw new Error("Integrated dataset metadata failed validation.");
        const identifiers = new Set<string>();
        let populationCount = 0;
        for (const [index, item] of payload.records.entries()) {
          if (typeof item !== "object" || item === null || Array.isArray(item)) {
            throw new Error(`Integrated record ${index + 1} is invalid.`);
          }
          const record = item as Record<string, unknown>;
          if (typeof record.ID_ !== "string" || !record.ID_.trim() || identifiers.has(record.ID_)) {
            throw new Error("Integrated planning-area identifiers are missing or duplicated.");
          }
          identifiers.add(record.ID_);
          const population = record.worldpop_population_estimate_people;
          if (population !== null && population !== undefined) {
            if (typeof population !== "number" || !Number.isFinite(population) || population < 0) {
              throw new Error("Integrated population estimate is invalid.");
            }
            populationCount += 1;
          }
        }
        if (identifiers.size !== payload.area_count) {
          throw new Error("Integrated dataset area count does not reconcile.");
        }
        if (active) setIntegratedPopulationAreas(populationCount);
      })
      .catch(() => { if (active) setIntegratedPopulationAreas(null); })
      .finally(() => { if (active) setIntegratedLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setSentinel3Loading(true);
    setSentinel3LSTAreas(null);
    fetch("/data/sentinel3_slstr_lst_2025_planning_areas.json", { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Sentinel-3 evidence is unavailable.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        const count = validateSentinel3AreaCount(value);
        if (active) setSentinel3LSTAreas(count);
      })
      .catch(() => { if (active) setSentinel3LSTAreas(null); })
      .finally(() => { if (active) setSentinel3Loading(false); });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);
  const areasWithPopulation = screening
    ? screening.records.filter(record =>
        typeof record.population_estimate_people === "number" && Number.isFinite(record.population_estimate_people)
      ).length
    : integratedPopulationAreas;
  const areasWithWeightedLST = screening?.records.filter(record =>
    typeof record.population_weighted_lst_celsius === "number" && Number.isFinite(record.population_weighted_lst_celsius)
  ).length ?? null;
  const reportStatus = screening?.overall_status.replaceAll("_", " ") ?? "Unavailable";
  function exportScreeningReport() {
    if (!screening) return;
    const snapshot = {
      exported_at: new Date().toISOString(),
      export_type: "read_only_screening_snapshot",
      report: screening,
    };
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "blantyre-analytical-screening-report.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <>
    <div className="welcome-row"><div className="welcome-copy"><div className="eyebrow">BLANTYRE · MALAWI <span className="eyebrow-line"/></div><h1>City overview</h1><p className="page-subtitle">Explore Blantyre’s urban heat evidence, population context and adaptation planning readiness.</p></div><button className="button button--secondary" onClick={exportScreeningReport} disabled={!screening} title={screening ? "Download the published report" : "No published report is available"}><Download size={15}/> Export report</button></div>
    {!screening && !screeningLoading && <div className="api-empty dashboard-api-error" role="status"><AlertCircle size={18}/><div><strong>Screening report not published</strong><span>{screeningError || "Citywide heat indicators remain withheld until the spatial coverage and review requirements pass. Available population and contextual indicators remain separate."}</span><button type="button" className="readiness-export" onClick={() => setRetryKey(value => value + 1)}>Refresh data status</button></div></div>}
    <div className="metric-grid" aria-busy={screeningLoading || integratedLoading || sentinel3Loading}>
      <MetricCard label="Areas with Sentinel-3 LST" value={sentinel3Loading ? "Loading…" : sentinel3LSTAreas === null ? "—" : String(sentinel3LSTAreas)} unit={sentinel3Loading ? "Checking source summary" : sentinel3LSTAreas === null ? "Source summary unavailable" : "1 km morning snapshots · review required"} note="11 scenes · Sep–Oct 2025" icon={ThermometerSun}/>
      <MetricCard label="Areas with population" value={screeningLoading || integratedLoading ? "Loading…" : areasWithPopulation === null ? "—" : String(areasWithPopulation)} unit={screening ? "Areas with estimates" : integratedPopulationAreas !== null ? "Modelled estimates · review required" : "Population data unavailable"} note="WorldPop 2024 · modelled" icon={Users}/>
      <MetricCard label="Areas with weighted LST" value={screeningLoading ? "Loading…" : areasWithWeightedLST === null ? "—" : String(areasWithWeightedLST)} unit={screening ? "Areas with summaries" : screeningLoading ? "Checking report" : "Withheld · coverage gate"} note="Population-weighted surface temperature" icon={Map}/>
      <MetricCard label="Analytical status" value={screeningLoading ? "Loading…" : screening ? reportStatus : "Held"} unit={screening ? `${screening.area_count} source areas` : screeningLoading ? "Checking report" : "No compiled report"} note="Publication status" icon={ShieldCheck}/>
    </div>
    <div className="dashboard-grid">
      <section className="panel map-section"><SectionHeading title="Spatial overview" detail="Explore the geography and layers behind the analysis." action={<NavLink className="text-button" to="/heat-exposure">Open map <ChevronRight size={14}/></NavLink>}/><EmptyMap/></section>
      <section className="panel readiness-section"><SectionHeading title="Data readiness" detail="Inputs required before analysis." action={<NavLink className="text-button" to="/data">View all <ChevronRight size={14}/></NavLink>}/><DataReadiness/></section>
    </div>
    <div className="bottom-grid">
      <section className="panel principles-panel"><SectionHeading title="Decision principles" detail="How this platform frames adaptation decisions."/><div className="principle-grid"><div><span className="principle-icon blue"><ShieldCheck size={16}/></span><strong>Evidence first</strong><p>Every indicator links to its source and method.</p></div><div><span className="principle-icon green"><Users size={16}/></span><strong>Equity explicit</strong><p>Show who benefits and who carries the implementation burden.</p></div><div><span className="principle-icon amber"><Trees size={16}/></span><strong>Locally feasible</strong><p>Account for land, water, maintenance and delivery capacity.</p></div></div></section>
      <section className="panel activity-panel"><SectionHeading title="Analytical publication" detail="Current compiled screening state."/>
        {screening ? <div className="activity-empty"><div className="activity-icon"><FileCheck2 size={18}/></div><div><strong>Published screening report available</strong><p>{screening.area_count} planning areas · {reportStatus}. Source hashes and spatial readiness evidence are available in the analytical workspaces.</p><NavLink className="text-button" to="/wards">Review planning areas <ChevronRight size={14}/></NavLink></div></div> : <div className="activity-empty"><div className="activity-icon"><Activity size={18}/></div><div><strong>Screening publication held</strong><p>The Landsat surface-temperature analysis remains held because citywide valid-pixel coverage is insufficient. Separate Sentinel-3 observations provide coarse 1 km morning LST evidence across 26 planning areas. These snapshots do not represent daily maximum heat or personal exposure. Population, NDVI, land cover and OSM context remain separate review-required evidence.</p><NavLink className="text-button" to="/integrated-indicators">Review available indicators <ChevronRight size={14}/></NavLink></div></div>}
      </section>
    </div>
  </>;
}
function WorkspacePage({ path }: { path: string }) {
  const meta = pageCopy[path] ?? pageCopy["/data"];
  const Icon = meta.icon;
  const isData = path === "/data";
  const isEvidence = path === "/evidence";
  const isMethod = path === "/methodology";
  const isEquity = path === "/equity";
  const isDecisions = path === "/decisions";
  const isMonitoring = path === "/monitoring";
  return <div className="workspace-page">
    <div className="eyebrow">{meta.eyebrow} <span className="eyebrow-line"/></div>
    <div className="workspace-title-row"><div><h1>{meta.title}</h1><p className="page-subtitle">{meta.description}</p></div><span className="page-icon"><Icon size={21}/></span></div>
    {path === "/adaptation" ? <><InterventionLibrary/><FeasibilityWorkbench/></> : path === "/scenarios" ? <ScenarioWorkbench/> : isData ? <><DatasetRegister/><SourceProvenanceWorkbench/><DataQualityWorkbench/><DataArtifactIntakeWorkbench/></>
      : isEvidence ? <EvidenceLibrary/>
      : isEquity ? <EquityAssessmentWorkbench/>
      : isDecisions ? <DecisionLogWorkbench/>
      : isMonitoring ? <InterventionMonitoringWorkbench/>
      : isMethod ? <><section className="panel method-formula-panel"><h2>Spatial indicator definitions</h2><p>These definitions describe the analytical fields exposed by the spatial workspaces. A value appears only after a compiled report passes the API's structural and boundary-provenance checks.</p><div className="method-formula-grid"><div><strong>Land-surface temperature</strong><span>Landsat Collection 2 Level-2 surface temperature depends on ASTER GED emissivity inputs.</span><span>The selected scenes have 0.360% raw support and 0.138% post-QA support across Blantyre. No citywide Landsat ST surface is published.</span><span>Surface temperature describes the land surface, not air temperature, indoor temperature or personal heat exposure.</span></div><div><strong>Sentinel-3 morning LST</strong><span>Copernicus SLSTR Level-2 land-surface temperature at approximately 1 km nominal resolution.</span><span>Eleven daytime observations provide broad context across 26 provisional areas. The summaries remain review-required and are not neighbourhood-scale measurements.</span><span>These snapshots do not represent daily maximum heat, air temperature or personal exposure.</span></div><div><strong>Population estimates</strong><span>WorldPop gridded estimates are aggregated over the selected analysis geometry.</span><span>Values are modelled estimates, not enumerated census counts.</span><span>Population support and valid-cell coverage must accompany the reported estimate.</span></div></div><div className="method-formula-grid"><div><strong>Population-weighted LST</strong><span>Defined method for future use only. No population-weighted LST is currently published because Landsat ST coverage fails the citywide gate.</span><span>Any future calculation must use eligible pixels only and report the represented population and valid coverage.</span></div><div><strong>Missing and partial support</strong><span>Missing raster values stay missing. They are not converted to zero.</span><span>WorldPop valid-pixel coverage is below 95% in 13 of 26 areas. NoData is not imputed; incomplete support blocks population-weighted interpretation.</span></div></div><p className="method-caveat">Boundary representativeness is part of the review process. The 26-polygon 2018 source geography has not been confirmed as equivalent to the 23 NSO census wards. No composite heat-risk score or intervention ranking is approved.</p><a className="method-doc-link" href="https://github.com/MkandawireChico/urban-heat-intelligence/blob/delivery/20-hour-completion/docs/GEOSPATIAL_PROCESSING.md" target="_blank" rel="noreferrer">Read the geospatial processing protocol</a></section></>
      : path === "/integrated-indicators" ? (
        <Suspense fallback={<section className="panel integrated-workspace-state">Loading integrated indicators…</section>}>
          <IntegratedIndicatorsWorkspace/>
        </Suspense>
      ) : path === "/heat-exposure" ? <SpatialIndicatorsWorkbench mode="heat"/> : path === "/population" ? <PopulationIndicatorsWorkbench/> : path === "/wards" ? <WardProfiles/> : <section className="panel empty-state-panel"><div className="large-empty-icon"><Icon size={25}/></div><h2>Analysis will be available after data validation</h2><p>This workspace is awaiting validated source data.</p><div className="empty-state-checks"><span><Check size={14}/> Source provenance</span><span><Check size={14}/> Quality checks</span><span><Check size={14}/> Reproducible processing</span></div></section>}
  </div>;
}
function Sidebar({ open, onClose, closeButtonRef }: { open: boolean; onClose: () => void; closeButtonRef: RefObject<HTMLButtonElement> }) {
  const groups = ["WORKSPACE", "PLANNING", "GOVERNANCE", "ADMINISTRATION"];
  const { isPlatformAdmin } = useAuth();
  return <>
    {open && <button className="mobile-backdrop" aria-label="Close navigation" onClick={onClose}/>}
    <aside id="primary-navigation" className={open ? "sidebar sidebar--open" : "sidebar"} aria-label="Application sidebar">
      <div className="brand"><div className="brand-mark"><ThermometerSun size={20}/></div><div className="brand-copy"><strong>Urban Heat</strong><span>INTELLIGENCE</span></div><button ref={closeButtonRef} className="sidebar-close" onClick={onClose} aria-label="Close menu"><X size={18}/></button></div>
      <div className="city-switcher"><div className="city-avatar">B</div><div><strong>Blantyre</strong><span>Malawi · Study area</span></div></div>
      <nav className="side-nav" aria-label="Main navigation">{groups.filter(group => group !== "ADMINISTRATION" || isPlatformAdmin).map(group => <div className="nav-group" key={group}><div className="nav-label">{group}</div>{navItems.filter(item => item.group === group && (group !== "ADMINISTRATION" || isPlatformAdmin)).map(item => {const Icon = item.icon;return <NavLink key={item.path} to={item.path} end={item.path === "/"} onClick={onClose} className={({isActive}) => isActive ? "nav-link nav-link--active" : "nav-link"}><Icon size={17}/><span>{item.label}</span>{item.path === "/data" && <span className="nav-indicator"/>}</NavLink>})}</div>)}</nav>
      <div className="sidebar-bottom"><div className="support-card"><div className="support-icon"><Sparkles size={16}/></div><strong>Planning with evidence</strong><p>Transparent methods. Local context. Equitable decisions.</p><NavLink to="/methodology" onClick={onClose}>Explore methodology <ChevronRight size={13}/></NavLink></div><div className="profile-row"><div className="profile-avatar">UH</div><div><strong>Research workspace</strong><span>Blantyre, Malawi</span></div></div></div>
    </aside>
  </>;
}

function AuthControls() {
  const { session, user, roles, isPlatformAdmin, loading, signIn, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");

  async function handleSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await signIn(email.trim(), password);
      setPassword("");
      setOpen(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Supabase sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSignOut() {
    if (signingOut) return;
    setSigningOut(true);
    setError("");
    try {
      await signOut();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-out failed.");
    } finally {
      setSigningOut(false);
    }
  }

  if (loading) return <span className="auth-loading" role="status" aria-live="polite">Checking account…</span>;
  if (session) return <div className="auth-controls">
    <div className="auth-account"><strong>{user?.email ?? "Signed in"}</strong><span>{isPlatformAdmin ? "Platform administrator" : roles.length ? roles.join(" · ") : "Project workspace access"}</span></div>
    <Suspense fallback={null}><AdminMfaControls/></Suspense>
    <button type="button" className="auth-button" onClick={handleSignOut} disabled={signingOut}>{signingOut ? "Signing out…" : "Sign out"}</button>
    {error && <span className="auth-inline-error" role="alert">{error}</span>}
  </div>;

  return <div className="auth-controls">
    <button type="button" className="auth-button" onClick={() => { setOpen(value => !value); setError(""); }}>Sign in</button>
    {open && <form className="auth-popover" onSubmit={handleSignIn}>
      <strong>Project account sign-in</strong><p className="auth-help">Use the email address linked to your project invitation.</p>
      <label>Email<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)}/></label>
      <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)}/></label>
      {error && <p role="alert">{error}</p>}
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></div>
      <NavLink className="auth-recovery-link" to="/account/recovery" onClick={() => setOpen(false)}>Forgot password?</NavLink>
    </form>}
  </div>;
}

function PlanningRoute({ children }: { children: ReactNode }) {
  const { session, loading } = useAuth();
  if (loading) return <section className="panel integrated-workspace-state">Checking project access…</section>;
  if (!session) return <section className="panel empty-state-panel">
    <div className="large-empty-icon"><ShieldCheck size={25}/></div>
    <h2>Sign in to access planning workspaces</h2>
    <p>Use the Sign in control in the top bar with your invited project account.</p>
  </section>;
  return <>{children}</>;
}

function AdminRoute({ children }: { children: ReactNode }) {
  const { isPlatformAdmin, loading } = useAuth();
  if (loading) return <section className="panel integrated-workspace-state">Checking administrator access…</section>;
  return isPlatformAdmin ? <>{children}</> : <Navigate to="/" replace/>;
}

function NotFoundPage() {
  return <section className="panel empty-state-panel">
    <div className="large-empty-icon"><Map size={25}/></div>
    <h2>Page not found</h2>
    <p>The requested workspace page does not exist.</p>
    <NavLink className="button button--secondary" to="/">Return to overview</NavLink>
  </section>;
}

function App() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const mobileMenuRef = useRef<HTMLButtonElement>(null);
  const sidebarCloseRef = useRef<HTMLButtonElement>(null);
  const location = useLocation();
  const mainContentRef = useRef<HTMLElement>(null);
  const previousPathRef = useRef(location.pathname);
  const title = useMemo(() => {
    const routeTitles: Record<string, string> = {
      "/account/recovery": "Account recovery",
      "/account/reset-password": "Reset password",
      "/account/accept-invitation": "Accept invitation",
      "/admin/governance": "Recovery & succession",
      "/admin/audit": "Audit workspace",
      "/admin/datasets": "Dataset storage",
      "/admin/invitations": "Invitations",
      "/admin/reviewers": "Reviewer access",
    };
    return routeTitles[location.pathname] ?? navItems.find(item => item.path === location.pathname)?.label ?? "Page not found";
  }, [location.pathname]);

  useEffect(() => {
    document.title = `${title} | Urban Heat Intelligence`;
  }, [title]);

  useEffect(() => {
    const sidebar = document.getElementById("primary-navigation");
    if (!mobileOpen) {
      if (sidebar?.contains(document.activeElement)) mobileMenuRef.current?.focus();
      return;
    }
    sidebarCloseRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setMobileOpen(false); mobileMenuRef.current?.focus(); return; }
      if (event.key !== "Tab") return;
      const focusable = sidebar?.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])');
      if (!focusable?.length) return;
      const first = focusable[0], last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen]);

  useEffect(() => {
    if (previousPathRef.current === location.pathname) return;
    previousPathRef.current = location.pathname;
    mainContentRef.current?.focus();
  }, [location.pathname]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);
  return <div className="app-shell">
    <Sidebar open={mobileOpen} onClose={() => setMobileOpen(false)} closeButtonRef={sidebarCloseRef}/>
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <main ref={mainContentRef} id="main-content" className="main-area" tabIndex={-1}>
      <header className="topbar"><div className="topbar-left"><button ref={mobileMenuRef} className="mobile-menu" type="button" aria-label="Open navigation" aria-controls="primary-navigation" aria-expanded={mobileOpen} onClick={() => setMobileOpen(true)}><Menu size={20}/></button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={13}/><strong>{title}</strong></div></div><div className="topbar-actions"><AuthControls/></div></header>
      <div className="content-area"><Suspense fallback={<section className="panel integrated-workspace-state workspace-loading" role="status" aria-live="polite"><span className="loading-dot" aria-hidden="true"/><span>Loading workspace…</span></section>}><Routes><Route path="/" element={<Dashboard/>}/><Route path="/admin/reviewers" element={<AdminRoute><ReviewerAccessAdmin/></AdminRoute>}/><Route path="/admin/invitations" element={<AdminRoute><InvitationAdmin/></AdminRoute>}/><Route path="/admin/governance" element={<AdminRoute><AdminGovernance/></AdminRoute>}/><Route path="/account/recovery" element={<PasswordRecoveryRequestPage/>}/><Route path="/account/reset-password" element={<PasswordResetPage/>}/><Route path="/account/accept-invitation" element={<AcceptInvitationPage/>}/><Route path="/admin/audit" element={<AdminRoute><AdminAuditWorkspace/></AdminRoute>}/><Route path="/admin/datasets" element={<AdminRoute><div className="workspace-page"><div className="eyebrow">DATA GOVERNANCE <span className="eyebrow-line"/></div><div className="workspace-title-row"><div><h1>Dataset storage</h1><p className="page-subtitle">Manage private source intake and published spatial data products.</p></div><span className="page-icon"><Database size={21}/></span></div><DatasetStorageWorkbench/></div></AdminRoute>}/>{Object.keys(pageCopy).map(path => <Route key={path} path={path} element={["/adaptation", "/scenarios", "/equity", "/decisions", "/monitoring"].includes(path) ? <PlanningRoute><WorkspacePage path={path}/></PlanningRoute> : <WorkspacePage path={path}/>}/>)}<Route path="*" element={<NotFoundPage/>}/></Routes></Suspense></div>
      <footer className="app-footer"><span>URBAN HEAT INTELLIGENCE <span className="footer-dot">·</span> BLANTYRE, MALAWI</span><span><span className="footer-status-dot"/> Research workspace</span></footer>
    </main>
  </div>;
}
export default App;
