import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useEffect, useRef, useState } from "react";
import { AlertCircle, Download, FileJson, Plus, Play, RotateCcw, SlidersHorizontal, Trash2 } from "lucide-react";

type DraftArea = { area_id: string; name: string; heat_exposure: string; population_exposure: string; social_vulnerability: string; data_confidence: string; source_reference: string; source_date: string; transformation_note: string };
type DraftOption = { option_id: string; area_id: string; intervention_type: string; capital_cost: string; annual_maintenance_cost: string; benefit_potential: string; feasibility: string; co_benefit: string; cost_source: string; assumption_rationale: string };
type DraftWeights = { heat: string; population: string; vulnerability: string; feasibility: string; co_benefit: string };
type DraftScenario = { scenario_id: string; weights: DraftWeights };
type ResultItem = { option_id: string; area_id: string; intervention_type: string; evidence_confidence: number; scenario_ranks: Record<string, number>; scenario_scores: Record<string, number>; best_rank: number; worst_rank: number; mean_rank: number; top_rank_count: number; lifecycle_cost: number };
type ResultPayload = { status: "scenario_estimate"; method_notice: string; scenario_count: number; maintenance_years: number; cost_unit: string; results: ResultItem[] };
type DecisionRecord = {
  decision_id: string;
  title: string;
  status: string;
  method: { description: string; version: string; parameters: Record<string, unknown>; software_version?: string; analysis_run_id?: string };
  assumptions: { assumption_id: string; description: string; origin: string; validation_status: string; owner: string; [key: string]: unknown }[];
  uncertainty: string[];
  [key: string]: unknown;
};
type DecisionEnvelope = { decision_id: string; version: number; record_hash: string; record: DecisionRecord };


function validateDecisionEnvelope(value: unknown, expectedId?: string, minimumVersion?: number): DecisionEnvelope {
  if (typeof value !== "object" || value === null) throw new Error("The decision register returned an invalid record.");
  const envelope = value as Record<string, unknown>;
  const record = envelope.record;
  if (
    typeof envelope.decision_id !== "string" || !envelope.decision_id.trim() ||
    (expectedId !== undefined && envelope.decision_id !== expectedId) ||
    !Number.isInteger(envelope.version) || (envelope.version as number) < 1 ||
    (minimumVersion !== undefined && (envelope.version as number) < minimumVersion) ||
    typeof envelope.record_hash !== "string" || !/^[a-f0-9]{64}$/i.test(envelope.record_hash) ||
    typeof record !== "object" || record === null ||
    (record as Record<string, unknown>).decision_id !== envelope.decision_id ||
    typeof (record as Record<string, unknown>).title !== "string" ||
    typeof (record as Record<string, unknown>).status !== "string"
  ) throw new Error("A decision record response failed identity, version or integrity-field validation.");
  return envelope as unknown as DecisionEnvelope;
}

function validateDecisionRegister(value: unknown): DecisionEnvelope[] {
  if (!Array.isArray(value)) throw new Error("The decision register response must be a list.");
  const records = value.map(item => validateDecisionEnvelope(item));
  if (new Set(records.map(item => item.decision_id)).size !== records.length) {
    throw new Error("The decision register returned duplicate decision IDs.");
  }
  return records;
}

function validateScenarioResult(
  value: unknown,
  expected: {
    optionIds: string[];
    areaByOption: Record<string, string>;
    interventionByOption: Record<string, string>;
    scenarioIds: string[];
    lifecycleCostByOption: Record<string, number>;
    maintenanceYears: number;
    costUnit: string;
  },
): ResultPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("The scenario API returned an invalid response.");
  }
  const candidate = value as Record<string, unknown>;
  if (
    candidate.status !== "scenario_estimate" ||
    typeof candidate.method_notice !== "string" ||
    !Number.isInteger(candidate.scenario_count) ||
    (candidate.scenario_count as number) < 1 ||
    !Number.isInteger(candidate.maintenance_years) ||
    typeof candidate.cost_unit !== "string" ||
    !Array.isArray(candidate.results)
  ) {
    throw new Error("The scenario API response is missing required summary fields.");
  }
  const results = candidate.results.map((entry, index): ResultItem => {
    if (typeof entry !== "object" || entry === null) {
      throw new Error(`Scenario result row ${index + 1} is invalid.`);
    }
    const item = entry as Record<string, unknown>;
    const finite = (key: string): number => {
      const number = item[key];
      if (typeof number !== "number" || !Number.isFinite(number)) {
        throw new Error(`Scenario result row ${index + 1} has an invalid ${key}.`);
      }
      return number;
    };
    const ranks = item.scenario_ranks;
    const scores = item.scenario_scores;
    if (
      typeof item.option_id !== "string" || !item.option_id.trim() ||
      typeof item.area_id !== "string" || !item.area_id.trim() ||
      typeof item.intervention_type !== "string" ||
      typeof ranks !== "object" || ranks === null || Array.isArray(ranks) ||
      typeof scores !== "object" || scores === null || Array.isArray(scores)
    ) {
      throw new Error(`Scenario result row ${index + 1} has invalid identifiers or scenario maps.`);
    }
    const rankMap = ranks as Record<string, unknown>;
    const scoreMap = scores as Record<string, unknown>;
    for (const [name, rank] of Object.entries(rankMap)) {
      if (!name || typeof rank !== "number" || !Number.isInteger(rank) || rank < 1) {
        throw new Error(`Scenario result row ${index + 1} contains an invalid rank.`);
      }
    }
    for (const [name, score] of Object.entries(scoreMap)) {
      if (!name || typeof score !== "number" || !Number.isFinite(score)) {
        throw new Error(`Scenario result row ${index + 1} contains an invalid score.`);
      }
    }
    if (
      Object.keys(rankMap).length !== candidate.scenario_count ||
      Object.keys(scoreMap).length !== candidate.scenario_count ||
      Object.keys(rankMap).some(name => !(name in scoreMap))
    ) {
      throw new Error(`Scenario result row ${index + 1} does not match the declared scenario count.`);
    }
    const evidenceConfidence = finite("evidence_confidence");
    if (evidenceConfidence < 0 || evidenceConfidence > 1) {
      throw new Error(`Scenario result row ${index + 1} has evidence confidence outside 0–1.`);
    }
    const bestRank = finite("best_rank");
    const worstRank = finite("worst_rank");
    if (!Number.isInteger(bestRank) || !Number.isInteger(worstRank) || bestRank < 1 || worstRank < bestRank) {
      throw new Error(`Scenario result row ${index + 1} has an invalid rank range.`);
    }
    const meanRank = finite("mean_rank");
    const topRankCount = finite("top_rank_count");
    const lifecycleCost = finite("lifecycle_cost");
    if (meanRank < bestRank || meanRank > worstRank) {
      throw new Error(`Scenario result row ${index + 1} has a mean rank outside its rank range.`);
    }
    if (!Number.isInteger(topRankCount) || topRankCount < 0 || topRankCount > candidate.scenario_count) {
      throw new Error(`Scenario result row ${index + 1} has an invalid top-rank count.`);
    }
    if (lifecycleCost < 0) {
      throw new Error(`Scenario result row ${index + 1} has a negative lifecycle cost.`);
    }
    return {
      option_id: item.option_id,
      area_id: item.area_id,
      intervention_type: item.intervention_type,
      evidence_confidence: evidenceConfidence,
      scenario_ranks: rankMap as Record<string, number>,
      scenario_scores: scoreMap as Record<string, number>,
      best_rank: bestRank,
      worst_rank: worstRank,
      mean_rank: meanRank,
      top_rank_count: topRankCount,
      lifecycle_cost: lifecycleCost,
    };
  });
  if (new Set(results.map(item => item.option_id)).size !== results.length) {
    throw new Error("The scenario API returned duplicate intervention option IDs.");
  }
  if (
    results.length !== expected.optionIds.length ||
    expected.optionIds.some(id => !results.some(item => item.option_id === id)) ||
    results.some(item =>
      item.area_id !== expected.areaByOption[item.option_id] ||
      item.intervention_type !== expected.interventionByOption[item.option_id]
    )
  ) {
    throw new Error("The scenario API returned options or planning areas different from the submitted request.");
  }
  if (
    candidate.maintenance_years !== expected.maintenanceYears ||
    candidate.cost_unit !== expected.costUnit
  ) {
    throw new Error("The scenario API summary does not match the submitted maintenance period or cost unit.");
  }
  const expectedScenarioIds = [...expected.scenarioIds].sort();
  for (const item of results) {
    const rankIds = Object.keys(item.scenario_ranks).sort();
    const scoreIds = Object.keys(item.scenario_scores).sort();
    if (
      rankIds.length !== expectedScenarioIds.length ||
      scoreIds.length !== expectedScenarioIds.length ||
      rankIds.some((id, index) => id !== expectedScenarioIds[index]) ||
      scoreIds.some((id, index) => id !== expectedScenarioIds[index])
    ) {
      throw new Error(`Scenario result for option ${item.option_id} does not match the submitted scenario names.`);
    }
    if (Object.values(item.scenario_scores).some(score => score < 0 || score > 1)) {
      throw new Error(`Scenario result for option ${item.option_id} contains a score outside 0–1.`);
    }
    const ranks = Object.values(item.scenario_ranks);
    if (
      item.best_rank !== Math.min(...ranks) ||
      item.worst_rank !== Math.max(...ranks) ||
      Math.abs(item.mean_rank - (ranks.reduce((sum, rank) => sum + rank, 0) / ranks.length)) > 0.0050001 ||
      item.top_rank_count !== ranks.filter(rank => rank === 1).length ||
      Math.abs(item.lifecycle_cost - expected.lifecycleCostByOption[item.option_id]) >
        Math.max(1e-9, Math.abs(expected.lifecycleCostByOption[item.option_id]) * 1e-12)
    ) {
      throw new Error(`Scenario summary for option ${item.option_id} is inconsistent with its detailed results or submitted costs.`);
    }
  }
  for (const scenarioId of expectedScenarioIds) {
    const ranks = results.map(item => item.scenario_ranks[scenarioId]);
    if (
      new Set(ranks).size !== results.length ||
      ranks.some(rank => rank < 1 || rank > results.length)
    ) {
      throw new Error(`Scenario ${scenarioId} does not contain one unique rank per intervention option.`);
    }
  }
  return {
    status: "scenario_estimate",
    method_notice: candidate.method_notice,
    scenario_count: candidate.scenario_count as number,
    maintenance_years: candidate.maintenance_years as number,
    cost_unit: candidate.cost_unit,
    results,
  };
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const emptyArea = (): DraftArea => ({ area_id: "", name: "", heat_exposure: "", population_exposure: "", social_vulnerability: "", data_confidence: "", source_reference: "", source_date: "", transformation_note: "" });
const emptyOption = (): DraftOption => ({ option_id: "", area_id: "", intervention_type: "", capital_cost: "", annual_maintenance_cost: "", benefit_potential: "", feasibility: "", co_benefit: "", cost_source: "", assumption_rationale: "" });
const equalWeights = (): DraftWeights => ({ heat: "0.2", population: "0.2", vulnerability: "0.2", feasibility: "0.2", co_benefit: "0.2" });
const emptyScenario = (id: string): DraftScenario => ({ scenario_id: id, weights: equalWeights() });
const numberValue = (value: string, label: string): number => {
  if (value.trim() === "") throw new Error(`Enter ${label}.`);
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) throw new Error(`${label} must be a finite number.`);
  return parsed;
};
const boundedValue = (value: string, label: string): number => {
  const parsed = numberValue(value, label);
  if (parsed < 0 || parsed > 1) throw new Error(`${label} must be between 0 and 1.`);
  return parsed;
};
const nonNegativeValue = (value: string, label: string): number => {
  const parsed = numberValue(value, label);
  if (parsed < 0) throw new Error(`${label} must be zero or greater.`);
  return parsed;
};

function NumberField({ label, value, onChange, min, max, step = "any" }: { label: string; value: string; onChange: (value: string) => void; min?: number; max?: number; step?: string }) {
  return <label className="scenario-field"><span>{label}</span><input type="number" min={min} max={max} step={step} value={value} onChange={event => onChange(event.target.value)} required/></label>;
}

export default function ScenarioWorkbench() {
  const [areas, setAreas] = useState<DraftArea[]>([emptyArea()]);
  const [options, setOptions] = useState<DraftOption[]>([emptyOption(), emptyOption()]);
  const [scenarios, setScenarios] = useState<DraftScenario[]>([emptyScenario("baseline"), emptyScenario("alternative")]);
  const [maintenanceYears, setMaintenanceYears] = useState("5");
  const [costUnit, setCostUnit] = useState("user-defined units");
  const [result, setResult] = useState<ResultPayload | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [requestSnapshot, setRequestSnapshot] = useState<Record<string, unknown> | null>(null);
  const [decisionRecords, setDecisionRecords] = useState<DecisionEnvelope[]>([]);
  const [decisionRegisterError, setDecisionRegisterError] = useState("");
  const [decisionRegisterLoading, setDecisionRegisterLoading] = useState(false);
  const decisionRegisterRequestId = useRef(0);
  const decisionRegisterController = useRef<AbortController | null>(null);
  const scenarioRequestId = useRef(0);
  const scenarioController = useRef<AbortController | null>(null);
  const attachInFlight = useRef(false);
  const [selectedDecisionId, setSelectedDecisionId] = useState("");
  const [attaching, setAttaching] = useState(false);
  const [attachMessage, setAttachMessage] = useState("");

  async function loadDecisionRecords() {
    decisionRegisterController.current?.abort();
    const controller = new AbortController();
    decisionRegisterController.current = controller;
    const requestId = ++decisionRegisterRequestId.current;
    setDecisionRegisterLoading(true);
    setDecisionRegisterError("");
    setDecisionRecords([]);
    setSelectedDecisionId("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions`, { signal: controller.signal });
      if (!response.ok) throw new Error("Decision register unavailable. Retry after the API recovers.");
      const body = await response.json() as unknown;
      const loadedRecords = validateDecisionRegister(body);
      if (requestId === decisionRegisterRequestId.current) setDecisionRecords(loadedRecords);
    } catch (caught) {
      if (!controller.signal.aborted && requestId === decisionRegisterRequestId.current) {
        setDecisionRegisterError(caught instanceof Error ? caught.message : "Unable to load decision records.");
      }
    } finally {
      if (decisionRegisterController.current === controller) decisionRegisterController.current = null;
      if (requestId === decisionRegisterRequestId.current) setDecisionRegisterLoading(false);
    }
  }

  useEffect(() => {
    void loadDecisionRecords();
    return () => {
      decisionRegisterRequestId.current += 1;
      scenarioRequestId.current += 1;
      decisionRegisterController.current?.abort();
      scenarioController.current?.abort();
    };
  }, []);

  const attachableDecisions = decisionRecords.filter(item =>
    ["proposed", "evidence_review", "on_hold", "reviewed"].includes(item.record.status)
  );

  function invalidateScenarioResult() {
    scenarioRequestId.current += 1;
    scenarioController.current?.abort();
    scenarioController.current = null;
    setLoading(false);
    setResult(null);
    setRequestSnapshot(null);
    setError("");
    if (result || requestSnapshot) {
      setAttachMessage("Inputs changed. Run the comparison again before exporting or attaching results.");
    }
  }

  const updateArea = (index: number, key: keyof DraftArea, value: string) => {
    invalidateScenarioResult();
    setAreas(current => current.map((item, i) => i === index ? { ...item, [key]: value } : item));
  };
  const updateOption = (index: number, key: keyof DraftOption, value: string) => {
    invalidateScenarioResult();
    setOptions(current => current.map((item, i) => i === index ? { ...item, [key]: value } : item));
  };
  const updateScenario = (index: number, key: keyof DraftWeights, value: string) => {
    invalidateScenarioResult();
    setScenarios(current => current.map((item, i) => i === index ? { ...item, weights: { ...item.weights, [key]: value } } : item));
  };

  async function runScenario(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    scenarioController.current?.abort();
    const controller = new AbortController();
    scenarioController.current = controller;
    const requestId = ++scenarioRequestId.current;
    setLoading(true); setError(""); setResult(null); setRequestSnapshot(null);
    try {
      const areaIds = areas.map(area => area.area_id.trim());
      if (areaIds.some(id => !id)) throw new Error("Enter an ID for every planning area.");
      if (new Set(areaIds).size !== areaIds.length) throw new Error("Planning area IDs must be unique.");

      const optionIds = options.map(option => option.option_id.trim());
      if (optionIds.some(id => !id)) throw new Error("Enter an ID for every intervention option.");
      if (new Set(optionIds).size !== optionIds.length) throw new Error("Intervention option IDs must be unique.");
      if (options.some(option => !areaIds.includes(option.area_id.trim()))) {
        throw new Error("Every intervention option must reference a planning area that is still in the form.");
      }

      const scenarioIds = scenarios.map(scenario => scenario.scenario_id.trim());
      if (scenarioIds.some(id => !id)) throw new Error("Enter a name for every weighting scenario.");
      if (new Set(scenarioIds).size !== scenarioIds.length) throw new Error("Weighting scenario names must be unique.");
      for (const scenario of scenarios) {
        const weights = Object.entries(scenario.weights).map(([key, value]) => numberValue(value, `${scenario.scenario_id} ${key} weight`));
        if (weights.some(weight => weight < 0)) throw new Error(`Weights in ${scenario.scenario_id} must be zero or greater.`);
        if (weights.every(weight => weight === 0)) throw new Error(`At least one weight in ${scenario.scenario_id} must be greater than zero.`);
      }
      const years = numberValue(maintenanceYears, "maintenance years");
      if (!Number.isInteger(years) || years < 0 || years > 50) {
        throw new Error("Maintenance years must be a whole number from 0 to 50.");
      }
      const payload = {
        planning_areas: areas.map(area => ({
          area_id: area.area_id.trim(), name: area.name.trim(),
          heat_exposure: boundedValue(area.heat_exposure, "heat exposure"),
          population_exposure: boundedValue(area.population_exposure, "population exposure"),
          social_vulnerability: boundedValue(area.social_vulnerability, "social vulnerability"),
          data_confidence: boundedValue(area.data_confidence, "data confidence"),
        })),
        input_provenance: {
          planning_areas: areas.map(area => ({ area_id: area.area_id.trim(), source_reference: area.source_reference.trim(), source_date: area.source_date.trim(), transformation_note: area.transformation_note.trim() })),
          intervention_options: options.map(option => ({ option_id: option.option_id.trim(), cost_source: option.cost_source.trim(), assumption_rationale: option.assumption_rationale.trim() })),
          notice: "Provenance fields are analyst-entered declarations. The application does not independently verify source documents or assumptions.",
        },
        options: options.map(option => ({
          option_id: option.option_id.trim(), area_id: option.area_id.trim(), intervention_type: option.intervention_type.trim(),
          capital_cost: nonNegativeValue(option.capital_cost, "capital cost"),
          annual_maintenance_cost: nonNegativeValue(option.annual_maintenance_cost, "annual maintenance cost"),
          benefit_potential: boundedValue(option.benefit_potential, "assumed benefit potential"),
          feasibility: boundedValue(option.feasibility, "feasibility"),
          co_benefit: boundedValue(option.co_benefit, "co-benefit"),
        })),
        scenarios: Object.fromEntries(scenarios.map(scenario => [scenario.scenario_id.trim(), {
          heat: numberValue(scenario.weights.heat, "heat weight"),
          population: numberValue(scenario.weights.population, "population weight"),
          vulnerability: numberValue(scenario.weights.vulnerability, "vulnerability weight"),
          feasibility: numberValue(scenario.weights.feasibility, "feasibility weight"),
          co_benefit: numberValue(scenario.weights.co_benefit, "co-benefit weight"),
        }])),
        maintenance_years: years,
        cost_unit: costUnit.trim() || "user-defined units",
      };
      const response = await authenticatedFetch(`${API_BASE}/api/v1/scenarios/rank-sensitivity`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
        signal: controller.signal,
      });
      const body = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof body === "object" && body !== null
          ? (body as { detail?: string | Array<{ msg?: string }> }).detail
          : undefined;
        const message = Array.isArray(detail)
          ? detail.map(item => item.msg ?? "Invalid input").join(" ")
          : detail;
        throw new Error(message ?? "Scenario analysis request failed.");
      }
      const expected = {
        optionIds,
        areaByOption: Object.fromEntries(payload.options.map(option => [option.option_id, option.area_id])),
        interventionByOption: Object.fromEntries(payload.options.map(option => [option.option_id, option.intervention_type])),
        scenarioIds,
        lifecycleCostByOption: Object.fromEntries(payload.options.map(option => [
          option.option_id,
          option.capital_cost + years * option.annual_maintenance_cost,
        ])),
        maintenanceYears: years,
        costUnit: payload.cost_unit,
      };
      const validatedResult = validateScenarioResult(body, expected);
      if (requestId === scenarioRequestId.current) {
        setResult(validatedResult);
        setRequestSnapshot(payload);
        setAttachMessage("");
      }
    } catch (caught) {
      if (!controller.signal.aborted && requestId === scenarioRequestId.current) {
        setError(caught instanceof Error ? caught.message : "Unable to run this scenario.");
      }
    } finally {
      if (scenarioController.current === controller) scenarioController.current = null;
      if (requestId === scenarioRequestId.current) setLoading(false);
    }
  }


  function downloadScenarioJson() {
    if (!result || !requestSnapshot) return;
    const report = {
      report_type: "urban_heat_intelligence_scenario_sensitivity",
      exported_at: new Date().toISOString(),
      status: result.status,
      request: requestSnapshot,
      result,
      interpretation_and_limitations: [
        "Results are estimates from user-supplied assumptions, not observed Blantyre measurements.",
        "Provenance fields are analyst-entered declarations and are not independently verified.",
        "Scenario rank counts are descriptive counts, not probabilities.",
        "Lifecycle costs are undiscounted and use the declared cost unit.",
        "The comparison does not establish intervention effectiveness or measured cooling outcomes.",
      ],
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "urban-heat-scenario-sensitivity-report.json";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadScenarioCsv() {
    if (!result || !requestSnapshot) return;
    const columns = [
      "option_id", "area_id", "intervention_type", "best_rank", "worst_rank",
      "mean_rank", "evidence_confidence", "top_rank_count", "scenario_count",
      "lifecycle_cost", "cost_unit", "scenario_ranks", "scenario_scores",
      "maintenance_years", "interpretation",
    ];
    const quote = (value: unknown) => {
      let text = typeof value === "string" ? value : String(value ?? "");
      // Prevent spreadsheet applications from evaluating user-controlled text as formulas.
      if (typeof value === "string" && /^[\s]*[=+\-@]/.test(text)) text = `'${text}`;
      return `"${text.replaceAll('"', '""')}"`;
    };
    const rows = result.results.map(item => [
      item.option_id, item.area_id, item.intervention_type, item.best_rank,
      item.worst_rank, item.mean_rank, item.evidence_confidence,
      item.top_rank_count, result.scenario_count, item.lifecycle_cost,
      result.cost_unit, JSON.stringify(item.scenario_ranks),
      JSON.stringify(item.scenario_scores), result.maintenance_years,
      "Descriptive sensitivity estimate from user-supplied assumptions; rank counts are not probabilities.",
    ]);
    const csv = [columns, ...rows].map(row => row.map(quote).join(",")).join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "urban-heat-scenario-sensitivity-results.csv";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function attachScenarioToDecision() {
    if (attachInFlight.current || !result || !requestSnapshot || !selectedDecisionId) return;
    const selectedDecision = decisionRecords.find(item => item.decision_id === selectedDecisionId);
    if (!selectedDecision) {
      setAttachMessage("Select an available decision record.");
      return;
    }
    attachInFlight.current = true;
    setAttaching(true);
    setAttachMessage("");
    const analysisRunId = crypto.randomUUID();
    const record = selectedDecision.record;
    const updatedRecord: DecisionRecord = {
      ...record,
      method: {
        ...record.method,
        description: "Scenario sensitivity comparison. Original user-supplied inputs and calculated outputs are retained in the audit record.",
        parameters: {
          ...record.method.parameters,
          scenario_sensitivity: {
            analysis_run_id: analysisRunId,
            recorded_at: new Date().toISOString(),
            request: requestSnapshot,
            result,
            interpretation: "Descriptive ranking sensitivity only. Scenario counts are not probabilities. Inputs are not verified measurements.",
          },
        },
        analysis_run_id: analysisRunId,
      },
      assumptions: [
        ...record.assumptions,
        {
          assumption_id: `SCENARIO-${analysisRunId}`,
          description: "Scenario sensitivity inputs and outputs attached from the scenario workbench.",
          origin: "scenario_only",
          validation_status: "unvalidated",
          owner: "User-supplied",
          source_or_rationale: JSON.stringify(requestSnapshot.input_provenance ?? {status:"not supplied"}),
          consequence_if_wrong: "Priority rankings and lifecycle cost comparisons may change if the assumptions are inaccurate.",
        },
      ],
      uncertainty: [
        ...record.uncertainty,
        "Scenario inputs and outputs are estimates based on user-supplied assumptions, not observed Blantyre conditions or measured intervention effects.",
      ],
    };
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions/${encodeURIComponent(selectedDecisionId)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: selectedDecision.version, record: updatedRecord }),
      });
      if (response.status === 409) {
        await loadDecisionRecords();
        throw new Error("This decision record changed after you loaded it. The register has been refreshed. Review the latest version, then attach the analysis again.");
      }
      const body = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof body === "object" && body !== null ? (body as { detail?: string }).detail : undefined;
        throw new Error(typeof detail === "string" ? detail : "Unable to append the scenario to the decision record.");
      }
      const saved = validateDecisionEnvelope(body, selectedDecisionId, selectedDecision.version + 1);
      setDecisionRecords(current => current.map(item => item.decision_id === saved.decision_id ? saved : item));
      setAttachMessage(`Scenario analysis saved as version ${saved.version} of ${saved.decision_id}. The previous versions remain in the audit history.`);
    } catch (caught) {
      setAttachMessage(caught instanceof Error ? caught.message : "Unable to save scenario analysis.");
    } finally {
      attachInFlight.current = false;
      setAttaching(false);
    }
  }

  return <section className="scenario-workbench" aria-busy={loading || attaching}>
    <div className="scenario-intro"><div><h2>Scenario sensitivity analysis</h2><p>Compare intervention options across alternative weights, costs and planning assumptions.</p></div><span className="scenario-input-label"><SlidersHorizontal size={14}/> User-defined assumptions</span></div>
    <div className="scenario-warning"><AlertCircle size={16}/><span>Enter normalised values from 0 to 1. Rankings compare your assumptions, not measured Blantyre outcomes or validated area scores. Scenario counts are not probabilities.</span></div>
    <form onSubmit={runScenario} aria-busy={loading}>
      <fieldset className="scenario-calculation-fieldset" disabled={loading}>
      <div className="scenario-section-heading"><div><span>01</span><div><h3>Planning areas</h3><p>Enter one or more planning-area records.</p></div></div><button type="button" className="scenario-add" onClick={() => {invalidateScenarioResult();setAreas(current => [...current, emptyArea()]);}}><Plus size={14}/> Add area</button></div>
      {areas.map((area, index) => <div className="scenario-entry" key={index}><div className="scenario-entry-heading"><strong>Planning area {index + 1}</strong>{areas.length > 1 && <button type="button" aria-label={`Remove planning area ${index + 1}`} onClick={() => {invalidateScenarioResult();setAreas(current => current.filter((_, i) => i !== index));}}><Trash2 size={14}/></button>}</div><div className="scenario-fields scenario-fields--area"><label className="scenario-field"><span>Area ID</span><input value={area.area_id} onChange={event => updateArea(index,"area_id",event.target.value)} placeholder="e.g. ward-01" required/></label><label className="scenario-field"><span>Area name</span><input value={area.name} onChange={event => updateArea(index,"name",event.target.value)} placeholder="Planning area name" required/></label><NumberField label="Heat exposure" value={area.heat_exposure} onChange={v => updateArea(index,"heat_exposure",v)} min={0} max={1}/><NumberField label="Population exposure" value={area.population_exposure} onChange={v => updateArea(index,"population_exposure",v)} min={0} max={1}/><NumberField label="Social vulnerability" value={area.social_vulnerability} onChange={v => updateArea(index,"social_vulnerability",v)} min={0} max={1}/><NumberField label="Evidence confidence" value={area.data_confidence} onChange={v => updateArea(index,"data_confidence",v)} min={0} max={1}/><label className="scenario-field"><span>Source reference / URL</span><input value={area.source_reference} onChange={event => updateArea(index,"source_reference",event.target.value)} placeholder="Dataset, publication or register ID"/></label><label className="scenario-field"><span>Source date or version</span><input value={area.source_date} onChange={event => updateArea(index,"source_date",event.target.value)} placeholder="Publication date, release or access date"/></label><label className="scenario-field"><span>Normalisation and transformation note</span><input value={area.transformation_note} onChange={event => updateArea(index,"transformation_note",event.target.value)} placeholder="Explain how raw evidence became a 0–1 value"/></label></div></div>)}

      <div className="scenario-section-heading"><div><span>02</span><div><h3>Intervention options</h3><p>Provide costs and potential scores as explicit assumptions.</p></div></div><button type="button" className="scenario-add" onClick={() => {invalidateScenarioResult();setOptions(current => [...current, emptyOption()]);}}><Plus size={14}/> Add option</button></div>
      {options.map((option, index) => <div className="scenario-entry" key={index}><div className="scenario-entry-heading"><strong>Option {index + 1}</strong>{options.length > 1 && <button type="button" aria-label={`Remove option ${index + 1}`} onClick={() => {invalidateScenarioResult();setOptions(current => current.filter((_, i) => i !== index));}}><Trash2 size={14}/></button>}</div><div className="scenario-fields"><label className="scenario-field"><span>Option ID</span><input value={option.option_id} onChange={event => updateOption(index,"option_id",event.target.value)} placeholder="e.g. shade-ward-01" required/></label><label className="scenario-field"><span>Area ID</span><select value={option.area_id} onChange={event => updateOption(index,"area_id",event.target.value)} required><option value="">Select planning area</option>{areas.map(area => <option key={area.area_id} value={area.area_id}>{area.name || area.area_id || "Unnamed area"}</option>)}</select></label><label className="scenario-field"><span>Intervention type</span><input value={option.intervention_type} onChange={event => updateOption(index,"intervention_type",event.target.value)} placeholder="e.g. public shade" required/></label><NumberField label="Capital cost" value={option.capital_cost} onChange={v => updateOption(index,"capital_cost",v)} min={0}/><NumberField label="Annual maintenance" value={option.annual_maintenance_cost} onChange={v => updateOption(index,"annual_maintenance_cost",v)} min={0}/><NumberField label="Assumed benefit potential" value={option.benefit_potential} onChange={v => updateOption(index,"benefit_potential",v)} min={0} max={1}/><NumberField label="Feasibility" value={option.feasibility} onChange={v => updateOption(index,"feasibility",v)} min={0} max={1}/><NumberField label="Co-benefit" value={option.co_benefit} onChange={v => updateOption(index,"co_benefit",v)} min={0} max={1}/><label className="scenario-field"><span>Cost source / reference</span><input value={option.cost_source} onChange={event => updateOption(index,"cost_source",event.target.value)} placeholder="Quotation, schedule, estimate or source ID"/></label><label className="scenario-field"><span>Assumption rationale and limitations</span><input value={option.assumption_rationale} onChange={event => updateOption(index,"assumption_rationale",event.target.value)} placeholder="Basis for benefit, feasibility and co-benefit scores"/></label></div></div>)}

      <div className="scenario-section-heading"><div><span>03</span><div><h3>Weighting scenarios</h3><p>Compare at least two alternative sets of decision weights.</p></div></div><button type="button" className="scenario-add" onClick={() => {invalidateScenarioResult();setScenarios(current => [...current, emptyScenario(`scenario-${current.length + 1}`)]);}}><Plus size={14}/> Add scenario</button></div>
      {scenarios.map((scenario, index) => <div className="scenario-entry" key={index}><div className="scenario-entry-heading"><label className="scenario-field scenario-name"><span>Scenario name</span><input value={scenario.scenario_id} onChange={event => {invalidateScenarioResult();setScenarios(current => current.map((item,i) => i === index ? {...item,scenario_id:event.target.value} : item));}} required/></label>{scenarios.length > 2 && <button type="button" aria-label={`Remove scenario ${index + 1}`} onClick={() => {invalidateScenarioResult();setScenarios(current => current.filter((_,i) => i !== index));}}><Trash2 size={14}/></button>}</div><div className="scenario-fields scenario-fields--weights">{(["heat","population","vulnerability","feasibility","co_benefit"] as const).map(key => <NumberField key={key} label={key.replace("_"," ")} value={scenario.weights[key]} onChange={v => updateScenario(index,key,v)} min={0}/>)}</div></div>)}

      <div className="scenario-settings"><NumberField label="Maintenance period (years)" value={maintenanceYears} onChange={value => {invalidateScenarioResult();setMaintenanceYears(value);}} min={0} max={50} step="1"/><label className="scenario-field"><span>Cost unit</span><input value={costUnit} onChange={event => {invalidateScenarioResult();setCostUnit(event.target.value);}} placeholder="MWK, USD or user-defined units"/></label></div>
      {error && <div className="scenario-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      <div className="scenario-submit-row"><button className="button button--primary" type="submit" disabled={loading}><Play size={14}/>{loading ? "Running comparison…" : "Run sensitivity comparison"}</button><button className="scenario-reset" type="button" onClick={() => {scenarioRequestId.current += 1;scenarioController.current?.abort();scenarioController.current = null;setLoading(false);setAreas([emptyArea()]);setOptions([emptyOption(),emptyOption()]);setScenarios([emptyScenario("baseline"),emptyScenario("alternative")]);setResult(null);setRequestSnapshot(null);setAttachMessage("");setError("");}}><RotateCcw size={13}/> Reset inputs</button></div>
      </fieldset>
    </form>
    {result && <section className="scenario-results" role="region" aria-label="Scenario sensitivity results" aria-live="polite"><div className="scenario-results-heading"><div><h3>Option ranking across assumptions</h3><p>{result.scenario_count} user-defined scenarios · {result.maintenance_years} maintenance years</p></div><div className="scenario-result-actions"><span className="scenario-result-state">Calculated</span><button type="button" className="button button--secondary" onClick={downloadScenarioCsv}><Download size={14}/> Export CSV</button><button type="button" className="button button--secondary" onClick={downloadScenarioJson}><FileJson size={14}/> Export JSON report</button></div></div><details className="scenario-result-notice"><summary>Method notes</summary><p>{result.method_notice}</p></details>
    <div className="scenario-attach-panel">
      <div><h4>Preserve this analysis in a decision record</h4><p>Stores the exact user-supplied inputs, ranking results and interpretation notice as a new auditable record version.</p></div>
      {decisionRegisterError ? <div className="scenario-attach-empty" role="alert"><span>{decisionRegisterError}</span><button type="button" onClick={() => void loadDecisionRecords()} disabled={decisionRegisterLoading}>{decisionRegisterLoading ? "Refreshing…" : "Retry decision register"}</button></div> : decisionRegisterLoading ? <p className="scenario-attach-empty" role="status" aria-live="polite">Loading decision records…</p> : attachableDecisions.length > 0 ? <div className="scenario-attach-controls">
        <label className="scenario-field"><span>Decision record</span><select value={selectedDecisionId} onChange={event => setSelectedDecisionId(event.target.value)}><option value="">Select a proposed or active decision</option>{attachableDecisions.map(item => <option key={item.decision_id} value={item.decision_id}>{item.decision_id} · {item.record.title} · v{item.version}</option>)}</select></label>
        <button type="button" onClick={() => void attachScenarioToDecision()} disabled={attaching || !selectedDecisionId}>{attaching ? "Saving audit version…" : "Attach analysis"}</button>
      </div> : <p className="scenario-attach-empty">No eligible decision records are available. Create a proposed record in the Decision register first.</p>}
      {attachMessage && <p className="scenario-attach-message" role="status">{attachMessage}</p>}
    </div>
    <div className="scenario-result-table-wrap"><table className="scenario-result-table"><thead><tr><th>Option</th><th>Best rank</th><th>Worst rank</th><th>Mean rank</th><th>Evidence confidence</th><th>Top rank count</th><th>Lifecycle cost ({result.cost_unit})</th></tr></thead><tbody>{result.results.map(item => <tr key={item.option_id}><td><strong>{item.option_id}</strong><small>{item.intervention_type} · {item.area_id}</small><div className="scenario-rank-details">{Object.entries(item.scenario_ranks).map(([name,rank]) => <span key={name}>{name}: #{rank} · score {item.scenario_scores[name]?.toFixed(3) ?? "n/a"}</span>)}</div></td><td>{item.best_rank}</td><td>{item.worst_rank}</td><td>{item.mean_rank.toFixed(2)}</td><td>{Math.round(item.evidence_confidence * 100)}%</td><td>{item.top_rank_count}/{result.scenario_count}</td><td>{item.lifecycle_cost.toLocaleString()}</td></tr>)}</tbody></table></div><p className="scenario-results-foot">Mean rank is a descriptive average across the scenarios supplied. Top-rank count is a count, not a probability. All costs are undiscounted.</p></section>}
  </section>;
}
