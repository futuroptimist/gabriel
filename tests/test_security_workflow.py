"""Validate the scheduled security workflow."""

from __future__ import annotations

from pathlib import Path

import yaml


def test_security_workflow_runs_weekly_and_scans() -> None:
    """The security workflow should schedule weekly scans with the expected tools."""

    workflow_path = Path(".github/workflows/security.yml")
    assert workflow_path.exists(), "security workflow is missing"

    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))

    triggers = workflow.get("on") or workflow.get(True) or {}
    schedule = triggers.get("schedule", [])
    cron_expressions = {entry.get("cron") for entry in schedule if isinstance(entry, dict)}
    assert "0 6 * * 1" in cron_expressions, "weekly cron schedule should fire on Mondays"
    assert "workflow_dispatch" in triggers, "workflow should support manual dispatch"

    jobs = workflow.get("jobs", {})
    expected_jobs = {"codeql", "semgrep", "dependency-audits"}
    assert expected_jobs.issubset(jobs), "security workflow must define all scanning jobs"

    codeql_steps = jobs["codeql"].get("steps", [])
    assert any(
        isinstance(step, dict)
        and str(step.get("uses", "")).startswith("github/codeql-action/init@")
        for step in codeql_steps
    ), "CodeQL job must initialize the scanner"

    semgrep_steps = jobs["semgrep"].get("steps", [])
    assert any(
        isinstance(step, dict) and "semgrep scan" in str(step.get("run", ""))
        for step in semgrep_steps
    ), "Semgrep job must invoke semgrep scan"

    dependency_steps = jobs["dependency-audits"].get("steps", [])
    assert any(
        isinstance(step, dict) and "pip-audit" in str(step.get("run", ""))
        for step in dependency_steps
    ), "Dependency audit job must run pip-audit"
    assert any(
        isinstance(step, dict) and "npm audit" in str(step.get("run", ""))
        for step in dependency_steps
    ), "Dependency audit job must run npm audit"


def test_requirements_exclude_scanner_only_semgrep_dependency() -> None:
    """Scanner-only tools should not live in audited runtime requirements."""

    requirements = {
        line.strip().split("==", 1)[0].split("[", 1)[0].lower()
        for line in Path("requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }

    assert "semgrep" not in requirements


def test_python310_coverage_and_audit_remain_required() -> None:
    """Use the newer audit tools without dropping Python 3.10 application checks."""
    ci = yaml.safe_load(Path(".github/workflows/ci.yml").read_text(encoding="utf-8"))
    coverage = yaml.safe_load(Path(".github/workflows/coverage.yml").read_text(encoding="utf-8"))
    lint = ci["jobs"]["lint"]
    coverage_job = coverage["jobs"]["coverage"]
    assert "3.10" in lint["strategy"]["matrix"]["python-version"]
    assert "3.10" in coverage_job["strategy"]["matrix"]["python-version"]
    assert any("pytest --cov=gabriel" in step.get("run", "") for step in coverage_job["steps"])

    (pre_commit,) = (step for step in lint["steps"] if step.get("name") == "Run pre-commit")
    assert "pre-commit run --all-files" in pre_commit["run"]
    (audit,) = (
        step
        for step in lint["steps"]
        if step.get("name") == "Audit resolved Python 3.10 dependencies"
    )
    assert audit["if"] == "matrix.python-version == '3.10'"
    assert "continue-on-error" not in audit
    assert 'uv pip compile --python "$(command -v python)" requirements.txt' in audit["run"]
    assert "--generate-hashes" in audit["run"]
    assert "pip-audit --disable-pip --require-hashes" in audit["run"]
    assert "--ignore-vuln" not in audit["run"]
