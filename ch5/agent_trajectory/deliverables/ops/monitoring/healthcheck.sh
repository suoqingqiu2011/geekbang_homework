#!/usr/bin/env bash
# Agent Trajectory Visualizer 健康检查探针（供 cron / 外部监控调用）
# 依据：design/07-deployment-design.md §5.1；GET /api/v1/health
# 环境变量：HEALTH_URL（默认 http://127.0.0.1:8000/api/v1/health）、HEALTH_TIMEOUT（默认 3 秒）
# 退出码：0=健康（HTTP 200 且 status=ok），非 0=异常
set -euo pipefail

HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/api/v1/health}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-3}"

if command -v curl >/dev/null 2>&1; then
  body="$(curl -fsS --max-time "${HEALTH_TIMEOUT}" "${HEALTH_URL}")"
else
  PYTHON_BIN="$(command -v python3 || command -v python || true)"
  if [ -z "${PYTHON_BIN}" ]; then
    echo "healthcheck requires curl or python" >&2
    exit 1
  fi
  body="$("${PYTHON_BIN}" -c 'import sys, urllib.request; print(urllib.request.urlopen(sys.argv[1], timeout=float(sys.argv[2])).read().decode("utf-8"))' "${HEALTH_URL}" "${HEALTH_TIMEOUT}")"
fi

if printf '%s' "${body}" | grep -q '"status":"ok"'; then
  echo "${body}"
  exit 0
fi

echo "unexpected health response: ${body}" >&2
exit 1
