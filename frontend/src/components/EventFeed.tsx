import { useEffect, useRef } from "react";
import type { LiveEvent } from "../lib/types";
import { Panel } from "./Panel";

const TYPE_COLOR: Record<string, string> = {
  task_started: "#2dd4bf",
  llm_call: "#5b8def",
  tool_call: "#7f93b3",
  tool_result: "#7f93b3",
  anomaly_detected: "#f5b142",
  memory_retrieved: "#f5b142",
  governance_decision: "#ef5b5b",
};

function describe(event: LiveEvent): string {
  switch (event.event_type) {
    case "tool_call":
      return `call ${event.tool_name ?? ""}`;
    case "tool_result":
      return `result ${event.tool_name ?? ""}`;
    case "llm_call":
      return `llm call (${event.payload.duration_ms ?? "?"}ms)`;
    case "governance_decision": {
      const decision = (event.payload.decision as { decision?: string } | undefined)?.decision;
      return `decision: ${decision ?? "?"}`;
    }
    default:
      return event.event_type;
  }
}

export function EventFeed({ events, connected }: { events: LiveEvent[]; connected: boolean }) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [events.length]);

  return (
    <Panel
      title="Live event feed"
      action={
        <span className="flex items-center gap-1.5 text-xs text-[#7f93b3]">
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: connected ? "#2dd4bf" : "#ef5b5b" }}
          />
          {connected ? "connected" : "disconnected"}
        </span>
      }
      className="h-full"
    >
      <div className="flex-1 overflow-y-auto max-h-[420px] flex flex-col gap-1 pr-1">
        {events.length === 0 && <div className="text-sm text-[#7f93b3]">No events yet. Run a scenario.</div>}
        {events.map((event) => (
          <div
            key={event.event_id}
            className="text-xs rounded-md px-2 py-1.5 bg-[#0f1626] border-l-2 flex items-baseline gap-2"
            style={{ borderColor: TYPE_COLOR[event.event_type] ?? "#22304a" }}
          >
            <span className="text-[#4a5a78] font-mono w-6 shrink-0">{event.sequence}</span>
            <span className="text-[#d7e1f0] font-mono truncate">{describe(event)}</span>
            <span className="ml-auto text-[#4a5a78] shrink-0">{event.run_id.slice(0, 8)}</span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </Panel>
  );
}
