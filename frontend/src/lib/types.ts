export interface GatewayState {
  configuration_version: number;
  permitted_tools: string[];
  transaction_limit: string;
  cumulative_limit: string;
  retry_budget: number;
  verification_requirements: string[];
  history_length: number;
  using_llm_investigation: boolean;
}

export interface BaselineScore {
  baseline: string;
  fired: boolean;
  raw_score: number;
  threshold: number;
  top_features: [string, number][];
}

export type DecisionAction = "allow" | "restrict" | "escalate" | "suspend";

export interface Decision {
  decision: DecisionAction;
  reason: string;
  config_patch: Record<string, unknown>;
  requires_human_approval: boolean;
}

export type DebateMode = "rule_based" | "llm";

export interface DebateTurn {
  actor: "monitor" | "rule_based" | "risk" | "context" | "governor";
  role: string;
  phase: "evidence" | "assessment" | "rebuttal" | "decision";
  message: string;
  decision?: DecisionAction;
  concern_level?: "low" | "medium" | "high";
  legitimate_explanation_found?: boolean;
  stands_by_assessment?: boolean;
  evidence?: string[];
}

export interface Debate {
  mode: DebateMode;
  turns: DebateTurn[];
}

export interface ProcessRunResult {
  run_id: string;
  scenario?: string;
  scenario_description?: string | null;
  objective?: string | null;
  expected_baseline?: string;
  expected_action?: string;
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
  debate: Debate;
  gateway_explanation?: string | null;
}

export interface LiveRunResult {
  agent_result: Record<string, unknown>;
  run_summary: Record<string, unknown>;
  objective?: string;
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
  debate: Debate;
  gateway_explanation?: string | null;
}

export interface RunHistoryEntry {
  id: string;
  label: string;
  source: "demo" | "live";
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
  objective?: string | null;
  scenarioDescription?: string | null;
  expectedBaseline?: string;
  expectedAction?: string;
  debate: Debate;
  gatewayExplanation?: string | null;
}

export interface PlatformInfo {
  name: string;
  description: string;
  corporation: {
    name?: string;
    industry?: string;
    country?: string;
    base_currency?: string;
  };
  scenario_descriptions: Record<string, string>;
  default_objective: string;
  using_llm_investigation: boolean;
}

export interface LiveEvent {
  event_id: string;
  run_id: string;
  agent_id: string;
  task_id: string;
  sequence: number;
  timestamp: string;
  event_type: string;
  tool_name?: string | null;
  payload: Record<string, unknown>;
  status: string;
  error?: string | null;
}
