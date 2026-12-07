export interface GroupInfo {
  n: number;
  name: string;
  title: string;
  pdfs: number;
  port: number;
  running: boolean;
  has_review: boolean;
  ready: boolean;
  review_url: string;
  dup_groups: number;
  tables_extracted: boolean;
}

export interface TableBox {
  table_bottom?: number;
  footnote?: string;
  page: number;
  bbox: [number, number, number, number];
  page_w: number;
  page_h: number;
}

export interface EditableBox {
  id: string;
  bbox: [number, number, number, number];
  table_bottom?: number;
}

export type EditorTool = "select" | "draw";

export interface ExactMember {
  path: string;
  canonical: boolean;
  signals: string;
}

export interface NearDupMemberScore {
  jaccard: number | null;
  containment: number | null;
  label: string;
  pages: number;
  text_source: string;
}

export interface NearDupInfo {
  label: string;
  anchor_path: string;
  anchor_pages: number;
  max_jaccard: number | null;
  avg_jaccard: number | null;
  max_containment: number | null;
  avg_containment: number | null;
  members: Record<string, NearDupMemberScore>;
}

export interface ExactGroup {
  key: string;
  group: string;
  dup_id: string;
  signals: string;
  size: number;
  canonical: string;
  members: ExactMember[];
  near_dup?: NearDupInfo;
}

export interface SplitMember {
  path: string;
  first: number;
  last: number;
  pieces: number;
}

export interface SplitCase {
  key: string;
  case: number;
  table_rows: number;
  whole: number;
  split: number;
  members: SplitMember[];
}

export type Verdict = "same" | "different" | "unsure";

export interface Decision {
  verdict: Verdict;
  note?: string;
}

export interface DupData {
  exact: ExactGroup[];
  split: SplitCase[];
  decisions: Record<string, Decision>;
}

export interface SplitBoxCheck {
  rows_found: number;
  rows_expected: number;
  footnote?: boolean | null;
}

export type SplitBoxes = Record<
  string,
  Record<string, { pieces: number; boxes: TableBox[]; check?: SplitBoxCheck }>
>;

export interface BoxVerdict {
  verdict: "pass" | "fail";
  reason?: string | null;
  note?: string;
  at?: string;
}

export type BoxVerdicts = Record<string, Record<string, BoxVerdict>>;

export interface GoldSeedItem {
  id: string;
  pdf: string;
  page: number;
  kind: "table" | "no_table";
  case: number | null;
  layout?: string;
  group?: string;
  split?: "dev" | "holdout";
  page_w: number;
  page_h: number;
  engine_boxes: { bbox: [number, number, number, number]; table_bottom?: number }[];
}

export interface GoldRecord {
  status: "confirmed" | "edited" | "no_table" | "unsure";
  boxes: EditableBox[];
  note?: string;
}

export interface JudgeVerdict {
  correct: boolean;
  defect: string;
  reason: string;
}

export interface JudgeResult {
  id: string;
  kind: string;
  truth: { correct: boolean; defect: string };
  verdict: JudgeVerdict | null;
  error?: string;
}

export interface JudgeRun {
  provider: string;
  summary: {
    n: number;
    accuracy: number;
    false_accept: number;
    false_reject: number;
    parse_failures: number;
    errors: number;
  };
  results: JudgeResult[];
}

export interface JudgeCase {
  id: string;
  pdf: string;
  kind: string;
  truth: { correct: boolean; defect: string };
  pieces: number;
  labels: string[][];
  pages: number[];
}

export interface JudgeTest {
  group: string;
  name: string;
  doc: string;
  status: "pass" | "fail";
  detail: string;
}

export interface JudgePayload {
  tests: JudgeTest[];
  runs: Record<string, JudgeRun>;
  cases: JudgeCase[];
}

export interface TemporalCategory {
  id: string;
  rank: number;
  name: string;
  pdfs: number;
  workflow_status?: string;
  review_url?: string;
  review_port?: number;
  state?: {
    phase?: string;
    total?: number;
    done?: number;
    passed?: number;
    failed?: number;
    failures?: { stem: string; error: string }[];
  };
  qc: {
    harness_pass?: number | null;
    approved_pages?: number | null;
    approvable_pages?: number | null;
  };
  qc_workflow?: {
    status?: string;
    state?: { phase?: string; done?: number; total?: number };
  };
}

export interface TemporalQueue {
  queue: string;
  workflow_pollers: string[];
  activity_pollers: string[];
  backlog: number;
}

export interface TemporalWorkflow {
  id: string;
  type: string;
  status: string;
  queue: string;
  start: string;
}
