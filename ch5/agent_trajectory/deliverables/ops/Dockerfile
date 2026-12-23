# ---------- stage 1: 构建前端 ----------
FROM node:22-alpine AS web-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: 运行后端并内置前端 dist ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    DATA_DIR=/app/data \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    LOG_LEVEL=INFO

WORKDIR /app

# 创建非 root 运行用户
RUN groupadd --system appuser && useradd --system --gid appuser --home-dir /app appuser

# 安装后端运行依赖
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制后端应用、只读示例数据与前端构建产物
COPY backend/app /app/app
COPY backend/data/samples /app/data/samples
COPY --from=web-build /web/dist /app/frontend/dist

# 创建可写导入目录并授权
RUN mkdir -p /app/data/imported && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
