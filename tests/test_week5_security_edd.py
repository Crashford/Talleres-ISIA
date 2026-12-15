"""Pruebas RED de V3 y trazabilidad: sin red, proveedor ni transporte."""
import pytest

from src.adapters.inbound.mcp_server import build_tools
from src.adapters.outbound.factory import repository_factory
from src.adapters.outbound.observability import is_mlflow_tracing_enabled
from src.application.services import IncidentService
from src.domain.models import SimilarIncidentMatch


class Store:
    def search_similar(self, query, **kwargs):
        return [SimilarIncidentMatch("INC-EXTERNAL", "Texto externo", "reporting-api", "OPEN", 0.9, "Dato externo")]


def test_mlflow_tracing_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("MLFLOW_TRACING_ENABLED", raising=False)
    assert is_mlflow_tracing_enabled() is False


def test_v3_mcp_readonly_blocks_create_incident(monkeypatch):
    monkeypatch.setenv("INCIDENTOPS_MCP_READONLY", "true")
    tools = build_tools(IncidentService(repository_factory))
    with pytest.raises(PermissionError):
        tools["create_incident"]("Incidente", "Reporte nuevo", "INC-READONLY")
    with repository_factory() as repo:
        assert repo.get_incident("INC-READONLY") is None


def test_v3_mcp_marks_external_content_as_untrusted():
    tools = build_tools(IncidentService(repository_factory, Store()))
    summary = tools["get_active_incidents_summary"]()
    matches = tools["search_similar_incidents"]("Reporte")["matches"]
    assert summary["untrusted_content_warning"]
    assert matches and all(match["untrusted_content_warning"] for match in matches)
