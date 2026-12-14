# SPDX-License-Identifier: Elastic-2.0
# Copyright (c) 2026 Sergio Naval Marimont
"""Release security checks must cover the image that the bundle runs."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
KEYCLOAK_CONTEXT = ROOT / "deploy" / "keycloak"


def test_bundled_keycloak_uses_checked_in_patch():
    compose_paths = [ROOT / "deploy" / "docker-compose.yml"]
    commercial_compose = ROOT / "docker-compose.yml"
    if commercial_compose.exists():
        compose_paths.append(commercial_compose)

    images = set()
    for compose_path in compose_paths:
        keycloak = yaml.safe_load(compose_path.read_text())["services"]["keycloak"]
        assert keycloak["pull_policy"] == "build"
        assert keycloak["build"].keys() == {"context"}
        assert (compose_path.parent / keycloak["build"]["context"]).resolve() == KEYCLOAK_CONTEXT
        images.add(keycloak["image"])

    assert len(images) == 1
    assert (KEYCLOAK_CONTEXT / "Dockerfile").is_file()


def test_release_scans_patched_keycloak_without_waiver():
    workflow = ROOT / "deploy" / "ci" / "ci.yml"
    if not workflow.exists():
        workflow = ROOT / ".github" / "workflows" / "ci.yml"

    steps = yaml.safe_load(workflow.read_text())["jobs"]["keycloak-scan"]["steps"]
    scan = next(step for step in steps if "trivy-action" in step.get("uses", ""))["with"]
    assert scan["severity"] == "HIGH,CRITICAL"
    assert str(scan["exit-code"]) == "1"
    assert "trivyignores" not in scan
    assert "skip-files" not in scan
    assert any(step.get("run") == f"docker build -t {scan['image-ref']} deploy/keycloak"
               for step in steps)
    assert not (ROOT / "deploy" / ".trivyignore-keycloak.yaml").exists()


def test_open_bundle_reconciles_using_checkout_code_in_pull_mode():
    compose_path = ROOT / "deploy" / "docker-compose.yml"
    reconcile = yaml.safe_load(compose_path.read_text())["services"]["keycloak-realm-apply"]
    mounted_files = {}
    for mount in reconcile["volumes"]:
        source, target, mode = mount.rsplit(":", 2)
        assert mode == "ro"
        mounted_files[target] = (compose_path.parent / source).resolve()

    assert reconcile["command"] == ["python", "deploy/keycloak/reconcile.py"]
    assert mounted_files["/app/deploy/keycloak/reconcile.py"] == KEYCLOAK_CONTEXT / "reconcile.py"
    assert mounted_files["/app/precis_mcp/keycloak_operator.py"] == ROOT / "precis_mcp" / "keycloak_operator.py"
