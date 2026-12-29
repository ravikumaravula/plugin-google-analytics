"""Who may call the plugin's routes, decided by core's real middleware."""

from __future__ import annotations

import pytest
import yaml
from conftest import ROOT

MANIFEST = yaml.safe_load((ROOT / "plugin.yaml").read_text())
READS = ["/health-check", "/setup", "/report/overview"]
ACTIONS = ["/auth/start", "/properties/refresh", "/properties/123/select"]
CONNECT = {"origin": "https://nousviz.test"}


def test_every_route_is_covered_here(nousviz):
    """A new route must be added to READS or ACTIONS, so its access is tested."""
    found = {(m, r.path.format(property_id="123", view="overview").removeprefix("/plugins/google-analytics"))
             for r in nousviz.router.routes for m in r.methods}
    assert found == {("GET", p) for p in READS} | {("POST", p) for p in ACTIONS}


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin", "superadmin"])
@pytest.mark.parametrize("path", READS)
def test_signed_in_users_can_read(nousviz, path, role):
    nousviz.caller.role = role
    assert nousviz.call("GET", path).status_code == 200


@pytest.mark.parametrize("path", ACTIONS)
@pytest.mark.parametrize("role, status", [("viewer", 403), ("analyst", 403), ("admin", 200), ("superadmin", 200)])
def test_only_admins_can_act(nousviz, path, role, status):
    nousviz.caller.role = role
    assert nousviz.call("POST", path, **CONNECT).status_code == status
    if status != 200:
        assert nousviz.db.sql == [], "a refused request must not reach the database"


@pytest.mark.parametrize("path", ACTIONS)
def test_actions_ask_for_the_password(nousviz, path):
    nousviz.caller.role, nousviz.caller.password_confirmed = "admin", False
    response = nousviz.call("POST", path)
    assert response.status_code == 401 and response.json()["detail"]["error"] == "stepup_required"
    assert nousviz.db.sql == []


@pytest.mark.parametrize("path", ACTIONS)
def test_api_keys_cannot_act(nousviz, path):
    nousviz.caller.api_key = True
    assert nousviz.call("POST", path).status_code == 403


@pytest.mark.parametrize("method, path", [("GET", p) for p in READS] + [("POST", p) for p in ACTIONS])
def test_signed_out_callers_get_nothing(nousviz, method, path):
    assert nousviz.call(method, path).status_code == 401


def test_core_accepts_the_manifest(core):
    core.validation.validate_manifest_extensions(MANIFEST["name"], MANIFEST)
