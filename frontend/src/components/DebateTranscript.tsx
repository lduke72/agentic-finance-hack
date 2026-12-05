import type { Debate, DebateTurn } from "../lib/types";
import { Panel } from "./Panel";

const PHASE_LABEL: Record<DebateTurn["phase"], string> = {
  evidence: "Evidence",
  assessment: "Assessment",
  rebuttal: "Rebuttal",
  decision: "Decision",
};

const ACTOR_COLOR: Record<DebateTurn["actor"], string> = {
  monitor: "var(--muted)",
  rule_based: "var(--muted)",
  risk: "var(--warn)",
  context: "#564f9c",
  governor: "var(--text)",
};

export function DebateTranscript({ debate, runLabel }: { debate: Debate | null; runLabel: string | null }) {
  return (
    <Panel title="Investigation transcript">
      <p className="text-xs text-[var(--faint)] -mt-1">
        {debate?.mode === "llm"
          ? "Risk and business-context assess the evidence independently, each reads the other's assessment and rebuts once, then the governor decides."
          : "Default mode: a single deterministic step plays both investigator and governor -- zero API cost, and no debate to show. Set GOVERNANCE_USE_LLM=true for the real multi-agent debate."}
      </p>
      {!debate || debate.turns.length === 0 ? (
        <div className="text-sm text-[var(--muted)]">Run a scenario to see how a decision was reached.</div>
      ) : (
        <div className="flex flex-col gap-2">
          {runLabel && <div className="text-xs text-[var(--faint)]">Latest run: {runLabel}</div>}
          <div className="grid gap-2 sm:grid-cols-2">
            {debate.turns.map((turn, i) => (
              <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--panel-2)] p-3">
                <div className="flex items-center gap-2 text-xs mb-1.5">
                  <span className="font-medium" style={{ color: ACTOR_COLOR[turn.actor] }}>
                    {turn.role}
                  </span>
                  <span className="text-[var(--faint)]">·</span>
                  <span className="uppercase tracking-wider text-[var(--faint)] text-[10px]">
                    {PHASE_LABEL[turn.phase]}
                  </span>
                  {turn.decision && (
                    <span className="ml-auto rounded px-1.5 py-0.5 text-[10px] font-medium uppercase bg-[var(--border)] text-[var(--text)]">
                      {turn.decision}
                    </span>
                  )}
                </div>
                <p className="text-sm text-[var(--text)] leading-snug">{turn.message}</p>
                {turn.evidence && turn.evidence.length > 0 && (
                  <ul className="mt-1.5 text-[11px] text-[var(--faint)] list-disc list-inside space-y-0.5">
                    {turn.evidence.map((e, j) => (
                      <li key={j}>{e}</li>
                    ))}
                  </ul>
                )}
                {turn.stands_by_assessment === false && (
                  <div className="mt-1.5 text-[11px] text-[var(--warn)]">revised position after the rebuttal round</div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
}
