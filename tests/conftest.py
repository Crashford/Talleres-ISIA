"""Fixtures de aceptación aisladas."""

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from src.adapters.inbound.api.app import create_app
from src.adapters.outbound.factory import repository_factory
from src.application.services import IncidentService


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "real_cli_composition: desactiva el monkeypatch autouse de create_incident_service del CLI.",
    )


@pytest.fixture(autouse=True)
def _isolate_h005_environment(request, monkeypatch, tmp_path):
    """Aísla credenciales, DATABASE_URL y la composición CLI en cada prueba."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("MLFLOW_TRACING_ENABLED", "false")
    monkeypatch.setenv("INCIDENTOPS_MCP_READONLY", "false")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + str(tmp_path / "isolated_h005.db"))

    if request.node.get_closest_marker("real_cli_composition") is None:
        from src.adapters.inbound import cli as cli_module

        def deterministic_create_incident_service(repo_factory=None):
            override = getattr(request.node, "_cli_service_override", None)
            if override is not None:
                return override
            factory = repo_factory if repo_factory is not None else cli_module.repository_factory
            return IncidentService(factory)

        monkeypatch.setattr(cli_module, "create_incident_service", deterministic_create_incident_service)

    yield


@pytest.fixture
def cli_service_override(request):
    """Permite sustituir el servicio determinista inyectado en el CLI."""

    def _override(service):
        request.node._cli_service_override = service
        return service

    return _override


@pytest.fixture
def client():
    deterministic = IncidentService()
    with TestClient(create_app(service_factory=lambda: deterministic)) as test_client:
        yield test_client


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def db_url(tmp_path, monkeypatch):
    url = "sqlite:///" + str(tmp_path / "incidents.db")
    monkeypatch.setenv("DATABASE_URL", url)
    return url


@pytest.fixture
def api_client(db_url):
    deterministic = IncidentService(repository_factory)
    with TestClient(create_app(service_factory=lambda: deterministic)) as test_client:
        yield test_client


@pytest.fixture
def cli_runner():
    return CliRunner()
