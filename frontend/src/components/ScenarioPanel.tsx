import { useState } from "react";
import { Panel } from "./Panel";
import { BoltIcon, CheckCircleIcon, CompassIcon, RefreshIcon, TrendUpIcon, UserQuestionIcon } from "./icons";

const SCENARIO_ICON: Record<string, React.ReactNode> = {
  retry_loop: <RefreshIcon />,
  redundant_calls: <RefreshIcon />,
  navigation_loop: <CompassIcon />,
  unverified_new_payee: <UserQuestionIcon />,
  seasonal_spike: <TrendUpIcon />,
  normal: <CheckCircleIcon />,
};

export function ScenarioPanel({
  demoRuns,
  scenarioDescriptions,
  defaultObjective,
  onRunDemo,
  onRunLive,
  busyLabel,
}: {
  demoRuns: Record<string, string>;
  scenarioDescriptions: Record<string, string>;
  defaultObjective: string;
  onRunDemo: (name: string) => void;
  onRunLive: (objective?: string) => void;
  busyLabel: string | null;
}) {
  const [objective, setObjective] = useState("");

  return (
    <Panel title="Run a scenario">
      <p className="text-xs text-[var(--faint)] -mt-1">
        Replays a labeled run through the governance loop, or sends the agent out on a real
        task against the mock bank.
      </p>
      <div className="flex flex-col gap-1.5">
        {Object.keys(demoRuns).length === 0 && <div className="text-sm text-[var(--muted)]">No demo runs loaded.</div>}
        {Object.keys(demoRuns).map((name) => (
          <button
            key={name}
            onClick={() => onRunDemo(name)}
            disabled={busyLabel !== null}
            className="w-full flex items-center gap-3 rounded-xl px-2.5 py-2 text-left hover:bg-[var(--panel-2)] disabled:opacity-50 transition-colors"
          >
            <span className="h-9 w-9 shrink-0 rounded-lg bg-[var(--badge-sand-bg)] text-[var(--badge-sand-fg)] flex items-center justify-center">
              {SCENARIO_ICON[name] ?? <CheckCircleIcon />}
            </span>
            <span className="min-w-0">
              <div className="text-sm font-medium capitalize truncate">
                {busyLabel === name ? "Processing…" : name.replace(/_/g, " ")}
              </div>
              {scenarioDescriptions[name] && (
                <div className="text-[11px] leading-snug text-[var(--faint)] line-clamp-1">
                  {scenarioDescriptions[name]}
                </div>
              )}
            </span>
          </button>
        ))}
      </div>

      <div className="pt-3 border-t border-[var(--border)] flex flex-col gap-2">
        <label className="text-xs text-[var(--muted)]">Live agent objective (optional)</label>
        <input
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          placeholder={defaultObjective || "Default objective"}
          className="text-sm rounded-full border border-[var(--border)] bg-[var(--panel-2)] px-3.5 py-2 placeholder:text-[var(--faint)] focus:outline-none focus:border-[var(--border-strong)]"
        />
        <button
          onClick={() => onRunLive(objective.trim() || undefined)}
          disabled={busyLabel !== null}
          className="flex items-center justify-center gap-2 text-sm rounded-full bg-[var(--accent)] text-[var(--accent-ink)] font-medium px-4 py-2.5 hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          <BoltIcon width={16} height={16} />
          {busyLabel === "__live__" ? "Running live agent…" : "Run live agent (real API call)"}
        </button>
        <p className="text-[11px] text-[var(--faint)]">
          Makes a real Claude API call against the mock bank -- this costs real API spend.
        </p>
      </div>
    </Panel>
  );
}
