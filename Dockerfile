# Docker image for the no-show risk API (OPTIONAL EXTENSION).
#
# Build  (from the project's main folder, AFTER python run_pipeline.py has created outputs/model/):
#     docker build -t noshow-api .
# Run:
#     docker run --rm -p 8000:8000 noshow-api
# Then open http://127.0.0.1:8000/docs
#
# Python version matches the one the model was trained with (3.13).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) install the packages first (Docker caches this layer, so rebuilds are fast)
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

# 2) copy only what the API needs: the code and the two model files (no data, no notebooks)
COPY api ./api
COPY outputs/model/model.joblib outputs/model/model_card.json ./outputs/model/

# 3) do not run as root inside the container
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
