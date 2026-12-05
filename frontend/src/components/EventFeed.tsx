import { useEffect, useRef, useState } from "react";
import type { LiveEvent } from "../lib/types";
import { Panel } from "./Panel";

const TYPE_COLOR: Record<string, string> = {
  task_started: "var(--faint)",
  llm_call: "var(--faint)",
  tool_call: "var(--border-strong)",
  tool_result: "var(--border-strong)",
  anomaly_detected: "var(--warn)",
  investigation_debate: "var(--warn)",
  governance_decision: "var(--danger)",
};

const EXPANDABLE_TYPES = new Set(["anomaly_detected", "investigation_debate", "governance_decision"]);

function describe(event: LiveEvent): string {
  switch (event.event_type) {
    case "tool_call":
      return `Call ${event.tool_name ?? ""}`;
    case "tool_result":
      return `Result ${event.tool_name ?? ""}`;
    case "llm_call":
      return `LLM call (${event.payload.duration_ms ?? "?"}ms)`;
    case "anomaly_detected":
      return "Anomaly detected";
    case "investigation_debate": {
      const mode = (event.payload as { mode?: string }).mode;
      return mode === "llm" ? "Investigation debate" : "Rule-based investigation";
    }
    case "governance_decision": {
      const decision = (event.payload.decision as { decision?: string } | undefined)?.decision;
      return `Decision: ${decision ?? "?"}`;
    }
    default:
      return event.event_type.replace(/_/g, " ");
  }
}

function summarize(event: LiveEvent): string | null {
  switch (event.event_type) {
    case "anomaly_detected": {
      const corp = event.payload.corporate as { fired?: boolean } | undefined;
      const agent = event.payload.agent as { fired?: boolean } | undefined;
      return `Corporate ${corp?.fired ? "fired" : "clear"}, agent ${agent?.fired ? "fired" : "clear"}`;
    }
    case "investigation_debate": {
      const mode = (event.payload as { mode?: string }).mode;
      return mode === "llm" ? "Risk and business-context assessed, then rebutted" : "Deterministic rule applied";
    }
    case "governance_decision": {
      const decision = event.payload.decision as { reason?: string } | undefined;
      return decision?.reason ?? null;
    }
    default:
      return null;
  }
}

function Detail({ event }: { event: LiveEvent }) {
  if (event.event_type === "anomaly_detected") {
    const corp = event.payload.corporate as { fired?: boolean; top_features?: [string, number][] } | undefined;
    const agent = event.payload.agent as { fired?: boolean; top_features?: [string, number][] } | undefined;
    return (
      <div className="flex flex-col gap-1.5">
        <FeatureLine label="Corporate" fired={corp?.fired} features={corp?.top_features} />
        <FeatureLine label="Agent" fired={agent?.fired} features={agent?.top_features} />
      </div>
    );
  }

  if (event.event_type === "investigation_debate") {
    const turns = (event.payload.turns as { role?: string; message?: string }[] | undefined) ?? [];
    return (
      <div className="flex flex-col gap-1.5">
        {turns.map((turn, i) => (
          <div key={i}>
            <span className="text-[var(--muted)]">{turn.role}: </span>
            <span>{turn.message}</span>
          </div>
        ))}
      </div>
    );
  }

  if (event.event_type === "governance_decision") {
    const decision = event.payload.decision as { reason?: string; config_patch?: Record<string, unknown> } | undefined;
    const explanation = event.payload.gateway_explanation as string | null | undefined;
    return (
      <div className="flex flex-col gap-1.5">
        {decision?.config_patch && Object.keys(decision.config_patch).length > 0 && (
          <div className="text-[var(--muted)]">Patch: {JSON.stringify(decision.config_patch)}</div>
        )}
        {explanation && <div className="text-[var(--muted)] italic">Gateway: {explanation}</div>}
      </div>
    );
  }

  return null;
}

function FeatureLine({
  label,
  fired,
  features,
}: {
  label: string;
  fired?: boolean;
  features?: [string, number][];
}) {
  return (
    <div>
      <span className={fired ? "text-[var(--warn)]" : "text-[var(--muted)]"}>
        {label}: {fired ? "fired" : "within baseline"}
      </span>
      {features && features.length > 0 && (
        <span className="text-[var(--faint)]"> — top: {features.map(([n, z]) => `${n} (z=${z})`).join(", ")}</span>
      )}
    </div>
  );
}

export function EventFeed({ events, connected }: { events: LiveEvent[]; connected: boolean }) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [events.length]);

  return (
    <Panel
      title="Live event feed"
      action={
        <span className="flex items-center gap-1.5 text-xs text-[var(--muted)]">
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: connected ? "var(--ok)" : "var(--danger)" }}
          />
          {connected ? "connected" : "disconnected"}
        </span>
      }
      className="h-full"
    >
      <p className="text-xs text-[var(--faint)] -mt-1">
        Every stage logs here. Click a highlighted row for why it fired.
      </p>
      <div className="flex-1 overflow-y-auto max-h-[440px] pr-1">
        {events.length === 0 && <div className="text-sm text-[var(--muted)]">No events yet. Run a scenario.</div>}
        {events.map((event, i) => {
          const canExpand = EXPANDABLE_TYPES.has(event.event_type);
          const isOpen = expanded === event.event_id;
          const isLast = i === events.length - 1;
          const color = TYPE_COLOR[event.event_type] ?? "var(--border-strong)";
          const detail = summarize(event);
          return (
            <div key={event.event_id} className="flex gap-3">
              <div className="flex flex-col items-center shrink-0 pt-1.5">
                <span className="rounded-full font-mono tabular-nums text-[10px] px-1.5 py-0.5 bg-[var(--panel-2)] text-[var(--faint)] w-9 text-center">
                  {event.sequence}
                </span>
                <span className="mt-1.5 h-2 w-2 rounded-full shrink-0" style={{ background: color }} />
                {!isLast && <span className="w-px flex-1 bg-[var(--border)] min-h-[14px]" />}
              </div>
              <button
                onClick={() => canExpand && setExpanded(isOpen ? null : event.event_id)}
                className={`flex-1 min-w-0 text-left pb-4 ${canExpand ? "cursor-pointer" : "cursor-default"}`}
              >
                <div className="flex items-baseline gap-2">
                  <span className="text-sm font-medium text-[var(--text)] truncate">{describe(event)}</span>
                  {canExpand && <span className="text-[var(--faint)] text-[10px] shrink-0">{isOpen ? "▾" : "▸"}</span>}
                </div>
                {detail && <div className="mt-0.5 text-xs text-[var(--muted)] leading-snug">{detail}</div>}
                {isOpen && (
                  <div className="mt-2 rounded-lg bg-[var(--panel-2)] p-2.5 text-[11px] leading-snug text-[var(--text)]">
                    <Detail event={event} />
                  </div>
                )}
              </button>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>
    </Panel>
  );
}
