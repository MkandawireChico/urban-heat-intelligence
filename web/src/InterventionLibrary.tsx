import { useEffect, useMemo, useState } from "react";
import { AlertCircle, ClipboardCheck, Leaf, Search } from "lucide-react";

type Intervention = {
  intervention_id: string;
  name: string;
  category: string;
  description: string;
  planning_requirements: string[];
  lifecycle_obligations: string[];
  equity_considerations: string[];
  evidence_requirements: string[];
  monitoring_indicators: string[];
  limitations: string[];
};
type Catalogue = {
  schema_version: string;
  status: "reference_catalogue";
  notice: string;
  interventions: Intervention[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function DetailList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return <section className="intervention-detail" aria-label={title}>
    <h4>{title}</h4>
    <ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
  </section>;
}

function validateCatalogue(value: unknown): Catalogue {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("The intervention catalogue returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    typeof payload.schema_version !== "string" || !payload.schema_version.trim() ||
    payload.status !== "reference_catalogue" ||
    typeof payload.notice !== "string" || !payload.notice.trim() ||
    !Array.isArray(payload.interventions)
  ) throw new Error("The intervention catalogue is missing its version, status or interpretation notice.");

  const ids = payload.interventions.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Intervention record ${index + 1} is invalid.`);
    }
    const item = entry as Record<string, unknown>;
    const textFields = ["intervention_id", "name", "category", "description"];
    const listFields = ["planning_requirements", "lifecycle_obligations", "equity_considerations", "evidence_requirements", "monitoring_indicators", "limitations"];
    if (
      textFields.some(key => typeof item[key] !== "string" || !(item[key] as string).trim()) ||
      listFields.some(key => !Array.isArray(item[key]) || !(item[key] as unknown[]).every(value => typeof value === "string"))
    ) throw new Error(`Intervention record ${index + 1} has incomplete or invalid fields.`);
    return (item.intervention_id as string).trim();
  });
  if (new Set(ids).size !== ids.length) {
    throw new Error("The intervention catalogue contains duplicate intervention IDs.");
  }
  return payload as unknown as Catalogue;
}

export default function InterventionLibrary() {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setFailed(false);
    setCatalogue(null);
    fetch(`${API_BASE}/api/v1/interventions`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error("Intervention catalogue request failed");
        return response.json() as Promise<Catalogue>;
      })
      .then(data => { if (active) setCatalogue(validateCatalogue(data)); })
      .catch(() => { if (active && !controller.signal.aborted) setFailed(true); });
    return () => {
      active = false;
      controller.abort();
    };
  }, [retryKey]);

  const categories = useMemo(
    () => [...new Set(catalogue?.interventions.map(item => item.category) ?? [])].sort(),
    [catalogue],
  );
  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return (catalogue?.interventions ?? []).filter(item => {
      const matchesCategory = category === "all" || item.category === category;
      const text = [item.name, item.category, item.description, ...item.planning_requirements].join(" ").toLowerCase();
      return matchesCategory && (!normalized || text.includes(normalized));
    });
  }, [catalogue, query, category]);

  if (failed) return <section className="panel intervention-state" role="alert"><AlertCircle size={20}/><h2>Adaptation measures could not be loaded</h2><p>The adaptation measures catalogue is temporarily unavailable.</p><button type="button" className="button button--secondary" onClick={() => setRetryKey(value => value + 1)}>Retry catalogue</button></section>;
  if (!catalogue) return <section className="panel intervention-state" role="status" aria-live="polite">Loading adaptation measures…</section>;

  return <section className="panel intervention-library" aria-busy={!catalogue}>
    <div className="intervention-library-heading"><div><h2>Adaptation measures</h2><p>Review each measure's delivery requirements, costs, maintenance needs and evidence requirements.</p></div><span className="intervention-count"><Leaf size={14}/>{catalogue.interventions.length} intervention types</span></div>
    <p className="intervention-notice">{catalogue.notice}</p>
    <div className="intervention-toolbar">
      <label className="intervention-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search interventions and requirements" aria-label="Search intervention catalogue"/></label>
      <label className="intervention-category"><span>Category</span><select value={category} onChange={event => setCategory(event.target.value)}><option value="all">All categories</option>{categories.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
    </div>
    <div className="intervention-results" role="status" aria-live="polite">
      Showing {filtered.length} of {catalogue.interventions.length} intervention types
    </div>
    <div className="intervention-grid">{filtered.map(item => <article className="intervention-card" key={item.intervention_id}>
      <div className="intervention-card-top"><span className="intervention-category-label">{item.category}</span><span className="intervention-id">{item.intervention_id}</span></div>
      <h3>{item.name}</h3><p className="intervention-description">{item.description}</p>
      <div className="intervention-card-summary"><span><ClipboardCheck size={13}/> {item.planning_requirements.length} planning checks</span><span>{item.lifecycle_obligations.length} lifecycle duties</span></div>
      <button type="button" className="intervention-expand" onClick={() => setExpanded(expanded === item.intervention_id ? null : item.intervention_id)} aria-expanded={expanded === item.intervention_id} aria-controls={`intervention-details-${item.intervention_id}`}>{expanded === item.intervention_id ? "Hide planning details" : "View planning details"}<span aria-hidden="true">{expanded === item.intervention_id ? "−" : "+"}</span></button>
      {expanded === item.intervention_id && <div className="intervention-details" id={`intervention-details-${item.intervention_id}`}>
        <DetailList title="Planning requirements" items={item.planning_requirements}/>
        <DetailList title="Lifecycle obligations" items={item.lifecycle_obligations}/>
        <DetailList title="Equity considerations" items={item.equity_considerations}/>
        <DetailList title="Evidence required before appraisal" items={item.evidence_requirements}/>
        <DetailList title="Suggested monitoring indicators" items={item.monitoring_indicators}/>
        <DetailList title="Limitations" items={item.limitations}/>
      </div>}
    </article>)}</div>
    {filtered.length === 0 && <div className="intervention-empty">No intervention types match the current filters.</div>}
  </section>;
}
