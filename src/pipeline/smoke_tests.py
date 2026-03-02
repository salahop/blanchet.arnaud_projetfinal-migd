"""Post-pipeline smoke tests: HTTP endpoint checks and unit test runner."""

import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def run_smoke_tests(config):
    """Run HTTP smoke tests against the viz service.
    Returns (status, metrics, warnings, errors)."""
    try:
        import requests
    except ImportError:
        return "warning", {"skipped": True}, ["requests not installed"], []

    base_url = os.environ.get("PIPELINE_VIZ_URL", config["smoke_tests"]["viz_service_url"])
    endpoints = config["smoke_tests"]["endpoints"]

    results = []
    for endpoint in endpoints:
        path = endpoint["path"]
        url = f"{base_url}{path}"
        try:
            resp = requests.get(url, timeout=10)
            passed = resp.status_code == endpoint["expect_status"]
            results.append({
                "endpoint": path,
                "status_code": resp.status_code,
                "passed": passed,
            })
        except Exception as e:
            results.append({
                "endpoint": path,
                "error": str(e),
                "passed": False,
            })

    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    failed_endpoints = [r["endpoint"] for r in results if not r["passed"]]

    metrics = {"passed": passed, "total": total, "details": results}
    warnings = []
    errors = []

    if failed_endpoints:
        # Smoke test failures are warnings (informational), not pipeline-breaking
        warnings.extend([f"Endpoint failed: {ep}" for ep in failed_endpoints])

    status = "success" if passed == total else "warning"
    return status, metrics, warnings, errors


def run_unit_tests():
    """Run pytest test_normalization.py and return results.
    Returns (status, metrics, warnings, errors)."""
    test_file = PROJECT_ROOT / "tests" / "test_normalization.py"
    if not test_file.exists():
        return "warning", {}, ["tests/test_normalization.py not found"], []

    try:
        result = subprocess.run(
            ["python3", "-m", "pytest", "tests/test_normalization.py", "-v", "--tb=short"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(PROJECT_ROOT),
        )

        passed = result.returncode == 0
        # Extract summary line from pytest output
        output_lines = result.stdout.strip().split("\n")
        summary = output_lines[-1] if output_lines else ""

        metrics = {
            "returncode": result.returncode,
            "summary": summary,
        }
        errors = [] if passed else [f"pytest failed (exit code {result.returncode})"]
        warnings = []

        status = "success" if passed else "warning"
        return status, metrics, warnings, errors

    except subprocess.TimeoutExpired:
        return "warning", {}, [], ["pytest timed out after 120s"]
    except Exception as e:
        return "warning", {}, [], [f"Failed to run pytest: {e}"]
