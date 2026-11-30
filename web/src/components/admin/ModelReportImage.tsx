"use client";

import { useEffect, useState } from "react";
import { ApiError, getFaceShapeModelFile, getPreferenceModelFile } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { formatModelReportImageVi } from "@/lib/labels";
import type { AiModelKind } from "@/types/admin-analytics";

interface ModelReportImageProps {
  model: AiModelKind;
  version: string;
  name: string;
}

// One report PNG of a model version (plan 2026-11-30-admin-ai-model-versions, T24). The file
// comes as base64 inside the JSON envelope (a plain <img src> to the gateway could not send the
// bearer token), one request per image, and is shown as a data: URL.
export function ModelReportImage({ model, version, name }: ModelReportImageProps) {
  const [src, setSrc] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const title = formatModelReportImageVi(name);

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
        const fetchFile = model === "face-shape" ? getFaceShapeModelFile : getPreferenceModelFile;
        const file = await fetchFile(token, version, name);
        if (!cancelled) setSrc(`data:${file.contentType || "image/png"};base64,${file.dataBase64}`);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Không thể tải hình báo cáo.");
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [model, version, name]);

  return (
    // Confusion-matrix PNGs hold two matrices side by side, so they take a full grid row.
    <figure
      className={`admin-model-report__figure${
        name.startsWith("confusion_") ? " admin-model-report__figure--wide" : ""
      }`}
    >
      <figcaption className="admin-model-report__caption">{title}</figcaption>
      {isLoading && <div className="admin-model-report__placeholder">Đang tải hình...</div>}
      {!isLoading && error && (
        <div
          className="admin-model-report__placeholder admin-model-report__placeholder--error"
          role="alert"
        >
          {error}
        </div>
      )}
      {!isLoading && !error && src && (
        // eslint-disable-next-line @next/next/no-img-element -- base64 data: URL fetched through the authenticated API, not an optimizable remote image
        <img className="admin-model-report__image" src={src} alt={title} />
      )}
      <span className="admin-model-report__file">{name}</span>
    </figure>
  );
}
