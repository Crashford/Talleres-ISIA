"""Adaptador REST de IncidentOps."""

import hmac
import logging
import os
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from src.adapters.inbound.api.schemas import (
    HealthResponse, TriageRequest, TriageResponse, ActiveIncidentsSummaryResponse,
    CreateIncidentRequest, IncidentCreatedResponse, SLAEvaluationResponse,
)
from src.adapters.outbound.factory import create_incident_service, repository_factory
from src.application.services import (
    IncidentNotFoundError,
    PersistentStorageUnavailableError,
    ValidationError,
)

logger = logging.getLogger(__name__)
INTERNAL_ERROR_DETAIL = "Error interno inesperado al procesar la solicitud."
AUTH_ERROR_DETAIL = "Credencial de API requerida o inválida."
PROTECTED_PREFIX = "/api/v1/incidents"


def create_app(repo_factory=repository_factory, service_factory=None) -> FastAPI:
    app = FastAPI(title="IncidentOps")

    @app.middleware("http")
    async def optional_api_key(request: Request, call_next):
        configured = os.getenv("INCIDENTOPS_API_KEY", "")
        if configured and request.url.path.startswith(PROTECTED_PREFIX):
            provided = request.headers.get("X-API-Key")
            valid = bool(provided) and hmac.compare_digest(
                provided.encode("utf-8"), configured.encode("utf-8"),
            )
            if not valid:
                return JSONResponse(status_code=401, content={"detail": AUTH_ERROR_DETAIL})
        return await call_next(request)

    @app.exception_handler(Exception)
    async def unexpected_exception_handler(request: Request, error: Exception):
        logger.error("Error interno inesperado en la API.")
        return JSONResponse(status_code=500, content={"detail": INTERNAL_ERROR_DETAIL})

    def service():
        if service_factory is not None:
            return service_factory()
        return create_incident_service(repo_factory)

    @app.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
    def health() -> dict | JSONResponse:
        if service().check_health():
            return {"status": "ok", "database": "connected"}
        return JSONResponse(status_code=503, content={"status": "error", "database": "unavailable"})

    @app.post("/api/v1/incidents/triage", response_model=TriageResponse)
    def triage(request: TriageRequest) -> dict:
        try:
            result = service().triage_incident(request.incident_id, request.raw_text)
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return asdict(result)

    @app.get("/api/v1/incidents/summary", response_model=ActiveIncidentsSummaryResponse)
    def summary(component: str | None = None, reference_time: str | None = None) -> dict:
        try:
            return asdict(service().get_active_incidents_summary(component, reference_time))
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.post("/api/v1/incidents", response_model=IncidentCreatedResponse, status_code=201)
    def create_incident(request: CreateIncidentRequest) -> dict:
        try:
            result = service().create_incident(
                request.title, request.raw_text, request.incident_id,
                request.created_at, request.status,
            )
        except PersistentStorageUnavailableError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return asdict(result)

    @app.get("/api/v1/incidents/{incident_id}/sla", response_model=SLAEvaluationResponse)
    def sla(incident_id: str, reference_time: str | None = None) -> dict:
        try:
            return asdict(service().evaluate_incident_sla(incident_id, reference_time))
        except IncidentNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    return app


app = create_app()
