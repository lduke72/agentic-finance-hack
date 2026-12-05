import type { GatewayState, RunHistoryEntry } from "../lib/types";

const DECISION_COLOR: Record<string, string> = {
  allow: "text-[#2dd4bf]",
  restrict: "text-[#f5b142]",
  escalate: "text-[#f5b142]",
  suspend: "text-[#ef5b5b]",
};

function Kpi({ label, value, valueClass = "" }: { label: string; value: string; valueClass?: string }) {
  return (
    <div className="flex-1 min-w-[140px] rounded-xl border border-[#22304a] bg-[#121a2b] p-4">
      <div className="text-xs uppercase tracking-wider text-[#7f93b3]">{label}</div>
      <div className={`mt-1 text-2xl font-semibold ${valueClass}`}>{value}</div>
    </div>
  );
}

export function KpiRow({ state, history }: { state: GatewayState | null; history: RunHistoryEntry[] }) {
  const latest = history[history.length - 1];
  const anomalies = history.filter((h) => h.corporate.fired || h.agent.fired).length;
  const interventions = history.filter((h) => h.decision.decision !== "allow").length;

  return (
    <div className="flex flex-wrap gap-3">
      <Kpi label="Config version" value={state ? `v${state.configuration_version}` : "–"} />
      <Kpi label="Runs processed" value={String(history.length)} />
      <Kpi label="Anomalies flagged" value={String(anomalies)} valueClass={anomalies > 0 ? "text-[#f5b142]" : ""} />
      <Kpi label="Interventions" value={String(interventions)} valueClass={interventions > 0 ? "text-[#ef5b5b]" : ""} />
      <Kpi
        label="Last decision"
        value={latest ? latest.decision.decision : "–"}
        valueClass={latest ? DECISION_COLOR[latest.decision.decision] : ""}
      />
    </div>
  );
}
