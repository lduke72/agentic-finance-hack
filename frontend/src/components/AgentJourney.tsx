import { useMemo } from "react";
import { motion } from "framer-motion";
import ReactFlow, {
  Background,
  type Edge,
  type Node,
  type NodeProps,
  Position,
} from "reactflow";
import "reactflow/dist/style.css";
import type { Decision, LiveEvent } from "../lib/types";
import { Panel } from "./Panel";

type StageId = "agent" | "gateway" | "monitor" | "investigation" | "governor";

const STAGE_LABEL: Record<StageId, string> = {
  agent: "Agent",
  gateway: "Gateway",
  monitor: "Monitor",
  investigation: "Investigation",
  governor: "Governor",
};

const DECISION_COLOR: Record<string, string> = {
  allow: "#2dd4bf",
  restrict: "#f5b142",
  escalate: "#f5b142",
  suspend: "#ef5b5b",
};

function stageForEvent(eventType: string): StageId | null {
  switch (eventType) {
    case "task_started":
    case "tool_call":
    case "tool_result":
    case "llm_call":
      return "agent";
    case "anomaly_detected":
      return "monitor";
    case "memory_retrieved":
      return "investigation";
    case "governance_decision":
      return "governor";
    default:
      return null;
  }
}

function StageNode({ data }: NodeProps<{ label: string; active: boolean; color: string }>) {
  return (
    <motion.div
      animate={data.active ? { scale: [1, 1.08, 1] } : { scale: 1 }}
      transition={data.active ? { duration: 1.1, repeat: Infinity, ease: "easeInOut" } : {}}
      className="rounded-lg px-4 py-2.5 text-sm font-medium border-2 text-center"
      style={{
        borderColor: data.active ? data.color : "#22304a",
        background: data.active ? `${data.color}22` : "#0f1626",
        color: data.active ? data.color : "#d7e1f0",
        boxShadow: data.active ? `0 0 16px ${data.color}55` : "none",
        minWidth: 110,
      }}
    >
      {data.label}
    </motion.div>
  );
}

const nodeTypes = { stage: StageNode };

const BASE_POSITIONS: Record<StageId, { x: number; y: number }> = {
  agent: { x: 0, y: 60 },
  gateway: { x: 190, y: 60 },
  monitor: { x: 380, y: 60 },
  investigation: { x: 570, y: 60 },
  governor: { x: 760, y: 60 },
};

export function AgentJourney({ latestEvent, lastDecision }: { latestEvent: LiveEvent | null; lastDecision: Decision | null }) {
  const activeStage = latestEvent ? stageForEvent(latestEvent.event_type) : null;
  const decisionColor = lastDecision ? DECISION_COLOR[lastDecision.decision] ?? "#2dd4bf" : "#2dd4bf";

  const nodes: Node[] = useMemo(
    () =>
      (Object.keys(STAGE_LABEL) as StageId[]).map((id) => {
        const active = id === activeStage || (id === "gateway" && activeStage === "governor");
        const color = id === "governor" || id === "gateway" ? decisionColor : "#2dd4bf";
        return {
          id,
          type: "stage",
          position: BASE_POSITIONS[id],
          data: { label: STAGE_LABEL[id], active, color },
          sourcePosition: Position.Right,
          targetPosition: Position.Left,
          draggable: false,
          selectable: false,
        };
      }),
    [activeStage, decisionColor],
  );

  const edges: Edge[] = useMemo(
    () => [
      { id: "e1", source: "agent", target: "gateway", animated: activeStage === "agent" },
      { id: "e2", source: "gateway", target: "monitor", animated: activeStage === "monitor" },
      { id: "e3", source: "monitor", target: "investigation", animated: activeStage === "investigation" },
      { id: "e4", source: "investigation", target: "governor", animated: activeStage === "governor" },
      {
        id: "e5",
        source: "governor",
        target: "gateway",
        animated: activeStage === "governor",
        style: { stroke: decisionColor, strokeDasharray: "4 4" },
        label: "config patch",
        labelStyle: { fill: "#7f93b3", fontSize: 11 },
      },
    ],
    [activeStage, decisionColor],
  );

  return (
    <Panel title="Agent journey">
      <div className="h-[220px] rounded-lg overflow-hidden border border-[#22304a]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          proOptions={{ hideAttribution: true }}
          nodesDraggable={false}
          nodesConnectable={false}
          panOnDrag={false}
          zoomOnScroll={false}
          zoomOnPinch={false}
          zoomOnDoubleClick={false}
        >
          <Background color="#22304a" gap={24} />
        </ReactFlow>
      </div>
    </Panel>
  );
}
