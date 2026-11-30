import { BadRequestException, PipeTransform } from '@nestjs/common';

/**
 * 400 unless a non-UUID path param fully matches `pattern`. `encodeURIComponent`
 * leaves `.` as is and axios collapses `..` segments, so params like a slug or
 * a date must be validated at the edge before they are built into an
 * upstream URL.
 */
export class PatternPipe implements PipeTransform<unknown, string> {
  constructor(private readonly pattern: RegExp) {}

  transform(value: unknown): string {
    if (typeof value !== 'string' || !this.pattern.test(value)) {
      throw new BadRequestException('Tham số đường dẫn không hợp lệ');
    }
    return value;
  }
}

/** product-service slugs: lower-case words joined by `-` (plus an optional `-N` suffix). */
export const SlugPipe = new PatternPipe(/^[a-z0-9]+(?:-[a-z0-9]+)*$/i);

/** ISO date `YYYY-MM-DD` (saga-log day). */
export const IsoDatePipe = new PatternPipe(/^\d{4}-\d{2}-\d{2}$/);

/** AI model version folder name, e.g. `v2-full-real-20261005-svm` (same rule as both Python services). */
export const MODEL_VERSION_PATTERN = /^v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*$/;

/** AI model version (`:version` of `/api/admin/ai/*-models/:version`). */
export const ModelVersionPipe = new PatternPipe(MODEL_VERSION_PATTERN);

/** AI model report image file name, PNG only (e.g. `confusion_svm.png`). */
export const ModelReportFilePipe = new PatternPipe(/^[a-z0-9_]+\.png$/);
