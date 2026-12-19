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

export interface DuplicateMember {
  path: string;
  name: string;
  dir: string;
  crawl_url?: string;
  signals: string[];
  is_canonical: boolean;
  size_bytes: number;
  page_count?: number;
  exists: boolean;
}

export interface DuplicateGroup {
  id: number;
  canonical: string;
  name: string;
  signals: string[];
  size: number;
  members: DuplicateMember[];
}

export type DuplicateReviewStatus = "" | "confirmed" | "not_duplicate" | "partial";

export interface DuplicateReview {
  status: DuplicateReviewStatus;
  note: string;
  updated_at: string;
}

export interface DuplicatesResponse {
  total_groups: number;
  total_pdfs: number;
  removable: number;
  by_signal: Record<string, number>;
  groups: DuplicateGroup[];
  reviews: Record<string, DuplicateReview>;
}

export interface PageCompareResult {
  left: string;
  right: string;
  left_pages: number;
  right_pages: number;
  shared_in_left: number;
  shared_in_right: number;
  shared_ratio_left: number;
  shared_ratio_right: number;
  first_diff_page: number | null;
  diff_pages: number[];
  first_unique_left_page: number | null;
  first_unique_right_page: number | null;
  verdict:
    | "exact_duplicate"
    | "right_subset_of_left"
    | "left_subset_of_right"
    | "partial_shared_pages"
    | "distinct";
}

export interface ExactDocGroup {
  id: number;
  doc_hash: string;
  page_count: number;
  canonical: string;
  name: string;
  size: number;
  members: DuplicateMember[];
}

export interface PageDedupSummaryResponse {
  generated_at: string;
  total_docs: number;
  total_pages: number;
  pages_by_kind: Record<string, number>;
  exact_doc_duplicate_groups: number;
  exact_doc_duplicates_removable: number;
  duplicate_page_clusters: number;
  redundant_pages_removable: number;
  unique_extractable_pages: number;
  exact_doc_groups: ExactDocGroup[];
}

export interface PageClusterRow {
  body_hash: string;
  kind: string;
  doc_count: number;
  page_count: number;
  canonical_pdf: string;
  canonical_name: string;
  canonical_page: number;
  sample_text: string;
}

export interface PageClustersResponse {
  total: number;
  offset: number;
  limit: number;
  clusters: PageClusterRow[];
}

export interface PageOccurrence {
  path: string;
  name: string;
  dir: string;
  crawl_url?: string;
  size_bytes: number;
  doc_pages: number;
  page_num: number;
  word_count: number;
  is_canonical: boolean;
  exists: boolean;
}

export interface PageClusterDetailResponse {
  body_hash: string;
  kind: string;
  doc_count: number;
  page_count: number;
  sample_text: string;
  occurrences: PageOccurrence[];
}

export type ExactPageReviewStatus = "" | "approved" | "disapproved";

export interface ExactPageReview {
  status: ExactPageReviewStatus;
  note: string;
  updated_at: string;
}

export interface ExactPageClusterRow {
  exact_hash: string;
  kind: string;
  stratum?: string;
  doc_count: number;
  page_count: number;
  canonical_pdf: string;
  canonical_name: string;
  canonical_page: number;
  sample_text: string;
}

export interface ExactPageClustersResponse {
  total_clusters: number;
  total_pages_in_clusters: number;
  redundant_pages: number;
  approved: number;
  manual_approved?: number;
  disapproved: number;
  auto_approved?: boolean;
  auto_approved_at?: string | null;
  total: number;
  offset: number;
  limit: number;
  reviews: Record<string, ExactPageReview>;
  clusters: ExactPageClusterRow[];
}

export interface ExactPageSpotCheckResponse {
  seed: number;
  count: number;
  clusters: ExactPageClusterRow[];
}

export interface ExactPageClusterDetailResponse {
  exact_hash: string;
  kind: string;
  doc_count: number;
  page_count: number;
  sample_text: string;
  occurrences: PageOccurrence[];
}
