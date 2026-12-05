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

export interface ProcessRunResult {
  run_id: string;
  scenario?: string;
  expected_baseline?: string;
  expected_action?: string;
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
}

export interface LiveRunResult {
  agent_result: Record<string, unknown>;
  run_summary: Record<string, unknown>;
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
}

export interface RunHistoryEntry {
  id: string;
  label: string;
  source: "demo" | "live";
  corporate: BaselineScore;
  agent: BaselineScore;
  decision: Decision;
  configuration_version: number;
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
