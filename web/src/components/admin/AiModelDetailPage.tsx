"use client";

import Link from "next/link";
import { useCallback, useState, type ReactNode } from "react";
import {
  getFaceShapeModelDetail,
  getFaceShapeModels,
  getPreferenceModelDetail,
  getPreferenceModels,
} from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { formatCount, formatMetric } from "@/components/admin/charts/chart-utils";
import {
  PREFERENCE_NORM_LABELS_VI,
  StatTile,
  canActivateModel,
  formatDateTimeVi,
  formatWeightVi,
  modelModeNotice,
  useActivateModelVersion,
  useModelInfo,
} from "@/components/admin/AiModelsPage";
import { ModelReportImage } from "@/components/admin/ModelReportImage";
import { FACE_SHAPE_LABELS_VI } from "@/lib/labels";
import type { FaceShapeTag } from "@/types/product";
import type {
  AiModelKind,
  DataSplit,
  FaceShapeModelDetail,
  MetricWithCi,
  ModelReportImageRef,
  ModelVersionList,
  PreferenceModelDetail,
  PreferenceTestMetricKey,
  PublicValidation,
} from "@/types/admin-analytics";

interface AiModelDetailPageProps {
  model: AiModelKind;
  version: string;
}

const MODEL_TITLES_VI: Record<AiModelKind, string> = {
  "face-shape": "Nhận diện dáng mặt",
  preference: "Gợi ý sản phẩm (PreferenceScore)",
};

const DATA_SPLITS: DataSplit[] = ["train", "val", "test"];

const DATA_SPLIT_LABELS_VI: Record<DataSplit, string> = {
  train: "Huấn luyện (train)",
  val: "Kiểm định (val)",
  test: "Kiểm tra (test)",
};

// Method names of the face-shape comparison table; ML rows keep the name from the report.
const FACE_METHOD_LABELS_VI: Record<string, string> = {
  rule_v0: "Luật ngưỡng cũ (rule v0)",
  rule_v1_literature: "Luật ngưỡng v1 (ngưỡng theo tài liệu)",
  rule_v1_fitted: "Luật ngưỡng v1 (ngưỡng học từ dữ liệu)",
};

// Model keys of preference_results.json → display names.
const PREFERENCE_MODEL_LABELS_VI: Record<string, string> = {
  popularity: "Độ phổ biến",
  content: "Theo nội dung (content-based)",
  lr: "Logistic Regression",
  rf: "Random Forest",
  xgb: "XGBoost (phân loại)",
  xgbrank: "XGBoost ranker",
};

const PREFERENCE_TEST_ROWS: { label: string; at5: PreferenceTestMetricKey; at10: PreferenceTestMetricKey }[] = [
  { label: "NDCG", at5: "ndcgAt5", at10: "ndcgAt10" },
  { label: "HitRate", at5: "hitRateAt5", at10: "hitRateAt10" },
  { label: "Precision", at5: "precisionAt5", at10: "precisionAt10" },
  { label: "Recall", at5: "recallAt5", at10: "recallAt10" },
];

// Image groups of the report, by file-name prefix; anything else lands in "Hình khác".
const IMAGE_GROUPS: Record<AiModelKind, { title: string; test: (name: string) => boolean }[]> = {
  "face-shape": [
    { title: "Ma trận nhầm lẫn", test: (name) => name.startsWith("confusion_") },
    { title: "Hiệu chỉnh xác suất", test: (name) => name.startsWith("calibration_") },
  ],
  preference: [
    { title: "Đánh giá mô hình", test: (name) => !name.startsWith("hybrid_") },
    { title: "Nghiên cứu hệ số α/β", test: (name) => name.startsWith("hybrid_") },
  ],
};

// `selection` of the face card: which score picked the exported model. Unknown values as is.
const SELECTION_LABELS_VI: Record<string, string> = {
  calibrated_cv: "Điểm kiểm định chéo sau hiệu chỉnh",
};

function formatSelectionVi(selection: string | null): string {
  if (!selection) return "—";
  return SELECTION_LABELS_VI[selection] ?? selection;
}

function faceShapeLabel(shape: string): string {
  const label = FACE_SHAPE_LABELS_VI[shape as FaceShapeTag];
  return label ? `${label} (${shape})` : shape;
}

function formatCountOrDash(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return formatCount(value);
}

// 0.2354 [0.2203 – 0.2500]; the interval is left out when the service has none.
function formatMetricWithCi(metric: MetricWithCi | null | undefined): string {
  if (!metric) return "—";
  const mean = formatMetric(metric.mean);
  if (metric.ciLow === null || metric.ciHigh === null) return mean;
  return `${mean} [${formatMetric(metric.ciLow)} – ${formatMetric(metric.ciHigh)}]`;
}

function formatParamValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return value.toLocaleString("vi-VN", { maximumFractionDigits: 4 });
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function formatSizeMb(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return "—";
  return `${value.toLocaleString("vi-VN", { maximumFractionDigits: 2 })} MB`;
}

function groupImages(model: AiModelKind, images: ModelReportImageRef[]) {
  const groups = IMAGE_GROUPS[model].map((group) => ({
    title: group.title,
    images: images.filter((image) => group.test(image.name)),
  }));
  const grouped = new Set(groups.flatMap((group) => group.images.map((image) => image.name)));
  const others = images.filter((image) => !grouped.has(image.name));
  if (others.length > 0) groups.push({ title: "Hình khác", images: others });
  return groups.filter((group) => group.images.length > 0);
}

function DetailSection({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="admin-model-detail__section">
      <h2 className="admin-model-detail__title">{title}</h2>
      {note && <p className="admin-model-detail__note">{note}</p>}
      {children}
    </section>
  );
}

// Key → value list (best params, calibration, library versions, seeds).
function ParamList({ values }: { values: Record<string, unknown> | null }) {
  const entries = values ? Object.entries(values) : [];
  if (entries.length === 0) return <span>—</span>;
  return (
    <ul className="admin-model-detail__params">
      {entries.map(([key, value]) => (
        <li key={key}>
          <code>{key}</code> = {formatParamValue(value)}
        </li>
      ))}
    </ul>
  );
}

function InfoList({ rows }: { rows: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="admin-model-detail__info">
      {rows.map((row) => (
        <div key={row.label} className="admin-model-detail__info-row">
          <dt>{row.label}</dt>
          <dd>{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function FeatureList({ names }: { names: string[] }) {
  return (
    <details className="admin-model-detail__features">
      <summary>{names.length} đặc trưng</summary>
      <p>
        {names.map((name) => (
          <code key={name}>{name}</code>
        ))}
      </p>
    </details>
  );
}

function ReportImages({
  model,
  version,
  images,
}: {
  model: AiModelKind;
  version: string;
  images: ModelReportImageRef[];
}) {
  if (images.length === 0) {
    return <div className="admin-table__empty">Chưa có hình báo cáo.</div>;
  }
  return (
    <>
      {groupImages(model, images).map((group) => (
        <div key={group.title} className="admin-model-report">
          <h3 className="admin-model-report__title">{group.title}</h3>
          <div className="admin-model-report__grid">
            {group.images.map((image) => (
              <ModelReportImage key={image.name} model={model} version={version} name={image.name} />
            ))}
          </div>
        </div>
      ))}
    </>
  );
}

function NoReport() {
  return <div className="admin-table__empty">Chưa có báo cáo</div>;
}

function BestBadge() {
  return <span className="admin-status-badge admin-status-badge--active">Phiên bản này</span>;
}

function FaceShapeDetail({ detail }: { detail: FaceShapeModelDetail }) {
  const { metrics, trainingData, report } = detail;
  const classes = detail.classes ?? [];

  return (
    <>
      <DetailSection title="Thông tin huấn luyện">
        <div className="admin-stats">
          <StatTile label="Thuật toán" value={detail.algorithm ?? "—"} />
          <StatTile label="Ngày huấn luyện" value={formatDateTimeVi(detail.trainedAt)} />
          <StatTile label="Kích thước model" value={formatSizeMb(detail.modelSizeMb)} />
          <StatTile label="Lược đồ đặc trưng" value={detail.featureSchemaVersion ?? "—"} />
        </div>
        <InfoList
          rows={[
            { label: "Bộ ước lượng", value: detail.estimator ? <code>{detail.estimator}</code> : "—" },
            { label: "Tham số tốt nhất", value: <ParamList values={detail.bestParams} /> },
            { label: "Hiệu chỉnh xác suất", value: <ParamList values={detail.calibration} /> },
            { label: "Cách chọn model", value: formatSelectionVi(detail.selection) },
            { label: "Các lớp", value: classes.map(faceShapeLabel).join(", ") || "—" },
            { label: "Đặc trưng", value: <FeatureList names={detail.featureNames ?? []} /> },
            { label: "Thư viện", value: <ParamList values={detail.libraryVersions} /> },
            { label: "Ngày xuất model", value: formatDateTimeVi(detail.createdAt) },
          ]}
        />
      </DetailSection>

      <DetailSection
        title="Dữ liệu huấn luyện"
        note="Dữ liệu được chia theo người: ảnh của cùng một người chỉ nằm trong một tập."
      >
        <div className="admin-stats">
          <StatTile label="Số ảnh" value={formatCountOrDash(trainingData.nImages)} />
          <StatTile label="Số người" value={formatCountOrDash(trainingData.nPersons)} />
        </div>
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-splits admin-table__row--head">
              <span>Tập</span>
              <span>Số người</span>
              {classes.map((shape) => (
                <span key={shape}>{FACE_SHAPE_LABELS_VI[shape as FaceShapeTag] ?? shape}</span>
              ))}
              <span>Tổng ảnh</span>
            </div>
            {DATA_SPLITS.map((split) => {
              const counts = trainingData.counts?.[split] ?? {};
              const total = Object.values(counts).reduce<number>((sum, count) => sum + (count ?? 0), 0);
              return (
                <div
                  key={split}
                  className="admin-table__row admin-table__row--model-splits admin-table__row--body"
                >
                  <span className="admin-table__name">{DATA_SPLIT_LABELS_VI[split]}</span>
                  <span>{formatCountOrDash(trainingData.personsPerSplit?.[split])}</span>
                  {classes.map((shape) => (
                    <span key={shape}>{formatCountOrDash(counts[shape as FaceShapeTag])}</span>
                  ))}
                  <span>{formatCount(total)}</span>
                </div>
              );
            })}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title="Chỉ số đánh giá"
        note="Accuracy, Macro-F1 và Brier đo trên tập kiểm tra; CV macro-F1 là điểm kiểm định chéo theo nhóm người trên tập huấn luyện + kiểm định."
      >
        <div className="admin-stats">
          <StatTile label="Accuracy" value={formatMetric(metrics.accuracy)} />
          <StatTile label="Macro-F1" value={formatMetric(metrics.macroF1)} />
          <StatTile label="Brier (càng thấp càng tốt)" value={formatMetric(metrics.brier)} />
          <StatTile label="Số ảnh kiểm tra" value={formatCountOrDash(metrics.nTest)} />
          <StatTile
            label={`CV macro-F1 (${metrics.cvFolds ?? "—"} fold)`}
            value={formatMetric(metrics.cvMacroF1)}
          />
          {metrics.cvMacroF1Calibrated !== null && (
            <StatTile
              label="CV macro-F1 sau hiệu chỉnh"
              value={formatMetric(metrics.cvMacroF1Calibrated)}
            />
          )}
        </div>
      </DetailSection>

      <DetailSection title="Chỉ số theo dáng mặt" note="Đo trên tập kiểm tra.">
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-classes admin-table__row--head">
              <span>Dáng mặt</span>
              <span>Precision</span>
              <span>Recall</span>
              <span>F1</span>
              <span>Số ảnh</span>
            </div>
            {classes.map((shape) => {
              const row = metrics.perClass?.[shape as FaceShapeTag];
              return (
                <div
                  key={shape}
                  className="admin-table__row admin-table__row--model-classes admin-table__row--body"
                >
                  <span className="admin-table__name">{faceShapeLabel(shape)}</span>
                  <span>{formatMetric(row?.precision)}</span>
                  <span>{formatMetric(row?.recall)}</span>
                  <span>{formatMetric(row?.f1)}</span>
                  <span>{formatCountOrDash(row?.support)}</span>
                </div>
              );
            })}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title="So sánh các phương pháp"
        note="Cùng lần chạy, cùng tập kiểm tra. Dòng được tô là phương pháp của phiên bản này."
      >
        {!report && <NoReport />}
        {report && report.comparison.length === 0 && (
          <div className="admin-table__empty">Báo cáo không có bảng so sánh.</div>
        )}
        {report && report.comparison.length > 0 && (
          <div className="admin-model-detail__scroll">
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--face-comparison admin-table__row--head">
                <span>Phương pháp</span>
                <span>Accuracy</span>
                <span>Macro precision</span>
                <span>Macro recall</span>
                <span>Macro-F1</span>
                <span>Weighted F1</span>
                <span>CV macro-F1</span>
                <span>Brier</span>
              </div>
              {report.comparison.map((row) => (
                <div
                  key={row.algo}
                  className={`admin-table__row admin-table__row--face-comparison admin-table__row--body${
                    row.isBest ? " admin-table__row--best" : ""
                  }`}
                >
                  <span className="admin-model-detail__method">
                    <span className="admin-table__name">{FACE_METHOD_LABELS_VI[row.algo] ?? row.name ?? row.algo}</span>
                    {row.isBest && <BestBadge />}
                  </span>
                  <span>{formatMetric(row.accuracy)}</span>
                  <span>{formatMetric(row.macroPrecision)}</span>
                  <span>{formatMetric(row.macroRecall)}</span>
                  <span>{formatMetric(row.macroF1)}</span>
                  <span>{formatMetric(row.weightedF1)}</span>
                  <span>{formatMetric(row.cvMacroF1)}</span>
                  <span>{formatMetric(row.brier)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailSection>

      <DetailSection title="Hình báo cáo">
        {report ? (
          <ReportImages model="face-shape" version={detail.version} images={report.images} />
        ) : (
          <NoReport />
        )}
      </DetailSection>
    </>
  );
}

function formatPValue(value: number | null): string {
  if (value === null) return "—";
  return value < 0.001 ? "< 0,001" : formatMetric(value);
}

function PublicValidationSection({ validation }: { validation: PublicValidation }) {
  return (
    <DetailSection
      title="Kiểm chứng trên dữ liệu hành vi thật"
      note={[validation.protocol, validation.note].filter(Boolean).join(" ")}
    >
      {validation.datasets.map((dataset) => (
        <div key={dataset.key} className="admin-model-report">
          <h3 className="admin-model-report__title">
            {dataset.name}
            {dataset.citation ? ` — ${dataset.citation}` : ""}
          </h3>
          <div className="admin-stats">
            <StatTile label="Số người dùng" value={formatCountOrDash(dataset.users)} />
            <StatTile label="Số sản phẩm" value={formatCountOrDash(dataset.items)} />
            <StatTile label="Số event" value={formatCountOrDash(dataset.events)} />
            <StatTile label="Số đặc trưng" value={formatCountOrDash(dataset.featureCount)} />
            <StatTile label="p (XGBoost > độ phổ biến)" value={formatPValue(dataset.pValueVsPopularity)} />
          </div>
          <div className="admin-model-detail__scroll">
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--preference-comparison admin-table__row--head">
                <span>Mô hình</span>
                <span>NDCG@10 (val)</span>
                <span>NDCG@10 (test)</span>
                <span>HitRate@10 (test)</span>
              </div>
              {dataset.rows.map((row) => (
                <div
                  key={row.key}
                  className={`admin-table__row admin-table__row--preference-comparison admin-table__row--body${
                    row.isBest ? " admin-table__row--best" : ""
                  }`}
                >
                  <span className="admin-table__name">
                    {row.key === "content" ? "Theo danh mục (content)" : PREFERENCE_MODEL_LABELS_VI[row.key] ?? row.key}
                  </span>
                  <span>{formatMetric(row.valNdcgAt10)}</span>
                  <span>{formatMetricWithCi(row.ndcgAt10)}</span>
                  <span>{formatMetricWithCi(row.hitRateAt10)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      ))}
    </DetailSection>
  );
}

function PreferenceDetail({ detail }: { detail: PreferenceModelDetail }) {
  const { metrics, trainingData, ranking, report } = detail;

  return (
    <>
      <DetailSection
        title="Thông tin huấn luyện"
        note="Model gợi ý không lưu thời điểm huấn luyện riêng, nên ngày huấn luyện là ngày xuất model."
      >
        <div className="admin-stats">
          <StatTile label="Thuật toán" value={detail.algorithm ?? "—"} />
          <StatTile label="Ngày huấn luyện" value={formatDateTimeVi(detail.trainedAt)} />
          <StatTile label="Kích thước model" value={formatSizeMb(detail.modelSizeMb)} />
          <StatTile label="Lược đồ đặc trưng" value={detail.featureSchemaVersion ?? "—"} />
        </div>
        <InfoList
          rows={[
            { label: "Mục tiêu huấn luyện", value: detail.objective ? <code>{detail.objective}</code> : "—" },
            { label: "Nhãn", value: detail.labelDefinition ?? "—" },
            { label: "Tham số tốt nhất", value: <ParamList values={detail.bestParams} /> },
            { label: "Hiệu chỉnh xác suất", value: <ParamList values={detail.calibration} /> },
            { label: "Đặc trưng", value: <FeatureList names={detail.featureNames} /> },
            {
              label: "Dùng đặc trưng dáng mặt",
              value: formatParamValue(detail.usesFaceShapeFeatures),
            },
            {
              label: "Ngưỡng phân khúc giá (₫)",
              value: detail.priceBandEdges.map((edge) => formatCount(edge)).join(" · ") || "—",
            },
            { label: "Thư viện", value: <ParamList values={detail.libraryVersions} /> },
          ]}
        />
      </DetailSection>

      <DetailSection title="Dữ liệu huấn luyện">
        <div className="admin-stats">
          <StatTile label="Nguồn dữ liệu" value={trainingData.source ?? "—"} />
          <StatTile label="Số người dùng" value={formatCountOrDash(trainingData.users)} />
          <StatTile label="Số sản phẩm" value={formatCountOrDash(trainingData.items)} />
          <StatTile label="Số event" value={formatCountOrDash(trainingData.events)} />
          <StatTile label="Nguồn catalog" value={trainingData.catalogSource ?? "—"} />
        </div>
        <InfoList rows={[{ label: "Seed", value: <ParamList values={trainingData.seeds} /> }]} />
      </DetailSection>

      <DetailSection
        title="Chỉ số đánh giá"
        note="Đo trên tập kiểm tra; trong ngoặc là khoảng tin cậy 95% (bootstrap theo người dùng)."
      >
        <div className="admin-stats">
          <StatTile label="NDCG@10 (val)" value={formatMetric(metrics.valNdcgAt10)} />
          <StatTile label="Brier (val)" value={formatMetric(metrics.brierVal)} />
          <StatTile label="Brier (test)" value={formatMetric(metrics.brierTest)} />
          <StatTile label="Số người dùng kiểm tra" value={formatCountOrDash(metrics.nUsers)} />
          <StatTile label="Coverage@10" value={formatMetric(metrics.coverageAt10)} />
        </div>
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-ranking admin-table__row--head">
              <span>Chỉ số</span>
              <span>@5</span>
              <span>@10</span>
            </div>
            {PREFERENCE_TEST_ROWS.map((row) => (
              <div
                key={row.label}
                className="admin-table__row admin-table__row--model-ranking admin-table__row--body"
              >
                <span className="admin-table__name">{row.label}</span>
                <span>{formatMetricWithCi(metrics.test?.[row.at5])}</span>
                <span>{formatMetricWithCi(metrics.test?.[row.at10])}</span>
              </div>
            ))}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title="Cấu hình xếp hạng hiện tại"
        note="FinalScore = α · PreferenceScore + β · FaceFit — cấu hình của service, dùng chung cho mọi phiên bản."
      >
        <div className="admin-stats">
          <StatTile label="Hệ số α" value={formatWeightVi(ranking.alpha)} />
          <StatTile label="Hệ số β" value={formatWeightVi(ranking.beta)} />
          <StatTile
            label="Chuẩn hoá PreferenceScore"
            value={PREFERENCE_NORM_LABELS_VI[ranking.preferenceNorm] ?? ranking.preferenceNorm}
          />
        </div>
      </DetailSection>

      <DetailSection
        title="So sánh các mô hình"
        note="Cùng tập kiểm tra, mọi người dùng. Dòng được tô là mô hình của phiên bản này."
      >
        {!report && <NoReport />}
        {report && report.comparison.length === 0 && (
          <div className="admin-table__empty">Báo cáo không có bảng so sánh.</div>
        )}
        {report && report.comparison.length > 0 && (
          <div className="admin-model-detail__scroll">
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--preference-comparison admin-table__row--head">
                <span>Mô hình</span>
                <span>NDCG@10 (val)</span>
                <span>NDCG@10 (test)</span>
                <span>HitRate@10 (test)</span>
              </div>
              {report.comparison.map((row) => (
                <div
                  key={row.key}
                  className={`admin-table__row admin-table__row--preference-comparison admin-table__row--body${
                    row.isBest ? " admin-table__row--best" : ""
                  }`}
                >
                  <span className="admin-model-detail__method">
                    <span className="admin-table__name">{PREFERENCE_MODEL_LABELS_VI[row.key] ?? row.key}</span>
                    {row.isBest && <BestBadge />}
                  </span>
                  <span>{formatMetric(row.valNdcgAt10)}</span>
                  <span>{formatMetricWithCi(row.ndcgAt10)}</span>
                  <span>{formatMetricWithCi(row.hitRateAt10)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailSection>

      {detail.publicValidation && <PublicValidationSection validation={detail.publicValidation} />}

      <DetailSection title="Hình báo cáo">
        {report ? (
          <ReportImages model="preference" version={detail.version} images={report.images} />
        ) : (
          <NoReport />
        )}
      </DetailSection>
    </>
  );
}

// Model-version detail (plan 2026-11-30-admin-ai-model-versions, T23, AC4-AC11/AC20) — training
// info, metrics, comparison table and report images of one version, for presenting the models.
// Loads the version list too: it carries the mode, which decides whether the activate button
// may show (hidden in face rule mode), and the active version. After a switch only the list is
// fetched again, so the detail and its report images are not downloaded a second time.
export function AiModelDetailPage({ model, version }: AiModelDetailPageProps) {
  const [listReloadKey, setListReloadKey] = useState(0);
  const reloadList = useCallback(() => setListReloadKey((key) => key + 1), []);

  const fetchDetail = useCallback(
    (token: string): Promise<FaceShapeModelDetail | PreferenceModelDetail> =>
      model === "face-shape"
        ? getFaceShapeModelDetail(token, version)
        : getPreferenceModelDetail(token, version),
    [model, version],
  );
  const fetchList = useCallback(
    (token: string): Promise<ModelVersionList<string>> =>
      model === "face-shape" ? getFaceShapeModels(token) : getPreferenceModels(token),
    [model],
  );

  const detail = useModelInfo(fetchDetail, "Không thể tải chi tiết phiên bản.");
  const list = useModelInfo(fetchList, "Không thể tải danh sách phiên bản.", listReloadKey);
  const activation = useActivateModelVersion(model, reloadList);

  const mode = list.data?.mode ?? null;
  const isActive = list.data ? list.data.activeVersion === version : (detail.data?.isActive ?? false);
  const notice = mode ? modelModeNotice(model, mode) : null;
  const canActivate = mode !== null && canActivateModel(model, mode);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">Chi tiết phiên bản model</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <Link href="/admin/ai-models" className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          Về danh sách Model AI
        </Link>

        {detail.isLoading && !detail.data && <LoadingState label="Đang tải chi tiết phiên bản..." />}
        {!detail.isLoading && detail.error && <ErrorState message={detail.error} />}

        {detail.data && (
          <>
            <div className="admin-model-detail__header">
              <div>
                <div className="admin-model-detail__kind">{MODEL_TITLES_VI[model]}</div>
                <h1 className="admin-model-detail__version">{detail.data.version}</h1>
              </div>
              <div className="admin-model-detail__actions">
                {isActive && (
                  <span className="admin-status-badge admin-status-badge--active">Đang dùng</span>
                )}
                {!isActive && canActivate && (
                  <button
                    type="button"
                    className="btn btn--primary"
                    disabled={activation.activatingVersion !== null}
                    onClick={() => void activation.activate(version)}
                  >
                    {activation.activatingVersion === version ? "Đang đổi…" : "Dùng phiên bản này"}
                  </button>
                )}
              </div>
            </div>
            {notice && <p className="admin-model-versions__notice">{notice}</p>}
            {list.error && <p className="field-error">{list.error}</p>}
            {activation.error && <p className="field-error">{activation.error}</p>}
            {activation.message && <p role="status">{activation.message}</p>}

            {model === "face-shape" ? (
              <FaceShapeDetail detail={detail.data as FaceShapeModelDetail} />
            ) : (
              <PreferenceDetail detail={detail.data as PreferenceModelDetail} />
            )}
          </>
        )}
      </section>
    </>
  );
}
