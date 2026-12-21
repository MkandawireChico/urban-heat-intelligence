import { useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import BoundaryMap from "./BoundaryMap";
import DatasetRegister from "./DatasetRegister";
import SourceProvenanceWorkbench from "./SourceProvenanceWorkbench";
import WardProfiles from "./WardProfiles";
import SpatialIndicatorsWorkbench from "./SpatialIndicatorsWorkbench";
import InterventionLibrary from "./InterventionLibrary";
import FeasibilityWorkbench from "./FeasibilityWorkbench";
import ScenarioWorkbench from "./ScenarioWorkbench";
import EvidenceLibrary from "./EvidenceLibrary";
import DataQualityWorkbench from "./DataQualityWorkbench";
import DataArtifactIntakeWorkbench from "./DataArtifactIntakeWorkbench";
import ReviewerAccessAdmin from "./ReviewerAccessAdmin";
import InvitationAdmin from "./InvitationAdmin";
import AdminGovernance from "./AdminGovernance";
import AdminAuditWorkspace from "./AdminAuditWorkspace";
import EquityAssessmentWorkbench from "./EquityAssessmentWorkbench";
import DecisionLogWorkbench from "./DecisionLogWorkbench";
import InterventionMonitoringWorkbench from "./InterventionMonitoringWorkbench";
import { useAuth } from "./auth/AuthContext";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  Activity, BarChart3, BookOpen, Check,
  ChevronDown, ChevronRight, CircleHelp, ClipboardList, Database,
  Download, FileCheck2, Leaf, Map, Menu, Search,
  Settings2, ShieldCheck, SlidersHorizontal, Sparkles, ThermometerSun,
  Trees, Users, X, AlertCircle, Clock3, Info,
} from "lucide-react";

type NavItem = { label: string; path: string; icon: typeof Activity; group: string };
const navItems: NavItem[] = [
  { label: "Overview", path: "/", icon: Activity, group: "WORKSPACE" },
  { label: "Heat & exposure", path: "/heat-exposure", icon: ThermometerSun, group: "WORKSPACE" },
  { label: "Population", path: "/population", icon: Users, group: "WORKSPACE" },
  { label: "Area profiles", path: "/wards", icon: Map, group: "WORKSPACE" },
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
];
const pageCopy: Record<string, { eyebrow: string; title: string; description: string; icon: typeof Activity }> = {
  "/heat-exposure": { eyebrow: "SPATIAL ANALYSIS", title: "Heat & exposure", description: "Explore heat-related indicators alongside population and neighbourhood context.", icon: ThermometerSun },
  "/population": { eyebrow: "DEMOGRAPHICS", title: "Population analysis", description: "Review population surfaces, ward summaries and the limits of modelled estimates.", icon: Users },
  "/wards": { eyebrow: "LOCAL CONTEXT", title: "Planning-area profiles", description: "Review source polygons, validated indicators, data coverage and geographic evidence gaps.", icon: Map },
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
    <div className={value === "Not available" ? "metric-value metric-value--empty" : "metric-value"}>{value}</div>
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
  const statuses = new Set(["planned", "assessed", "downloaded", "verified"]);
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
    setFailed(false);
    setError("");
    setPayload(null);
    fetch(`${API_BASE}/api/v1/data-readiness`)
      .then(response => {
        if (!response.ok) throw new Error("Readiness request failed");
        return response.json() as Promise<unknown>;
      })
      .then(data => { if (active) setPayload(validateReadinessPayload(data)); })
      .catch(reason => {
        if (active) {
          setFailed(true);
          setError(reason instanceof Error ? reason.message : "Unable to validate source readiness.");
        }
      });
    return () => { active = false; };
  }, [retryKey]);
  if (failed) return <div className="api-empty"><AlertCircle size={16}/><div><strong>Data service unavailable</strong><span>{error || "No readiness values are inferred in the browser."}</span><button type="button" className="readiness-export" onClick={() => setRetryKey(value => value + 1)}>Retry</button></div></div>;
  if (!payload) return <div className="api-loading"><span className="loading-dot"/> Loading source register…</div>;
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
    URL.revokeObjectURL(url);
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

function Dashboard() {
  const [showNotice, setShowNotice] = useState(true);
  const [screening, setScreening] = useState<DashboardScreening | null>(null);
  const [screeningError, setScreeningError] = useState("");
  const [screeningLoading, setScreeningLoading] = useState(true);
  const [retryKey, setRetryKey] = useState(0);
  useEffect(() => {
    let active = true;
    setScreeningLoading(true);
    setScreeningError("");
    setScreening(null);
    fetch(`${API_BASE}/api/v1/analytical-screening`)
      .then(response => {
        if (!response.ok) throw new Error("Analytical screening is unavailable");
        return response.json() as Promise<unknown>;
      })
      .then(data => { if (active) setScreening(validateDashboardScreening(data)); })
      .catch(reason => {
        if (active) setScreeningError(reason instanceof Error ? reason.message : "Unable to validate analytical screening.");
      })
      .finally(() => { if (active) setScreeningLoading(false); });
    return () => { active = false; };
  }, [retryKey]);
  const areasWithLST = screening?.records.filter(record =>
    typeof record.lst_mean_celsius === "number" && Number.isFinite(record.lst_mean_celsius)
  ).length ?? null;
  const areasWithPopulation = screening?.records.filter(record =>
    typeof record.population_estimate_people === "number" && Number.isFinite(record.population_estimate_people)
  ).length ?? null;
  const areasWithWeightedLST = screening?.records.filter(record =>
    typeof record.population_weighted_lst_celsius === "number" && Number.isFinite(record.population_weighted_lst_celsius)
  ).length ?? null;
  const reportStatus = screening?.overall_status.replaceAll("_", " ") ?? "Not available";
  function exportScreeningReport() {
    if (!screening) return;
    const snapshot = {
      exported_at: new Date().toISOString(),
      export_type: "read_only_screening_snapshot",
      report: screening,
      interpretation: [
        "Planning-area screening indicators are descriptive, not heat-risk classifications.",
        "Population estimates are modelled values, not census counts.",
        "Landsat land-surface temperature is not air temperature or personal heat exposure.",
        "The supplied planning areas are not confirmed equivalent to NSO census wards.",
        "Review provenance and limitations before policy or investment use.",
      ],
    };
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "blantyre-analytical-screening-report.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }
  return <>
    <div className="welcome-row"><div><div className="eyebrow">BLANTYRE · MALAWI <span className="eyebrow-line"/></div><h1>City overview</h1><p className="page-subtitle">A grounded view of urban heat adaptation priorities and evidence readiness.</p></div><button className="button button--secondary" onClick={exportScreeningReport} disabled={!screening} title={screening ? "Download the published report with provenance and limitations" : "A validated analytical report is not published"}><Download size={15}/> Export report</button></div>
    {showNotice && <div className="notice notice--info"><Info size={17}/><div><strong>{screening ? "Compiled analytical screening report available" : screeningLoading ? "Loading analytical publication" : screeningError ? "Analytical report unavailable" : "Research workspace in setup"}</strong><span>{screening ? "Overview counts reflect validated published area records. Review source provenance, support and scientific limitations before use." : screeningLoading ? "Checking the compiled report and its provenance." : screeningError ? screeningError : "Summary indicators appear only after source data passes validation."}</span></div><button aria-label="Dismiss notice" className="notice-close" onClick={() => setShowNotice(false)}><X size={15}/></button></div>}
    {!screening && !screeningLoading && <div className="api-empty"><AlertCircle size={16}/><div><strong>Screening summary unavailable</strong><span>{screeningError || "No validated report is published."}</span><button type="button" className="readiness-export" onClick={() => setRetryKey(value => value + 1)}>Retry analytical report</button></div></div>}\n    <div className="metric-grid">
      <MetricCard label="Areas with LST" value={areasWithLST === null ? "Not available" : String(areasWithLST)} unit="Valid area summaries" note="Satellite surface temperature" icon={ThermometerSun}/>
      <MetricCard label="Areas with population" value={areasWithPopulation === null ? "Not available" : String(areasWithPopulation)} unit="Modelled estimates" note="Not census counts" icon={Users}/>
      <MetricCard label="Areas with weighted LST" value={areasWithWeightedLST === null ? "Not available" : String(areasWithWeightedLST)} unit="Screening indicators" note="No priority ranking" icon={Map}/>
      <MetricCard label="Analytical status" value={reportStatus} unit={screening ? `${screening.area_count} source areas` : "No compiled report"} note="Not scientific approval" icon={ShieldCheck}/>
    </div>
    <div className="dashboard-grid">
      <section className="panel map-section"><SectionHeading title="Spatial overview" detail="Explore the geography and layers behind the analysis." action={<NavLink className="text-button" to="/heat-exposure">Open map <ChevronRight size={14}/></NavLink>}/><EmptyMap/></section>
      <section className="panel readiness-section"><SectionHeading title="Data readiness" detail="Inputs required before analysis." action={<NavLink className="text-button" to="/data">View all <ChevronRight size={14}/></NavLink>}/><DataReadiness/></section>
    </div>
    <div className="bottom-grid">
      <section className="panel principles-panel"><SectionHeading title="Decision principles" detail="How this platform frames adaptation decisions."/><div className="principle-grid"><div><span className="principle-icon blue"><ShieldCheck size={16}/></span><strong>Evidence first</strong><p>Every indicator links to its source, method and limitations.</p></div><div><span className="principle-icon green"><Users size={16}/></span><strong>Equity explicit</strong><p>Show who benefits and who carries the implementation burden.</p></div><div><span className="principle-icon amber"><Trees size={16}/></span><strong>Locally feasible</strong><p>Account for land, water, maintenance and delivery capacity.</p></div></div></section>
      <section className="panel activity-panel"><SectionHeading title="Analytical publication" detail="Current compiled screening state."/>
        {screening ? <div className="activity-empty"><div className="activity-icon"><FileCheck2 size={18}/></div><div><strong>Published screening report available</strong><p>{screening.area_count} planning areas · {reportStatus}. Source hashes and spatial readiness evidence are available in the analytical workspaces.</p><NavLink className="text-button" to="/wards">Review planning areas <ChevronRight size={14}/></NavLink></div></div> : <div className="activity-empty"><div className="activity-icon"><Activity size={18}/></div><div><strong>No compiled report published</strong><p>Validated datasets and reproducible processing outputs will appear here after the analysis pipeline completes.</p></div></div>}
      </section>
    </div>
    <p className="scientific-note"><AlertCircle size={15}/> Satellite land-surface temperature is not air temperature, indoor temperature or personal heat exposure. No measured cooling or health outcomes are reported by this workspace.</p>
  </>;
}
function WorkspacePage({ path }: { path: string }) {
  const meta = pageCopy[path] ?? pageCopy["/data"];
  const Icon = meta.icon;
  const isData = path === "/data";
  const isEvidence = path === "/evidence";
  const isMethod = path === "/methodology";
  const isAdaptation = path === "/adaptation";
  const isScenario = path === "/scenarios";
  const isEquity = path === "/equity";
  const isDecisions = path === "/decisions";
  const isMonitoring = path === "/monitoring";
  return <div className="workspace-page">
    <div className="eyebrow">{meta.eyebrow} <span className="eyebrow-line"/></div>
    <div className="workspace-title-row"><div><h1>{meta.title}</h1><p className="page-subtitle">{meta.description}</p></div><span className="page-icon"><Icon size={21}/></span></div>
    <div className="notice notice--info"><Info size={17}/><div><strong>{isData ? "Source register is being established" : isEvidence ? "Evidence tracking is being established" : isMethod ? "Methodology is version-controlled" : isAdaptation ? "Reference catalogue, not local recommendations" : isScenario ? "Scenario analysis uses user-entered assumptions" : isEquity ? "Equity calculations require reviewed source inputs"  : isDecisions ? "Decision records are versioned and auditable" : isMonitoring ? "Monitoring records distinguish plans from observed results" : "Analysis module awaiting validated inputs"}</strong><span>{isData ? "The register will show source version, spatial coverage, licensing, retrieval time and quality checks." : isAdaptation ? "Use these generic intervention checklists to identify planning, lifecycle, equity and evidence requirements. Local feasibility still needs assessment." : isScenario ? "Enter sourced indicators and explicit assumptions. Outputs are relative screening ranks, not measured cooling or health effects." : isEquity ? "Calculate seven candidate indicators with explicit provenance and quality gates. No local values are preloaded."  : isDecisions ? "Create proposed records, preserve versions and inspect the audit hash chain. Production access controls are not yet implemented." : isMonitoring ? "Register output and outcome indicators, save plans in the server database, append versioned updates and inspect the audit history." : "This module will activate once the relevant datasets and documented methods are available."}</span></div></div>
    {path === "/adaptation" ? <><InterventionLibrary/><FeasibilityWorkbench/></> : path === "/scenarios" ? <ScenarioWorkbench/> : isData ? <><DatasetRegister/><SourceProvenanceWorkbench/><DataQualityWorkbench/><DataArtifactIntakeWorkbench/></>
      : isEvidence ? <EvidenceLibrary/>
      : isEquity ? <EquityAssessmentWorkbench/>
      : isDecisions ? <DecisionLogWorkbench/>
      : isMonitoring ? <InterventionMonitoringWorkbench/>
      : isMethod ? <><div className="method-grid"><article className="panel method-card"><span className="method-number">01</span><h3>Indicator construction</h3><p>Document input data, spatial resolution, transformations, masking and aggregation.</p><StatusPill status="pending">Specification in progress</StatusPill></article><article className="panel method-card"><span className="method-number">02</span><h3>Feasibility screening</h3><p>Assess land control, water, maintenance, infrastructure and delivery responsibility.</p><StatusPill status="pending">Specification in progress</StatusPill></article><article className="panel method-card"><span className="method-number">03</span><h3>Equity and uncertainty</h3><p>Test distributional outcomes and ranking sensitivity under explicit assumptions.</p><StatusPill status="pending">Specification in progress</StatusPill></article></div><section className="panel method-formula-panel"><h2>Spatial indicator definitions</h2><p>These definitions describe the analytical fields exposed by the spatial workspaces. A value appears only after a compiled report passes the API's structural and boundary-provenance checks.</p><div className="method-formula-grid"><div><strong>Land-surface temperature</strong><span>Derived from Landsat Collection 2 Level-2 surface-temperature products after applying the documented scale and offset.</span><span>Cloud, cloud-shadow, cirrus and invalid pixels are excluded using quality flags.</span><span>Area summaries describe satellite-observed surface conditions, not air or personal heat exposure.</span></div><div><strong>Population estimates</strong><span>WorldPop gridded estimates are aggregated over the selected analysis geometry.</span><span>Values are modelled estimates, not enumerated census counts.</span><span>Population support and valid-cell coverage must accompany the reported estimate.</span></div></div><div className="method-formula-grid"><div><strong>Population-weighted LST</strong><span>Σ (valid pixel LST × population weight) ÷ Σ population weights over eligible pixels.</span><span>The denominator includes only pixels with valid LST and usable population support.</span></div><div><strong>Missing and partial support</strong><span>Missing raster values stay missing. They are not converted to zero.</span><span>Low coverage or incomplete population support requires review before interpretation.</span></div></div><p className="method-caveat">A technically valid output does not establish local representativeness, boundary authority or policy suitability. The 26-polygon 2018 source geography is not confirmed as equivalent to the 23 NSO census wards.</p><a className="method-doc-link" href="https://github.com/MkandawireChico/urban-heat-intelligence/blob/delivery/analytical-screening-api-ui/docs/GEOSPATIAL_PROCESSING.md" target="_blank" rel="noreferrer">Read the geospatial processing protocol</a></section>
      <section className="panel method-formula-panel"><h2>Current scenario screening method</h2><p>For each intervention option, the engine combines declared indicator components using the weights entered by the user.</p><div className="method-formula">S = Σ (weight × component score) ÷ Σ weights</div><div className="method-formula-grid"><div><strong>Exposure components</strong><span>Heat exposure × assumed benefit potential</span><span>Population exposure × assumed benefit potential</span><span>Social vulnerability × assumed benefit potential</span></div><div><strong>Delivery components</strong><span>Feasibility score</span><span>Co-benefit score</span><span>Evidence confidence is reported separately</span></div></div><div className="method-formula-grid"><div><strong>Lifecycle cost</strong><span>Capital cost + annual maintenance × selected years</span></div><div><strong>Sensitivity summary</strong><span>Best, worst and mean rank across named scenarios</span><span>Top-rank count, not a probability</span></div></div><p className="method-caveat">The index is a screening aid. It is not a measured cooling effect, health benefit, causal estimate or budget recommendation. Current lifecycle cost is undiscounted and excludes unentered cost categories.</p><a className="method-doc-link" href="https://github.com/MkandawireChico/urban-heat-intelligence/blob/delivery/analytical-screening-api-ui/docs/SCENARIO_SENSITIVITY.md" target="_blank" rel="noreferrer">Read the full scenario method</a></section></>
      : path === "/heat-exposure" ? <SpatialIndicatorsWorkbench mode="heat"/> : path === "/population" ? <SpatialIndicatorsWorkbench mode="population"/> : path === "/wards" ? <WardProfiles/> : <section className="panel empty-state-panel"><div className="large-empty-icon"><Icon size={25}/></div><h2>Analysis will be available after data validation</h2><p>We will not populate this workspace with invented measurements or simulated results presented as observations.</p><div className="empty-state-checks"><span><Check size={14}/> Source provenance</span><span><Check size={14}/> Quality checks</span><span><Check size={14}/> Reproducible processing</span></div></section>}
  </div>;
}
function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const groups = ["WORKSPACE", "PLANNING", "GOVERNANCE", "ADMINISTRATION"];
  const { isPlatformAdmin } = useAuth();
  return <>
    {open && <button className="mobile-backdrop" aria-label="Close navigation" onClick={onClose}/>}
    <aside className={open ? "sidebar sidebar--open" : "sidebar"}>
      <div className="brand"><div className="brand-mark"><ThermometerSun size={20}/></div><div className="brand-copy"><strong>Urban Heat</strong><span>INTELLIGENCE</span></div><button className="sidebar-close" onClick={onClose} aria-label="Close menu"><X size={18}/></button></div>
      <div className="city-switcher"><div className="city-avatar">B</div><div><strong>Blantyre</strong><span>Malawi · Study area</span></div><ChevronDown size={15}/></div>
      <nav className="side-nav" aria-label="Main navigation">{groups.filter(group => group !== "ADMINISTRATION" || isPlatformAdmin).map(group => <div className="nav-group" key={group}><div className="nav-label">{group}</div>{navItems.filter(item => item.group === group && (group !== "ADMINISTRATION" || isPlatformAdmin)).map(item => {const Icon = item.icon;return <NavLink key={item.path} to={item.path} end={item.path === "/"} onClick={onClose} className={({isActive}) => isActive ? "nav-link nav-link--active" : "nav-link"}><Icon size={17}/><span>{item.label}</span>{item.path === "/data" && <span className="nav-indicator"/>}</NavLink>})}</div>)}</nav>
      <div className="sidebar-bottom"><div className="support-card"><div className="support-icon"><Sparkles size={16}/></div><strong>Planning with evidence</strong><p>Transparent methods. Local context. Equitable decisions.</p><NavLink to="/methodology" onClick={onClose}>Explore methodology <ChevronRight size={13}/></NavLink></div><div className="profile-row"><div className="profile-avatar">UH</div><div><strong>Research workspace</strong><span>Development environment</span></div><Settings2 size={16}/></div></div>
    </aside>
  </>;
}

function AuthControls() {
  const { session, user, roles, isPlatformAdmin, loading, signIn, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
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
    setError("");
    try {
      await signOut();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-out failed.");
    }
  }

  if (loading) return <span className="auth-loading">Checking account…</span>;
  if (session) return <div className="auth-controls">
    <div className="auth-account"><strong>{user?.email ?? "Signed in"}</strong><span>{isPlatformAdmin ? "Platform administrator" : roles.length ? roles.join(" · ") : "No artifact review role"}</span></div>
    <button type="button" className="auth-button" onClick={handleSignOut}>Sign out</button>
    {error && <span className="auth-inline-error" role="alert">{error}</span>}
  </div>;

  return <div className="auth-controls">
    <button type="button" className="auth-button" onClick={() => { setOpen(value => !value); setError(""); }}>Sign in</button>
    {open && <form className="auth-popover" onSubmit={handleSignIn}>
      <strong>UHI account sign-in</strong>
      <label>Email<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)}/></label>
      <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)}/></label>
      {error && <p role="alert">{error}</p>}
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></div>
    </form>}
  </div>;
}

function App() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [search, setSearch] = useState("");
  const location = useLocation();
  const title = useMemo(() => navItems.find(item => item.path === location.pathname)?.label ?? "Overview", [location.pathname]);
  return <div className="app-shell">
    <Sidebar open={mobileOpen} onClose={() => setMobileOpen(false)}/>
    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={20}/></button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={13}/><strong>{title}</strong></div></div><div className="topbar-actions"><label className="search-box"><Search size={15}/><input aria-label="Search workspace" placeholder="Search workspace" value={search} onChange={e => setSearch(e.target.value)}/><kbd>⌘ K</kbd></label><span className="topbar-divider"/><button className="help-button" aria-label="Help centre coming soon" title="Help centre coming soon" disabled><CircleHelp size={18}/></button><AuthControls/></div></header>
      <div className="content-area"><Routes><Route path="/" element={<Dashboard/>}/><Route path="/admin/reviewers" element={<ReviewerAccessAdmin/>}/><Route path="/admin/invitations" element={<InvitationAdmin/>}/><Route path="/admin/governance" element={<AdminGovernance/>}/><Route path="/admin/audit" element={<AdminAuditWorkspace/>}/>{Object.keys(pageCopy).map(path => <Route key={path} path={path} element={<WorkspacePage path={path}/>}/>)}</Routes></div>
      <footer className="app-footer"><span>URBAN HEAT INTELLIGENCE <span className="footer-dot">·</span> DEVELOPMENT BUILD</span><span><span className="footer-status-dot"/> Geospatial processing pipeline pending</span></footer>
    </main>
  </div>;
}
export default App;
