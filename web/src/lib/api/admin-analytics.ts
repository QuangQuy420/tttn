// Admin "Model AI" + "Hành vi người dùng" calls (plan 2026-09-29-15, T11). Calls api-gateway's
// admin-analytics.controller.ts (@Controller('api/admin/ai') / ('api/admin/analytics')), which
// requires `order:manage` and forwards to face-processing-service / recommendation-service
// /admin/*. The gateway DTOs use forbidNonWhitelisted, so each function sends ONLY the query
// params its route accepts — an extra param is rejected with 400.

import type {
  ActivateModelRequest,
  AnalyticsEventsParams,
  AnalyticsRangeParams,
  DailyEventCounts,
  FaceShapeDistribution,
  FaceShapeModelDetail,
  FaceShapeModelInfo,
  FaceShapeModelList,
  Funnel,
  ModelReportFile,
  PreferenceModelDetail,
  PreferenceModelInfo,
  PreferenceModelList,
  TopProducts,
  TopProductsParams,
} from "@/types/admin-analytics";
import { authHeaders } from "./auth-headers";
import { apiFetchData } from "./client";

function rangeQuery(params: AnalyticsRangeParams): URLSearchParams {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  return query;
}

function eventsQuery(params: AnalyticsEventsParams): URLSearchParams {
  const query = rangeQuery(params);
  if (params.source) query.set("source", params.source);
  return query;
}

function withQuery(path: string, query: URLSearchParams): string {
  const queryString = query.toString();
  return `${path}${queryString ? `?${queryString}` : ""}`;
}

function adminGet<T>(token: string, path: string): Promise<T> {
  return apiFetchData<T>(path, {
    method: "GET",
    headers: authHeaders(token),
  });
}

export function getFaceShapeModelInfo(token: string): Promise<FaceShapeModelInfo> {
  return adminGet<FaceShapeModelInfo>(token, "/admin/ai/face-shape-model");
}

export function getPreferenceModelInfo(token: string): Promise<PreferenceModelInfo> {
  return adminGet<PreferenceModelInfo>(token, "/admin/ai/preference-model");
}

// Model versions (plan 2026-11-30-admin-ai-model-versions, T21) — list / detail / one report PNG
// (base64 in JSON, so it goes through the authenticated gateway) / switch the served version.
const FACE_SHAPE_MODELS_PATH = "/admin/ai/face-shape-models";
const PREFERENCE_MODELS_PATH = "/admin/ai/preference-models";

function versionPath(basePath: string, version: string): string {
  return `${basePath}/${encodeURIComponent(version)}`;
}

function reportFilePath(basePath: string, version: string, name: string): string {
  return `${versionPath(basePath, version)}/files/${encodeURIComponent(name)}`;
}

function activateModel<T>(token: string, basePath: string, version: string): Promise<T> {
  const payload: ActivateModelRequest = { version };
  return apiFetchData<T>(`${basePath}/active`, {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}

export function getFaceShapeModels(token: string): Promise<FaceShapeModelList> {
  return adminGet<FaceShapeModelList>(token, FACE_SHAPE_MODELS_PATH);
}

export function getFaceShapeModelDetail(token: string, version: string): Promise<FaceShapeModelDetail> {
  return adminGet<FaceShapeModelDetail>(token, versionPath(FACE_SHAPE_MODELS_PATH, version));
}

export function getFaceShapeModelFile(
  token: string,
  version: string,
  name: string,
): Promise<ModelReportFile> {
  return adminGet<ModelReportFile>(token, reportFilePath(FACE_SHAPE_MODELS_PATH, version, name));
}

// Returns the full list after the switch.
export function activateFaceShapeModel(token: string, version: string): Promise<FaceShapeModelList> {
  return activateModel<FaceShapeModelList>(token, FACE_SHAPE_MODELS_PATH, version);
}

export function getPreferenceModels(token: string): Promise<PreferenceModelList> {
  return adminGet<PreferenceModelList>(token, PREFERENCE_MODELS_PATH);
}

export function getPreferenceModelDetail(
  token: string,
  version: string,
): Promise<PreferenceModelDetail> {
  return adminGet<PreferenceModelDetail>(token, versionPath(PREFERENCE_MODELS_PATH, version));
}

export function getPreferenceModelFile(
  token: string,
  version: string,
  name: string,
): Promise<ModelReportFile> {
  return adminGet<ModelReportFile>(token, reportFilePath(PREFERENCE_MODELS_PATH, version, name));
}

// Returns the full list after the switch (mode becomes "model" when it was "popularity").
export function activatePreferenceModel(
  token: string,
  version: string,
): Promise<PreferenceModelList> {
  return activateModel<PreferenceModelList>(token, PREFERENCE_MODELS_PATH, version);
}

export function getDailyEventCounts(
  token: string,
  params: AnalyticsEventsParams = {},
): Promise<DailyEventCounts> {
  return adminGet<DailyEventCounts>(token, withQuery("/admin/analytics/events/daily", eventsQuery(params)));
}

export function getFunnel(token: string, params: AnalyticsEventsParams = {}): Promise<Funnel> {
  return adminGet<Funnel>(token, withQuery("/admin/analytics/funnel", eventsQuery(params)));
}

export function getTopProducts(token: string, params: TopProductsParams = {}): Promise<TopProducts> {
  const query = eventsQuery(params);
  if (params.eventType) query.set("eventType", params.eventType);
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  return adminGet<TopProducts>(token, withQuery("/admin/analytics/top-products", query));
}

// Face-shape distribution has no `source` filter (face analyses are not behavior events).
export function getFaceShapeDistribution(
  token: string,
  params: AnalyticsRangeParams = {},
): Promise<FaceShapeDistribution> {
  return adminGet<FaceShapeDistribution>(
    token,
    withQuery("/admin/analytics/face-shapes", rangeQuery(params)),
  );
}
