#!/usr/bin/env bash
# Agent Trajectory Visualizer 部署脚本（Docker Compose 封装）
# 依据：design/07-deployment-design.md §4.4；deliverables/ops/docker-compose.yml
# 用法：bash deploy.sh [up|down|status|logs|health|rollback]
# 依赖：docker（含 compose 插件）、curl
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPS_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/api/v1/health}"
HEALTH_RETRIES="${HEALTH_RETRIES:-30}"
HEALTH_INTERVAL="${HEALTH_INTERVAL:-2}"

compose() {
  (cd "${OPS_DIR}" && docker compose -f docker-compose.yml "$@")
}

wait_health() {
  local i
  for ((i = 1; i <= HEALTH_RETRIES; i++)); do
    if curl -fsS --max-time 3 "${HEALTH_URL}" >/dev/null 2>&1; then
      echo "[deploy] 服务健康：${HEALTH_URL}"
      return 0
    fi
    sleep "${HEALTH_INTERVAL}"
  done
  echo "[deploy] 健康检查超时：${HEALTH_URL}" >&2
  return 1
}

usage() {
  echo "用法：bash deploy.sh [up|down|status|logs|health|rollback]"
  echo "  up       构建镜像并后台启动，等待健康检查通过（默认）"
  echo "  down     停止并移除容器"
  echo "  status   查看服务状态与健康情况"
  echo "  logs     跟踪查看日志"
  echo "  health   调用 /api/v1/health 健康检查"
  echo "  rollback 不重新构建，使用上次镜像重新启动并等待健康检查"
}

case "${1:-up}" in
  up)
    compose up --build -d
    wait_health
    ;;
  down)
    compose down
    ;;
  status)
    compose ps
    ;;
  logs)
    compose logs -f
    ;;
  health)
    curl -fsS "${HEALTH_URL}"
    echo
    ;;
  rollback)
    compose down
    compose up -d --no-build
    wait_health
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
