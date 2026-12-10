/**
 * CAD Vision API TypeScript 타입 정의
 * FastAPI Pydantic 스키마에서 매핑
 */

// ── Response Models ──

export interface DrawingRecord {
  drawing_id: string;
  file_path: string;
  file_name: string;
  ocr_text: string;
  part_numbers: string[];
  dimensions: string[];
  materials: string[];
  category: string;
  description: string;
  yolo_confidence: number;
  yolo_needs_review: boolean;
  detected_regions: Record<string, unknown>[];
  dxf_path: string;
  similar_drawings: SimilarDrawing[];
  registered_at: string;
  revision: number;
  source_kind?: string;
  has_original?: boolean;
  has_svg?: boolean;
  text_diff?: number;
}

export interface ScanVector {
  state: "none" | "queued" | "running" | "ready" | "failed";
  error: string;
  seconds: number;
  line_recall: number | null;
  line_precision: number | null;
  only_clean: string[];
  only_clean_total: number;
  only_vector: string[];
  only_vector_total: number;
  model: string;
  revision: string;
}

export interface ScanInfo {
  scan_id: string;
  status: "cleaned" | "registering" | "registered";
  file_stem: string;
  width: number;
  height: number;
  corners: [number, number][];
  paper_found: boolean;
  low_res: boolean;
  long_side: number;
  inverted: boolean;
  drawing_id: string;
  vector: ScanVector;
  vectorizer_available: boolean;
}

export interface SimilarDrawing {
  drawing_id: string;
  score: number;
  file_name: string;
  file_path: string;
}

export interface SearchResult {
  drawing_id: string;
  score: number;
  distance: number;
  file_path: string;
  file_name: string;
  category: string;
  metadata: Record<string, unknown>;
}

export interface UnifiedSearchResult {
  record_id: string;
  score: number;
  channel_scores: Record<string, number>;
  metadata: Record<string, unknown>;
  thumbnail_path: string;
}

export interface PaginatedResponse {
  items: DrawingRecord[];
  total: number;
  page: number;
  page_size: number;
}

export interface StatsResponse {
  total_drawings: number;
  image_collection_count: number;
  text_collection_count: number;
  gnn_collection_count: number;
  categories: string[];
  category_counts?: Record<string, number>;
  ollama_status: string;         // "healthy" | "unhealthy" | ""
  ollama_model?: string;         // may not exist in response
  ollama_healthy?: boolean;      // may not exist in response
  yolo_cls_enabled: boolean;
  yolo_det_enabled: boolean;
  gnn_enabled: boolean;
  vectorizer_available?: boolean;  // 옛 서버에는 없는 값
}

/** Helper: determine if Ollama is connected from stats */
export function isOllamaConnected(stats: StatsResponse | undefined): boolean {
  if (!stats) return false;
  if (stats.ollama_healthy === true) return true;
  if (stats.ollama_status === "healthy") return true;
  return false;
}

export interface DescribeResponse {
  drawing_id: string;
  description: string;
}

export interface AskResponse {
  drawing_id: string;
  question: string;
  answer: string;
}

export interface ClassifyResponse {
  category: string;
  confidence: number;
  needs_review: boolean;
  top_k: { category: string; confidence: number }[];
}

export interface BOMEntry {
  item_no: number;
  part_name: string;
  quantity: number;
  material: string;
  specification: string;
}

export interface BOMResponse {
  entries: BOMEntry[];
  confidence: number;
  source: string; // "regex" | "llm" | "none"
}

/** core/dxf_diff.py: 레이어 이름 목록 셋. added는 B에만, removed는 A에만 있는 레이어다. */
export interface DXFDiffResponse {
  matched_count: number;
  only_in_a_count: number;
  only_in_b_count: number;
  layer_diff: { added?: string[]; removed?: string[]; common?: string[] };
  summary: {
    entity_count_a?: number;
    entity_count_b?: number;
    matched_count?: number;
    only_in_a_count?: number;
    only_in_b_count?: number;
    similarity_score?: number;
  };
}

/** core/dimension_parser.py의 ParsedDimension. */
export interface ParsedDimension {
  value: number;
  unit: string;
  dim_type: string; // length, angle, thread, tolerance, diameter
  label: string;
  raw_text: string;
  tolerance_plus: number;
  tolerance_minus: number;
}

export interface DimensionCompareResponse {
  matched: { a: ParsedDimension; b: ParsedDimension }[];
  changed: { a: ParsedDimension; b: ParsedDimension; diff: number }[];
  only_in_a: ParsedDimension[];
  only_in_b: ParsedDimension[];
  similarity: number;
}

export interface VersionHistoryResponse {
  versions: Record<string, number>;
  total_parts: number;
}

/** feedback_store.py의 get_feedback_stats. */
export interface FeedbackStatsResponse {
  total: number;
  relevant: number;
  irrelevant: number;
  not_rated: number;
  by_category: Record<string, { total: number; relevant: number; irrelevant: number }>;
}

export interface BatchRegisterResult {
  total: number;
  success: number;
  failed: number;
  results: {
    status: "ok" | "error" | "skipped";
    file: string;
    drawing_id?: string;
    category?: string;
    error?: string;
    reason?: string;
  }[];
}

// ── Request Models ──

export interface TextSearchRequest {
  query: string;
  top_k?: number;
  category?: string;
}

export interface UnifiedSearchRequest {
  text?: string;
  part_number?: string;
  channels?: ("text" | "image" | "gnn" | "part_number")[];
  top_k?: number;
  category?: string;
}

export interface AskRequest {
  question: string;
}

// ── UI Models ──

export interface CategoryCount {
  name: string;
  count: number;
}

export type PageName =
  | "dashboard"
  | "register"
  | "search"
  | "analysis"
  | "dxf-viewer"
  | "stl-viewer"
  | "tools";
