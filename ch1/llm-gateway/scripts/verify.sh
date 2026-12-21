#!/usr/bin/env bash
# LLM Gateway 一键验收脚本包装：自动定位虚拟环境解释器并转发全部参数给 scripts/verify.py。
# 用法：
#   bash scripts/verify.sh                      # 默认 mock 模式，覆盖全部 7 项检查
#   bash scripts/verify.sh --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON=".venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
else
  PYTHON="python"
fi

exec "$PYTHON" scripts/verify.py "$@"
