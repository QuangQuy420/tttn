// Load test of the recommendation endpoints through the gateway.
//
//   VUS=10 DURATION=30s K6_TOKEN=<jwt> SUMMARY_OUT=/out/rec-10.json k6 run recommendations.k6.js
//
// Each virtual user alternates between the anonymous list (POST /api/recommendations) and,
// when K6_TOKEN is set, the personal list (GET /api/recommendations/for-you).
import http from "k6/http";
import { check, sleep } from "k6";

const API = __ENV.K6_API_URL || "http://localhost:8080";
const TOKEN = __ENV.K6_TOKEN || "";
const SHAPES = ["OVAL", "ROUND", "SQUARE", "HEART", "DIAMOND", "OBLONG"];

export const options = {
  vus: Number(__ENV.VUS || 10),
  duration: __ENV.DURATION || "30s",
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{endpoint:recommend}": ["p(95)<500"],
    "http_req_duration{endpoint:for-you}": ["p(95)<500"],
  },
};

export default function () {
  const shape = SHAPES[(__VU + __ITER) % SHAPES.length];
  const recommend = http.post(
    `${API}/api/recommendations`,
    JSON.stringify({ faceShape: shape, limit: 20 }),
    { headers: { "Content-Type": "application/json" }, tags: { endpoint: "recommend" } },
  );
  check(recommend, { "recommend 2xx": (r) => r.status >= 200 && r.status < 300 });

  if (TOKEN) {
    const forYou = http.get(`${API}/api/recommendations/for-you?limit=10`, {
      headers: { Authorization: `Bearer ${TOKEN}` },
      tags: { endpoint: "for-you" },
    });
    check(forYou, { "for-you 200": (r) => r.status === 200 });
  }
  sleep(0.2);
}

export function handleSummary(data) {
  const out = __ENV.SUMMARY_OUT;
  const line = (name) => {
    const m = data.metrics[`http_req_duration{endpoint:${name}}`];
    return m ? `${name}: p50=${m.values.med.toFixed(1)}ms p95=${m.values["p(95)"].toFixed(1)}ms` : "";
  };
  const text =
    `vus=${options.vus} reqs=${data.metrics.http_reqs.values.count} ` +
    `rps=${data.metrics.http_reqs.values.rate.toFixed(1)} ` +
    `failed=${(data.metrics.http_req_failed.values.rate * 100).toFixed(2)}% | ` +
    `${line("recommend")} | ${line("for-you")}\n`;
  const result = { stdout: text };
  if (out) result[out] = JSON.stringify(data, null, 2);
  return result;
}
