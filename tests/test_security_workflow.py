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


def test_sphinx_requirements_are_isolated_and_audited() -> None:
    """Keep the application matrix and both development and docs audit scopes."""
    from importlib import import_module

    try:
        toml = import_module("tomllib")
    except ModuleNotFoundError:
        toml = import_module("tomli")

    project = toml.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
    docs = Path("requirements-sphinx.txt").read_text(encoding="utf-8").splitlines()
    assert set(project["optional-dependencies"]["docs"]) == set(docs[1:])
    assert project["requires-python"] == ">=3.10"
    for path in ("requirements.txt", "requirements-runtime.txt"):
        assert not any(
            line.startswith(("sphinx", "docutils"))
            for line in Path(path).read_text(encoding="utf-8").splitlines()
        )

    hooks = yaml.safe_load(Path(".pre-commit-config.yaml").read_text(encoding="utf-8"))
    (audit_repo,) = (repo for repo in hooks["repos"] if repo["repo"].endswith("/pip-audit"))
    assert {tuple(hook["args"]) for hook in audit_repo["hooks"]} == {
        ("--requirement", "requirements.txt"),
        ("--requirement", "requirements-sphinx.txt"),
    }
    assert {hook["language_version"] for hook in audit_repo["hooks"]} == {
        "python3.11",
        "python3.13",
    }

    security = yaml.safe_load(Path(".github/workflows/security.yml").read_text(encoding="utf-8"))
    for job, requirements in (
        ("dependency-audits", "requirements.txt"),
        ("sphinx-dependency-audit", "requirements-sphinx.txt"),
    ):
        assert any(
            step.get("run") == f"pip-audit --requirement {requirements}"
            for step in security["jobs"][job]["steps"]
        )

    workflow = Path(".github/workflows/coverage.yml").read_text(encoding="utf-8")
    coverage_job = yaml.safe_load(workflow)["jobs"]["coverage"]
    assert coverage_job["strategy"]["matrix"]["python-version"] == ["3.10", "3.11"]
    assert len(coverage_job["strategy"]["matrix"]["os"]) == 3
    install = next(
        step
        for step in coverage_job["steps"]
        if step.get("name") == "Install isolated Sphinx tooling"
    )
    assert "if" not in install
    assert "uv venv --python 3.13" in install["run"]
    assert "GABRIEL_SPHINX_PYTHON=" in install["run"]


def test_claude_validation_provisions_isolated_sphinx_before_runtime_setup() -> None:
    """Ensure both trusted wrapper call sites can run the full test suite."""
    workflow = yaml.safe_load(Path(".github/workflows/claude.yml").read_text(encoding="utf-8"))
    callers = []
    for job in workflow["jobs"].values():
        steps = job.get("steps", [])
        names = [step.get("name") for step in steps]
        if "Install validation dependencies" not in names:
            continue
        callers.append(job)
        docs_setup = names.index("Set up isolated Sphinx tooling")
        docs_install = names.index("Install docs dependencies from the trusted revision")
        runtime = names.index("Setup Python")
        checkout_name = next(
            name
            for name in ("Checkout same-repository PR commit", "Checkout repository")
            if name in names
        )
        checkout = names.index(checkout_name)
        assert names.index("Checkout trusted workflow revision") < docs_setup
        assert docs_setup < docs_install < checkout < runtime
        assert runtime < names.index("Install validation dependencies")
        assert steps[docs_setup]["with"]["python-version"] == "3.13"
        assert steps[runtime]["with"]["python-version"] == "3.11"
        assert "-r trusted-workflow/requirements-sphinx.txt" in steps[docs_install]["run"]
        assert "GABRIEL_SPHINX_PYTHON=" in steps[docs_install]["run"]
        assert 'docs_venv="$RUNNER_TEMP/gabriel-sphinx"' in steps[docs_install]["run"]
        assert not any("trusted-workflow/" in step.get("run", "") for step in steps[checkout:])
    assert len(callers) == 2
