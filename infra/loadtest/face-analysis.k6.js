// Load test of the face analysis endpoint (image upload → landmarks → SVM) through the gateway.
//
//   VUS=5 DURATION=30s K6_TOKEN=<jwt> K6_FACE=/fixtures/face.png SUMMARY_OUT=/out/face-5.json \
//     k6 run face-analysis.k6.js
//
// Every request stores one analysis row (the photo is not stored) for the token's user.
import http from "k6/http";
import { check } from "k6";

const API = __ENV.K6_API_URL || "http://localhost:8080";
const TOKEN = __ENV.K6_TOKEN || "";
const FACE = open(__ENV.K6_FACE || "../../e2e/fixtures/face.png", "b");

export const options = {
  vus: Number(__ENV.VUS || 5),
  duration: __ENV.DURATION || "30s",
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<3000"],
  },
};

export default function () {
  const res = http.post(
    `${API}/api/face-analysis/analyze`,
    { file: http.file(FACE, "face.png", "image/png") },
    { headers: { Authorization: `Bearer ${TOKEN}` }, tags: { endpoint: "analyze" } },
  );
  check(res, { "analyze 2xx": (r) => r.status >= 200 && r.status < 300 });
}

export function handleSummary(data) {
  const out = __ENV.SUMMARY_OUT;
  const d = data.metrics.http_req_duration.values;
  const text =
    `vus=${options.vus} reqs=${data.metrics.http_reqs.values.count} ` +
    `rps=${data.metrics.http_reqs.values.rate.toFixed(2)} ` +
    `failed=${(data.metrics.http_req_failed.values.rate * 100).toFixed(2)}% | ` +
    `analyze: p50=${d.med.toFixed(0)}ms p95=${d["p(95)"].toFixed(0)}ms\n`;
  const result = { stdout: text };
  if (out) result[out] = JSON.stringify(data, null, 2);
  return result;
}
