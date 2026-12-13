"""FastAPI service: /health, /model-info, /predict, /predict-batch.

    uvicorn api.main:app --reload     # docs at http://127.0.0.1:8000/docs

Only wires URLs to functions; scoring lives in api/service.py and request rules in api/schemas.py.
"""

import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .schemas import AppointmentIn, BatchIn, BatchOut, PredictionOut
from .service import USE_POLICY, ModelService

MODEL_DIR = Path(os.environ.get("NOSHOW_MODEL_DIR", Path(__file__).resolve().parents[1] / "outputs" / "model"))

app = FastAPI(
    title="No-Show Risk API (decision support only)",
    version="1.0.0",
    description=USE_POLICY + " Trained on 6 weeks of 2016 data from one region in Brazil; not validated for any other setting.",
)


@lru_cache(maxsize=1)
def get_service() -> ModelService:
    """Load the model once, the first time it is needed."""
    return ModelService.from_dir(MODEL_DIR)


def _service() -> ModelService:
    try:
        return get_service()
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/health")
def health():
    _service()
    return {"status": "ok"}


@app.get("/model-info")
def model_info():
    return _service().card


@app.post("/predict", response_model=PredictionOut)
def predict(appointment: AppointmentIn):
    return _service().predict([appointment.model_dump()])[0]


@app.post("/predict-batch", response_model=BatchOut)
def predict_batch(batch: BatchIn):
    results = _service().predict([a.model_dump() for a in batch.appointments])
    return {"predictions": results, "count": len(results)}
