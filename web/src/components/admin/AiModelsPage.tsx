"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  activateFaceShapeModel,
  activatePreferenceModel,
  getFaceShapeModelInfo,
  getFaceShapeModels,
  getPreferenceModelInfo,
  getPreferenceModels,
} from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { formatMetric } from "@/components/admin/charts/chart-utils";
import { getAccessToken } from "@/lib/auth/session";
import type {
  AiModelKind,
  FaceShapeModelInfo,
  ModelVersionItem,
  ModelVersionList,
  PreferenceModelInfo,
  PreferenceNorm,
} from "@/types/admin-analytics";

export const PREFERENCE_NORM_LABELS_VI: Record<PreferenceNorm, string> = {
  rank: "Theo thứ hạng (rank)",
  none: "Không chuẩn hoá (none)",
};

interface ModelInfoState<T> {
  data: T | null;
  isLoading: boolean;
  error: string | null;
}

// Loads one model endpoint on its own, so a failing service only breaks its own card. Bump
// `reloadKey` to load it again (after switching the served version): the current `data` stays
// until the new one arrives, so callers show the spinner only while `isLoading && !data`. A
// failed load clears `data`. Also used by AiModelDetailPage, so `fetcher` must keep its identity
// between renders (useCallback).
export function useModelInfo<T>(
  fetcher: (token: string) => Promise<T>,
  fallbackError: string,
  reloadKey = 0,
): ModelInfoState<T> {
  const [data, setData] = useState<T | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setError("Vui lòng đăng nhập lại.");
          setIsLoading(false);
        }
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const result = await fetcher(token);
        if (!cancelled) setData(result);
      } catch (err) {
        if (!cancelled) {
          setData(null);
          setError(err instanceof ApiError ? err.message : fallbackError);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [fetcher, fallbackError, reloadKey]);

  return { data, isLoading, error };
}

interface ActivateModelVersionState {
  activatingVersion: string | null;
  message: string | null;
  error: string | null;
  activate: (version: string) => Promise<void>;
}

// "Dùng phiên bản này" (plan 2026-11-30-admin-ai-model-versions, T22/T23) — confirm, PUT
// …/active, then `onSettled` re-fetches what the page shows. Called after a failure too: a
// gateway timeout (504) can hide a switch that did happen. Inline feedback as in
// SagaSettingsPage; the service keeps the old version when the switch fails.
export function useActivateModelVersion(
  model: AiModelKind,
  onSettled: () => void,
): ActivateModelVersionState {
  const [activatingVersion, setActivatingVersion] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function activate(version: string) {
    if (!window.confirm(`Dùng phiên bản "${version}" cho các yêu cầu tiếp theo?`)) return;

    setError(null);
    setMessage(null);
    const token = getAccessToken();
    if (!token) {
      setError("Vui lòng đăng nhập lại.");
      return;
    }

    setActivatingVersion(version);
    try {
      if (model === "face-shape") {
        await activateFaceShapeModel(token, version);
      } else {
        await activatePreferenceModel(token, version);
      }
      setMessage(`Đã chuyển sang phiên bản ${version}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể đổi phiên bản mô hình.");
    } finally {
      setActivatingVersion(null);
      onSettled();
    }
  }

  return { activatingVersion, message, error, activate };
}

// Model card timestamps are ISO datetimes ("2026-10-05T04:01:08+00:00") — shown in Vietnam time.
export function formatDateTimeVi(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });
}

// Configured ranking weight (0.6 → "0,6"), same vi-VN number style as the metrics.
export function formatWeightVi(value: number): string {
  return value.toLocaleString("vi-VN", { maximumFractionDigits: 3 });
}

export function StatTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="admin-stat-card">
      <div className="admin-stat-card__label">{label}</div>
      <div className="admin-stat-card__value">{value}</div>
    </div>
  );
}

// "Huấn luyện lúc" comes from the active list item's trainedAt (the run's training time); the
// model-info createdAt (export time) is only the fallback when the list did not load.
interface ModelCardTimes {
  trainedAt: string | null;
  updatedAt: string | null;
}

function ModelTimesNote({ times, prefix }: { times: ModelCardTimes; prefix?: string }) {
  return (
    <p className="admin-model-card__note">
      {prefix}
      Huấn luyện lúc: {formatDateTimeVi(times.trainedAt)}
      {times.updatedAt && <> · Đổi lần cuối: {formatDateTimeVi(times.updatedAt)}</>}
    </p>
  );
}

function FaceShapeModelCard({ info, times }: { info: FaceShapeModelInfo; times: ModelCardTimes }) {
  if (info.method === "rule") {
    return (
      <>
        <p className="admin-model-card__status">
          <span className="admin-status-badge">Đang dùng rule-based</span>
        </p>
        <div className="admin-stats">
          <StatTile label="Phiên bản" value={info.modelVersion} />
          <StatTile label="Phương pháp" value="Rule-based" />
        </div>
        <p className="admin-model-card__note">
          Dáng mặt được xác định bằng luật từ tỉ lệ khuôn mặt, nên không có chỉ số đánh giá.
        </p>
      </>
    );
  }

  return (
    <>
      <p className="admin-model-card__status">
        <span className="admin-status-badge admin-status-badge--active">Đang dùng model ML</span>
      </p>
      <div className="admin-stats">
        <StatTile label="Phiên bản" value={info.modelVersion} />
        <StatTile label="Thuật toán" value={info.algorithm ?? "—"} />
        <StatTile label="Accuracy" value={formatMetric(info.metrics?.accuracy)} />
        <StatTile label="Macro-F1" value={formatMetric(info.metrics?.macroF1)} />
      </div>
      <ModelTimesNote times={{ ...times, trainedAt: times.trainedAt ?? info.createdAt }} />
    </>
  );
}

function PreferenceModelCard({
  info,
  times,
}: {
  info: PreferenceModelInfo;
  times: ModelCardTimes;
}) {
  const weights = (
    <div className="admin-stats">
      <StatTile label="Hệ số α" value={formatWeightVi(info.alpha)} />
      <StatTile label="Hệ số β" value={formatWeightVi(info.beta)} />
      <StatTile
        label="Chuẩn hoá PreferenceScore"
        value={PREFERENCE_NORM_LABELS_VI[info.preferenceNorm] ?? info.preferenceNorm}
      />
    </div>
  );

  if (!info.loaded) {
    return (
      <>
        <p className="admin-model-card__status">
          <span className="admin-status-badge">Chưa có model</span>
        </p>
        {weights}
        <p className="admin-model-card__note">
          Chưa nạp model PreferenceScore nên α hiệu dụng = 0: gợi ý chỉ dựa trên điểm hợp dáng mặt.
        </p>
      </>
    );
  }

  return (
    <>
      <p className="admin-model-card__status">
        <span className="admin-status-badge admin-status-badge--active">Đang dùng model</span>
      </p>
      <div className="admin-stats">
        <StatTile label="Phiên bản" value={info.version ?? "—"} />
        <StatTile label="Thuật toán" value={info.algorithm ?? "—"} />
        <StatTile label="NDCG@10" value={formatMetric(info.metrics?.ndcgAt10)} />
        <StatTile label="HitRate@10" value={formatMetric(info.metrics?.hitRateAt10)} />
      </div>
      {weights}
      <ModelTimesNote
        times={{ ...times, trainedAt: times.trainedAt ?? info.createdAt }}
        prefix={`Mục tiêu huấn luyện: ${info.objective ?? "—"} · `}
      />
    </>
  );
}

// Column headers of the two headline metrics, in API order (headlineMetrics always has 2 entries).
const HEADLINE_METRIC_LABELS: Record<AiModelKind, [string, string]> = {
  "face-shape": ["Accuracy", "Macro-F1"],
  preference: ["NDCG@10", "HitRate@10"],
};

interface ModelVersionsTableProps {
  model: AiModelKind;
  list: ModelVersionList<string>;
  canActivate: boolean;
  activatingVersion: string | null;
  onActivate: (version: string) => void;
}

export function modelDetailHref(model: AiModelKind, version: string): string {
  return `/admin/ai-models/${model}/${encodeURIComponent(version)}`;
}

// Versions of one model (plan 2026-11-30-admin-ai-model-versions, T22, AC1-AC4/AC11). The
// version column is "Tên phiên bản", never "Phiên bản": e2e/tests/admin.spec.ts reads the
// "Phiên bản" stat tile of each card.
function ModelVersionsTable({
  model,
  list,
  canActivate,
  activatingVersion,
  onActivate,
}: ModelVersionsTableProps) {
  const [firstMetric, secondMetric] = HEADLINE_METRIC_LABELS[model];

  if (list.items.length === 0) {
    return <div className="admin-table__empty">Chưa có phiên bản nào.</div>;
  }

  return (
    <div className="admin-model-versions__scroll">
      <div className="admin-table admin-model-versions__table">
        <div className="admin-table__row admin-table__row--model-versions admin-table__row--head">
          <span>Tên phiên bản</span>
          <span>Thuật toán</span>
          <span>Ngày huấn luyện</span>
          <span>{firstMetric}</span>
          <span>{secondMetric}</span>
          <span>Thao tác</span>
        </div>
        {list.items.map((item: ModelVersionItem) => (
          <div
            key={item.version}
            className={`admin-table__row admin-table__row--model-versions admin-table__row--body${
              item.isActive ? " admin-table__row--active" : ""
            }`}
          >
            <span className="admin-model-versions__name">
              <Link href={modelDetailHref(model, item.version)} className="admin-table__name">
                {item.version}
              </Link>
              {!item.hasReport && <span className="admin-table__tag">Chưa có báo cáo</span>}
            </span>
            <span>{item.algorithm ?? "—"}</span>
            <span>{formatDateTimeVi(item.trainedAt)}</span>
            <span>{formatMetric(item.headlineMetrics[0]?.value)}</span>
            <span>{formatMetric(item.headlineMetrics[1]?.value)}</span>
            <span className="admin-model-versions__actions">
              {item.isActive && (
                <span className="admin-status-badge admin-status-badge--active">Đang dùng</span>
              )}
              {!item.isActive && canActivate && (
                <button
                  type="button"
                  className="btn btn--outline btn--small admin-model-versions__activate"
                  disabled={activatingVersion !== null}
                  onClick={() => onActivate(item.version)}
                >
                  {activatingVersion === item.version ? "Đang đổi…" : "Dùng phiên bản này"}
                </button>
              )}
              <Link href={modelDetailHref(model, item.version)} className="admin-model-versions__link">
                Xem chi tiết
              </Link>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// Mode notice shown above the versions table (AC23/AC29): rule mode hides the activate buttons,
// popularity mode keeps them (activating a version is how the ranker is turned on).
export function modelModeNotice(model: AiModelKind, mode: string): string | null {
  if (model === "face-shape" && mode === "rule") {
    return "Service đang ở chế độ luật ngưỡng do cấu hình (FACE_SHAPE_CLASSIFIER=rule), nên không chọn được phiên bản trên trang này.";
  }
  if (model === "preference" && mode === "popularity") {
    return "Chưa nạp model PreferenceScore (chế độ độ phổ biến, α hiệu dụng = 0). Chọn một phiên bản để bật model.";
  }
  return null;
}

export function canActivateModel(model: AiModelKind, mode: string): boolean {
  return !(model === "face-shape" && mode === "rule");
}

interface ModelVersionsSectionProps {
  model: AiModelKind;
  versions: ModelInfoState<ModelVersionList<string>>;
  activation: ActivateModelVersionState;
}

function ModelVersionsSection({ model, versions, activation }: ModelVersionsSectionProps) {
  const notice = versions.data ? modelModeNotice(model, versions.data.mode) : null;

  return (
    <div className="admin-model-versions">
      <h3 className="admin-model-versions__title">Các phiên bản</h3>
      {activation.error && <p className="field-error">{activation.error}</p>}
      {activation.message && <p role="status">{activation.message}</p>}
      {versions.isLoading && !versions.data && (
        <LoadingState label="Đang tải danh sách phiên bản..." />
      )}
      {!versions.isLoading && versions.error && <ErrorState message={versions.error} />}
      {versions.data && (
        <>
          {notice && <p className="admin-model-versions__notice">{notice}</p>}
          <ModelVersionsTable
            model={model}
            list={versions.data}
            canActivate={canActivateModel(model, versions.data.mode)}
            activatingVersion={activation.activatingVersion}
            onActivate={(version) => void activation.activate(version)}
          />
        </>
      )}
    </div>
  );
}

function cardTimes(list: ModelVersionList<string> | null): ModelCardTimes {
  const active = list?.items.find((item) => item.isActive) ?? null;
  return { trainedAt: active?.trainedAt ?? null, updatedAt: list?.updatedAt ?? null };
}

// Model AI (plan 2026-09-29-15, T13, AC1-AC3; plan 2026-11-30-admin-ai-model-versions, T22) —
// the two AI models served: the face-shape classifier (face-processing-service) and the
// PreferenceScore ranker (recommendation-service). Each card loads independently and lists the
// model's versions; switching one re-fetches that card's info and list. Exactly two
// .admin-model-card blocks (e2e/tests/admin.spec.ts counts them).
export function AiModelsPage() {
  const [faceReloadKey, setFaceReloadKey] = useState(0);
  const [preferenceReloadKey, setPreferenceReloadKey] = useState(0);
  const reloadFace = useCallback(() => setFaceReloadKey((key) => key + 1), []);
  const reloadPreference = useCallback(() => setPreferenceReloadKey((key) => key + 1), []);

  const faceModel = useModelInfo(
    getFaceShapeModelInfo,
    "Không thể tải thông tin model dáng mặt.",
    faceReloadKey,
  );
  const faceVersions = useModelInfo<ModelVersionList<string>>(
    getFaceShapeModels,
    "Không thể tải danh sách phiên bản model dáng mặt.",
    faceReloadKey,
  );
  const faceActivation = useActivateModelVersion("face-shape", reloadFace);

  const preferenceModel = useModelInfo(
    getPreferenceModelInfo,
    "Không thể tải thông tin model gợi ý.",
    preferenceReloadKey,
  );
  const preferenceVersions = useModelInfo<ModelVersionList<string>>(
    getPreferenceModels,
    "Không thể tải danh sách phiên bản model gợi ý.",
    preferenceReloadKey,
  );
  const preferenceActivation = useActivateModelVersion("preference", reloadPreference);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">Model AI</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-model-card">
          <h2 className="admin-model-card__title">Nhận diện dáng mặt</h2>
          {faceModel.isLoading && !faceModel.data && (
            <LoadingState label="Đang tải thông tin model..." />
          )}
          {!faceModel.isLoading && faceModel.error && <ErrorState message={faceModel.error} />}
          {faceModel.data && (
            <FaceShapeModelCard info={faceModel.data} times={cardTimes(faceVersions.data)} />
          )}
          <ModelVersionsSection
            model="face-shape"
            versions={faceVersions}
            activation={faceActivation}
          />
        </div>

        <div className="admin-model-card">
          <h2 className="admin-model-card__title">Gợi ý sản phẩm (PreferenceScore)</h2>
          {preferenceModel.isLoading && !preferenceModel.data && (
            <LoadingState label="Đang tải thông tin model..." />
          )}
          {!preferenceModel.isLoading && preferenceModel.error && (
            <ErrorState message={preferenceModel.error} />
          )}
          {preferenceModel.data && (
            <PreferenceModelCard
              info={preferenceModel.data}
              times={cardTimes(preferenceVersions.data)}
            />
          )}
          <ModelVersionsSection
            model="preference"
            versions={preferenceVersions}
            activation={preferenceActivation}
          />
        </div>
      </section>
    </>
  );
}
