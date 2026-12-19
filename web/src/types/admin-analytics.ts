// Admin "Model AI" + "Hành vi người dùng" pages (plan 2026-09-29-15, T11). Shapes mirror the
// `data` of api-gateway's /api/admin/ai/* and /api/admin/analytics/* routes, which pass the
// face-processing-service / recommendation-service /admin/* responses through unchanged.

import type { FaceShapeTag } from "./product";

// `real` = every source except the simulator (default), `simulator` = simulated events only.
export type AnalyticsSource = "real" | "simulator" | "all";

// The 5 funnel steps, in funnel order. UNLIKE is deliberately not part of the admin stats.
export type FunnelEventType = "VIEW" | "TRY_ON" | "LIKE" | "ADD_TO_CART" | "PURCHASE";

export interface FaceShapeClassMetrics {
  precision: number | null;
  recall: number | null;
  f1: number | null;
  support: number | null;
}

export interface FaceShapeModelMetrics {
  accuracy: number | null;
  macroF1: number | null;
  perClass: Partial<Record<FaceShapeTag, FaceShapeClassMetrics>> | null;
}

// Rule mode: method "rule", modelVersion "rule-v0", everything else null.
export interface FaceShapeModelInfo {
  method: "ml" | "rule";
  modelVersion: string;
  algorithm: string | null;
  classes: string[] | null;
  metrics: FaceShapeModelMetrics | null;
  createdAt: string | null;
}

export interface PreferenceModelMetrics {
  ndcgAt10: number | null;
  hitRateAt10: number | null;
  precisionAt10: number | null;
  recallAt10: number | null;
}

// PREFERENCE_NORM: how PreferenceScores are rescaled before FinalScore — `rank` = rank-normalized
// within the candidate list, `none` = raw model score.
export type PreferenceNorm = "none" | "rank";

// loaded=false (legacy mode) → version/algorithm/objective/createdAt/metrics are null;
// alpha/beta/preferenceNorm are always the configured values.
export interface PreferenceModelInfo {
  loaded: boolean;
  version: string | null;
  algorithm: string | null;
  objective: string | null;
  createdAt: string | null;
  metrics: PreferenceModelMetrics | null;
  alpha: number;
  beta: number;
  preferenceNorm: PreferenceNorm;
}

// Model versions (plan 2026-11-30-admin-ai-model-versions, T21) — mirror the `data` of
// api-gateway's /api/admin/ai/{face-shape,preference}-models* routes, which pass the
// face-processing-service / recommendation-service /admin/models* responses through unchanged.

// The `[model]` segment of /admin/ai-models/[model]/[version] (web only, not an API field).
export type AiModelKind = "face-shape" | "preference";

// Face: "ml" = a model is served, "rule" = FACE_SHAPE_CLASSIFIER=rule (activation refused).
export type FaceShapeModelMode = "ml" | "rule";
// Preference: "popularity" = no model loaded; activating a version switches to "model".
export type PreferenceModelMode = "model" | "popularity";

// Always 2 entries, in this order. Face: accuracy, macroF1. Preference: ndcgAt10, hitRateAt10.
export interface ModelHeadlineMetric {
  key: string;
  value: number | null;
}

// Card-derived strings are null when the version's model_card.json lacks the key.
export interface ModelVersionItem {
  version: string;
  algorithm: string | null;
  trainedAt: string | null;
  headlineMetrics: ModelHeadlineMetric[];
  isActive: boolean;
  hasReport: boolean;
}

// `activeVersion` is null (and no item is active) in "rule" / "popularity" mode. `updatedAt` /
// `updatedBy` describe the last switch made on the admin page; null when none applies.
export interface ModelVersionList<Mode extends string> {
  mode: Mode;
  activeVersion: string | null;
  updatedAt: string | null;
  updatedBy: string | null;
  items: ModelVersionItem[];
}

export type FaceShapeModelList = ModelVersionList<FaceShapeModelMode>;
export type PreferenceModelList = ModelVersionList<PreferenceModelMode>;

// Body of PUT …/active.
export interface ActivateModelRequest {
  version: string;
}

// One PNG of a version's report folder; the bytes come from the file endpoint.
export interface ModelReportImageRef {
  name: string;
}

export interface ModelReportFile {
  name: string;
  contentType: string;
  dataBase64: string;
}

export interface FaceShapeComparisonRow {
  algo: string;
  name: string | null;
  accuracy: number | null;
  macroPrecision: number | null;
  macroRecall: number | null;
  macroF1: number | null;
  weightedF1: number | null;
  cvMacroF1: number | null;
  brier: number | null;
  isBest: boolean;
}

export interface FaceShapeModelReport {
  comparison: FaceShapeComparisonRow[];
  images: ModelReportImageRef[];
}

export interface FaceShapeModelDetailMetrics {
  accuracy: number | null;
  macroF1: number | null;
  brier: number | null;
  nTest: number | null;
  cvMacroF1: number | null;
  cvFolds: number | null;
  cvMacroF1Calibrated: number | null;
  perClass: Partial<Record<FaceShapeTag, FaceShapeClassMetrics>> | null;
}

export type DataSplit = "train" | "val" | "test";

export interface FaceShapeTrainingData {
  nImages: number | null;
  nPersons: number | null;
  personsPerSplit: Partial<Record<DataSplit, number | null>> | null;
  counts: Partial<Record<DataSplit, Partial<Record<FaceShapeTag, number>>>> | null;
}

// `calibration` / `selection` are missing from older cards (v1) → null; any other card key may be
// null too when the card lacks it.
export interface FaceShapeModelDetail {
  version: string;
  algorithm: string | null;
  estimator: string | null;
  trainedAt: string | null;
  createdAt: string | null;
  isActive: boolean;
  modelSizeMb: number | null;
  bestParams: Record<string, unknown> | null;
  calibration: Record<string, unknown> | null;
  selection: string | null;
  classes: string[] | null;
  featureNames: string[] | null;
  featureSchemaVersion: string | null;
  metrics: FaceShapeModelDetailMetrics;
  trainingData: FaceShapeTrainingData;
  libraryVersions: Record<string, unknown> | null;
  report: FaceShapeModelReport | null;
}

// A test metric with its bootstrap confidence interval; the bounds are null for counts
// (n_users, coverage@10).
export interface MetricWithCi {
  mean: number | null;
  ciLow: number | null;
  ciHigh: number | null;
}

export interface PreferenceComparisonRow {
  key: string;
  valNdcgAt10: number | null;
  ndcgAt10: MetricWithCi;
  hitRateAt10: MetricWithCi;
  isBest: boolean;
}

export interface PreferenceModelReport {
  comparison: PreferenceComparisonRow[];
  images: ModelReportImageRef[];
}

export type PreferenceTestMetricKey =
  | "ndcgAt5"
  | "ndcgAt10"
  | "hitRateAt5"
  | "hitRateAt10"
  | "precisionAt5"
  | "precisionAt10"
  | "recallAt5"
  | "recallAt10";

export interface PreferenceModelDetailMetrics {
  valNdcgAt10: number | null;
  brierVal: number | null;
  brierTest: number | null;
  nUsers: number | null;
  coverageAt10: number | null;
  test: Record<PreferenceTestMetricKey, MetricWithCi>;
}

export interface PreferenceTrainingData {
  source: string | null;
  users: number | null;
  items: number | null;
  events: number | null;
  catalogSource: string | null;
  seeds: Record<string, unknown> | null;
}

// `report/public_validation.json`: the ranking protocol re-run on public real behavior logs.
export interface PublicValidationDataset {
  key: string;
  name: string;
  citation: string | null;
  users: number | null;
  items: number | null;
  events: number | null;
  testUsers: number | null;
  featureCount: number | null;
  pValueVsPopularity: number | null;
  rows: PreferenceComparisonRow[];
}

export interface PublicValidation {
  generatedAt: string | null;
  protocol: string | null;
  note: string | null;
  datasets: PublicValidationDataset[];
}

// Card-derived values are null when the card lacks the key.
export interface PreferenceModelDetail {
  version: string;
  algorithm: string | null;
  objective: string | null;
  labelDefinition: string | null;
  trainedAt: string | null;
  createdAt: string | null;
  isActive: boolean;
  modelSizeMb: number | null;
  bestParams: Record<string, unknown> | null;
  calibration: Record<string, unknown> | null;
  featureNames: string[];
  featureSchemaVersion: string | null;
  usesFaceShapeFeatures: boolean | null;
  priceBandEdges: number[];
  metrics: PreferenceModelDetailMetrics;
  trainingData: PreferenceTrainingData;
  libraryVersions: Record<string, unknown> | null;
  // Current service ranking settings, not part of the card.
  ranking: { alpha: number; beta: number; preferenceNorm: PreferenceNorm };
  report: PreferenceModelReport | null;
  // Absent on older services; null when the version has no public_validation.json.
  publicValidation?: PublicValidation | null;
}

export interface AnalyticsRange {
  from: string; // YYYY-MM-DD, inclusive (Asia/Ho_Chi_Minh calendar day)
  to: string; // YYYY-MM-DD, inclusive
}

export interface AnalyticsRangeParams {
  from?: string;
  to?: string;
}

export interface AnalyticsEventsParams extends AnalyticsRangeParams {
  source?: AnalyticsSource;
}

export interface TopProductsParams extends AnalyticsEventsParams {
  eventType?: FunnelEventType;
  limit?: number;
}

export interface DailyEventCount {
  date: string; // YYYY-MM-DD
  counts: Record<FunnelEventType, number>;
}

// One entry per day of the range, ascending, zeros filled.
export interface DailyEventCounts extends AnalyticsRange {
  source: AnalyticsSource;
  days: DailyEventCount[];
}

export interface FunnelStep {
  eventType: FunnelEventType;
  users: number;
  // users[i] / users[i-1]; null for the first step and when the previous step is 0.
  conversionFromPrevious: number | null;
}

export interface Funnel extends AnalyticsRange {
  source: AnalyticsSource;
  steps: FunnelStep[];
}

export interface TopProductItem {
  productId: string;
  count: number;
  // null when the product is no longer in the published catalog (or the catalog was unreachable).
  name: string | null;
  slug: string | null;
  thumbnailUrl: string | null;
}

export interface TopProducts extends AnalyticsRange {
  source: AnalyticsSource;
  eventType: FunnelEventType;
  items: TopProductItem[];
}

export interface FaceShapeCount {
  faceShape: FaceShapeTag;
  count: number;
}

// Always 6 items in FaceShape enum order. Not filtered by source.
export interface FaceShapeDistribution extends AnalyticsRange {
  total: number;
  items: FaceShapeCount[];
}
