import type { GatewayState, RunHistoryEntry } from "../lib/types";
import { AlertIcon, CheckCircleIcon, LayersIcon, ShieldIcon, SlidersIcon } from "./icons";

const DECISION_COLOR: Record<string, string> = {
  allow: "text-[var(--ok)]",
  restrict: "text-[var(--warn)]",
  escalate: "text-[var(--warn)]",
  suspend: "text-[var(--danger)]",
};

const BADGE: Record<"sage" | "peach" | "sand" | "lavender", { bg: string; fg: string }> = {
  sage: { bg: "var(--badge-sage-bg)", fg: "var(--badge-sage-fg)" },
  peach: { bg: "var(--badge-peach-bg)", fg: "var(--badge-peach-fg)" },
  sand: { bg: "var(--badge-sand-bg)", fg: "var(--badge-sand-fg)" },
  lavender: { bg: "var(--badge-lavender-bg)", fg: "var(--badge-lavender-fg)" },
};

function Kpi({
  label,
  value,
  hint,
  valueClass = "",
  badge,
  icon,
}: {
  label: string;
  value: string;
  hint?: string;
  valueClass?: string;
  badge: keyof typeof BADGE;
  icon: React.ReactNode;
}) {
  const colors = BADGE[badge];
  return (
    <div className="flex-1 min-w-[160px] rounded-2xl bg-[var(--panel)] p-5 shadow-[var(--shadow-card)] flex flex-col gap-4">
      <div className="text-sm text-[var(--muted)]">{label}</div>
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className={`text-[28px] leading-none font-semibold tabular-nums ${valueClass || "text-[var(--text)]"}`}>
            {value}
          </div>
          {hint && <div className="mt-1.5 text-xs text-[var(--faint)]">{hint}</div>}
        </div>
        <div
          className="h-10 w-10 shrink-0 rounded-xl flex items-center justify-center"
          style={{ background: colors.bg, color: colors.fg }}
        >
          {icon}
        </div>
      </div>
    </div>
  );
}

export function KpiRow({ state, history }: { state: GatewayState | null; history: RunHistoryEntry[] }) {
  const latest = history[history.length - 1];
  const anomalies = history.filter((h) => h.corporate.fired || h.agent.fired).length;
  const interventions = history.filter((h) => h.decision.decision !== "allow").length;

  return (
    <div className="flex flex-wrap gap-4">
      <Kpi
        label="Config version"
        value={state ? `v${state.configuration_version}` : "–"}
        hint="gateway's current authority"
        badge="lavender"
        icon={<SlidersIcon />}
      />
      <Kpi
        label="Runs processed"
        value={String(history.length)}
        hint="this session"
        badge="sand"
        icon={<LayersIcon />}
      />
      <Kpi
        label="Anomalies flagged"
        value={String(anomalies)}
        hint="either baseline fired"
        valueClass={anomalies > 0 ? "text-[var(--warn)]" : undefined}
        badge="peach"
        icon={<AlertIcon />}
      />
      <Kpi
        label="Interventions"
        value={String(interventions)}
        hint="decisions other than allow"
        valueClass={interventions > 0 ? "text-[var(--danger)]" : undefined}
        badge="peach"
        icon={<ShieldIcon />}
      />
      <Kpi
        label="Last decision"
        value={latest ? latest.decision.decision : "–"}
        hint={latest ? (latest.decision.requires_human_approval ? "awaiting human review" : "enforced") : undefined}
        valueClass={latest ? DECISION_COLOR[latest.decision.decision] : undefined}
        badge="sage"
        icon={<CheckCircleIcon />}
      />
    </div>
  );
}
