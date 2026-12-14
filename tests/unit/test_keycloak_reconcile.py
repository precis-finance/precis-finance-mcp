# SPDX-License-Identifier: Elastic-2.0
# Copyright (c) 2026 Sergio Naval Marimont
"""Keycloak scope repairs preserve the representation required by its API."""
import importlib.util
from copy import deepcopy
from pathlib import Path

import pytest

from precis_mcp.keycloak_operator import _reconcile_provisioner_scopes, reconcile_anonymous_dcr


@pytest.fixture
def reconcile(monkeypatch):
    monkeypatch.setenv("KC_BOOTSTRAP_ADMIN_PASSWORD", "test-only-password")
    path = Path(__file__).parents[2] / "deploy/keycloak/reconcile.py"
    spec = importlib.util.spec_from_file_location("keycloak_reconcile", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("visibility", ["false", None, "true"])
def test_scope_repair_preserves_keycloak_representation(reconcile, monkeypatch, visibility):
    original = {
        "id": "scope-id", "name": "precis-mcp", "protocol": "openid-connect",
        "attributes": {"display.on.consent.screen": "false"},
        "protocolMappers": [{"id": "mapper-id", "name": "mcp-audience"}],
    }
    if visibility is not None:
        original["attributes"]["include.in.token.scope"] = visibility
    writes = []

    def admin(method, path, data=None):
        assert path == "/client-scopes/scope-id"
        if method == "GET":
            return deepcopy(original)
        assert method == "PUT"
        writes.append(deepcopy(data))

    monkeypatch.setattr(reconcile, "_admin", admin)
    reconcile._ensure_scope_visible("scope-id")
    if visibility == "true":
        assert writes == []
    else:
        expected = deepcopy(original)
        expected["attributes"]["include.in.token.scope"] = "true"
        assert writes == [expected]


@pytest.mark.parametrize("admin_assignment", [None, "unassigned", "optional", "default"])
def test_provisioner_keeps_only_the_supported_admin_api_scope(admin_assignment):
    client = "/clients/provisioner"
    builtin = {
        "id": "admin-scope", "name": "kc-admin-api", "protocol": "openid-connect",
        "attributes": {"include.in.token.scope": "true"},
    }
    mapper = {
        "protocolMapper": "oidc-admin-api-audience-mapper",
        "config": {"access.token.claim": "true"},
    }
    mcp = {"id": "application-scope", "name": "precis-mcp"}
    defaults = [mcp, builtin] if admin_assignment == "default" else [mcp]
    optional = [builtin] if admin_assignment == "optional" else []
    responses = {
        "/client-scopes": [mcp] if admin_assignment is None else [mcp, builtin],
        "/client-scopes/admin-scope/protocol-mappers/models": [mapper],
        "/client-scopes/admin-scope/scope-mappings": {},
        f"{client}/default-client-scopes": defaults,
        f"{client}/optional-client-scopes": optional,
    }
    writes = []

    def admin(method, path):
        if method == "GET":
            return responses[path]
        writes.append((method, path))

    _reconcile_provisioner_scopes(admin, client)
    expected = [("DELETE", f"{client}/default-client-scopes/application-scope")]
    if admin_assignment == "optional":
        expected.append(("DELETE", f"{client}/optional-client-scopes/admin-scope"))
    if admin_assignment in ("unassigned", "optional"):
        expected.append(("PUT", f"{client}/default-client-scopes/admin-scope"))
    assert writes == expected


@pytest.mark.parametrize("drift", ["extra-mapper", "role-mapping"])
def test_provisioner_rejects_admin_scope_with_unexpected_claims_or_roles(drift):
    responses = {
        "/client-scopes": [{
            "id": "admin-scope", "name": "kc-admin-api", "protocol": "openid-connect",
            "attributes": {"include.in.token.scope": "true"},
        }],
        "/client-scopes/admin-scope/protocol-mappers/models": [{
            "protocolMapper": "oidc-admin-api-audience-mapper",
            "config": {"access.token.claim": "true"},
        }],
        "/client-scopes/admin-scope/scope-mappings": {},
    }
    if drift == "extra-mapper":
        responses["/client-scopes/admin-scope/protocol-mappers/models"].append({
            "protocolMapper": "oidc-audience-mapper",
        })
    else:
        responses["/client-scopes/admin-scope/scope-mappings"]["realmMappings"] = [{"id": "role-id"}]

    def admin(method, path):
        assert method == "GET"
        return responses[path]

    with pytest.raises(RuntimeError, match="Unexpected configuration"):
        _reconcile_provisioner_scopes(admin, "/clients/provisioner")


@pytest.mark.parametrize("existing", ["old-server", "absent", "permissive", "current"])
def test_anonymous_registration_excludes_only_the_reserved_admin_scope(existing):
    policy_type = "org.keycloak.services.clientregistration.policy.ClientRegistrationPolicy"
    expected_config = {
        "allow-default-scopes": ["false"],
        "allowed-client-scopes": ["openid", "precis-mcp", "profile"],
    }
    policies = [
        {"id": "hosts", "providerId": "trusted-hosts", "subType": "anonymous"},
        {"id": "consent", "providerId": "consent-required", "subType": "anonymous"},
        {"id": "limit", "providerId": "max-clients", "subType": "anonymous"},
        {"id": "authenticated", "providerId": "allowed-client-templates", "subType": "authenticated"},
    ]
    scope_policy = {
        "id": "scopes", "name": "Allowed Client Scopes",
        "providerId": "allowed-client-templates", "providerType": policy_type,
        "parentId": "realm-id", "subType": "anonymous",
        "config": expected_config if existing == "current" else {"allow-default-scopes": ["true"]},
    }
    if existing != "absent":
        policies.append(scope_policy)
    mcp = {"id": "mcp", "name": "precis-mcp"}
    profile = {"id": "profile", "name": "profile"}
    admin_scope = {"id": "admin", "name": "kc-admin-api"}
    scopes = [mcp, profile] if existing == "old-server" else [mcp, profile, admin_scope]
    responses = {
        f"/components?type={policy_type}": policies,
        "/client-scopes": scopes,
        "/default-default-client-scopes": [mcp, admin_scope] if existing == "permissive" else [mcp],
        "/default-optional-client-scopes": [profile, admin_scope] if existing == "permissive" else [profile],
        "": {"id": "realm-id"},
    }
    writes = []

    def admin(method, path, data=None):
        if method == "GET":
            return responses[path]
        writes.append((method, path, data))

    reconcile_anonymous_dcr(admin)

    expected = []
    if existing == "absent":
        created_policy = {key: value for key, value in scope_policy.items() if key != "id"}
        expected.append(("POST", "/components", {**created_policy, "config": expected_config}))
    elif existing == "permissive":
        expected.extend((
            ("DELETE", "/default-default-client-scopes/admin", None),
            ("DELETE", "/default-optional-client-scopes/admin", None),
            ("PUT", "/components/scopes", {**scope_policy, "config": expected_config}),
        ))
    expected.extend((("DELETE", "/components/hosts", None), ("DELETE", "/components/consent", None)))
    if existing == "old-server":
        expected.append(("DELETE", "/components/scopes", None))
    assert writes == expected
