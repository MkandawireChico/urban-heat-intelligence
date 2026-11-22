import { useEffect, useMemo, useState } from "react";
import { AlertCircle, ClipboardCheck, Leaf, Search, ShieldCheck } from "lucide-react";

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
  return <div className="intervention-detail"><h4>{title}</h4><ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul></div>;
}

export default function InterventionLibrary() {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/interventions`)
      .then(response => {
        if (!response.ok) throw new Error("Intervention catalogue request failed");
        return response.json() as Promise<Catalogue>;
      })
      .then(data => { if (active) setCatalogue(data); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);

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

  if (failed) return <section className="panel intervention-state"><AlertCircle size={20}/><h2>Intervention catalogue unavailable</h2><p>The API did not return the reference catalogue. No local recommendations have been generated.</p></section>;
  if (!catalogue) return <section className="panel intervention-state">Loading intervention reference catalogue…</section>;

  return <section className="panel intervention-library">
    <div className="intervention-library-heading"><div><h2>Intervention reference library</h2><p>Planning considerations for adaptation measures. These are reference options, not approved projects.</p></div><span className="intervention-count"><Leaf size={14}/>{catalogue.interventions.length} intervention types</span></div>
    <div className="intervention-notice"><ShieldCheck size={16}/><span>{catalogue.notice}</span></div>
    <div className="intervention-toolbar">
      <label className="intervention-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search interventions and requirements" aria-label="Search intervention catalogue"/></label>
      <label className="intervention-category"><span>Category</span><select value={category} onChange={event => setCategory(event.target.value)}><option value="all">All categories</option>{categories.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
    </div>
    <div className="intervention-grid">{filtered.map(item => <article className="intervention-card" key={item.intervention_id}>
      <div className="intervention-card-top"><span className="intervention-category-label">{item.category}</span><span className="intervention-id">{item.intervention_id}</span></div>
      <h3>{item.name}</h3><p className="intervention-description">{item.description}</p>
      <div className="intervention-card-summary"><span><ClipboardCheck size={13}/> {item.planning_requirements.length} planning checks</span><span>{item.lifecycle_obligations.length} lifecycle duties</span></div>
      <button className="intervention-expand" onClick={() => setExpanded(expanded === item.intervention_id ? null : item.intervention_id)} aria-expanded={expanded === item.intervention_id}>{expanded === item.intervention_id ? "Hide planning details" : "View planning details"}<span>{expanded === item.intervention_id ? "−" : "+"}</span></button>
      {expanded === item.intervention_id && <div className="intervention-details">
        <DetailList title="Planning requirements" items={item.planning_requirements}/>
        <DetailList title="Lifecycle obligations" items={item.lifecycle_obligations}/>
        <DetailList title="Equity considerations" items={item.equity_considerations}/>
        <DetailList title="Evidence required before appraisal" items={item.evidence_requirements}/>
        <DetailList title="Suggested monitoring indicators" items={item.monitoring_indicators}/>
        <DetailList title="Limitations" items={item.limitations}/>
      </div>}
    </article>)}</div>
    {filtered.length === 0 && <div className="intervention-empty">No intervention types match the current filters.</div>}
    <div className="intervention-footer">Showing {filtered.length} of {catalogue.interventions.length} reference options. No cost or cooling-effect estimates are supplied.</div>
  </section>;
}
