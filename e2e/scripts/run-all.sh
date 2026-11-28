#!/usr/bin/env bash
# Runs the whole E2E suite in two commands:
#   1. setup + browser flows   → results/browser.json,    playwright-report/
#   2. resilience (stops RabbitMQ, so it runs last, reusing .auth/customer.json, no new login)
#                              → results/resilience.json, playwright-report-resilience/,
#                                test-results-resilience/
# Exits non-zero if either run failed. Extra arguments go to both runs.
set -uo pipefail

cd "$(dirname "$0")/.."

npx playwright test --project=setup --project=chromium "$@"
browser=$?

E2E_JSON=results/resilience.json E2E_HTML=playwright-report-resilience E2E_OUTPUT=test-results-resilience \
  npx playwright test --project=resilience --no-deps "$@"
resilience=$?

echo "browser run: exit $browser, resilience run: exit $resilience"
[ "$browser" -eq 0 ] && [ "$resilience" -eq 0 ]
