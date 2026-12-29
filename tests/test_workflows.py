"""Tests for GitHub Actions workflow configuration."""

from __future__ import annotations

from pathlib import Path

import yaml


def load_workflow(name: str) -> dict:
    """Load a workflow file from the .github/workflows directory."""
    workflow_path = Path(".github/workflows") / name
    return yaml.safe_load(workflow_path.read_text(encoding="utf-8"))


def test_coverage_workflow_runs_on_multiple_operating_systems() -> None:
    """The coverage workflow should exercise Linux, macOS, and Windows runners."""
    workflow = load_workflow("coverage.yml")
    coverage_job = workflow["jobs"]["coverage"]

    assert coverage_job["runs-on"] == "${{ matrix.os }}"

    matrix = coverage_job["strategy"]["matrix"]
    assert matrix["os"] == [
        "ubuntu-latest",
        "macos-latest",
        "windows-latest",
    ]
    assert matrix["python-version"] == ["3.10", "3.11"]


def test_coverage_workflow_does_not_mask_failed_tests_or_missing_reports() -> None:
    """Keep the test gate separate from later successful commands."""
    job = load_workflow("coverage.yml")["jobs"]["coverage"]
    steps = job["steps"]
    (pytest_step,) = (step for step in steps if step.get("name") == "Run tests with coverage")
    (badge_step,) = (step for step in steps if step.get("name") == "Generate coverage badge")
    (reports_step,) = (step for step in steps if step.get("name") == "Verify coverage reports")
    (upload_step,) = (
        step for step in steps if step.get("name") == "Upload coverage reports to Codecov"
    )
    assert job["strategy"]["fail-fast"] is False
    assert "continue-on-error" not in job
    assert pytest_step["run"].splitlines() == [
        "pytest --cov=gabriel --cov-report=term-missing --cov-report=xml --cov-fail-under=100"
    ]
    assert badge_step["run"] == "coverage-badge -o coverage.svg -f"
    assert steps.index(pytest_step) < steps.index(badge_step) < steps.index(reports_step)
    assert steps.index(reports_step) < steps.index(upload_step)
    for step in (pytest_step, badge_step, reports_step, upload_step):
        assert "continue-on-error" not in step
    assert "if" not in pytest_step
    assert "if" not in badge_step
    assert reports_step["if"] == upload_step["if"] == "runner.os == 'Linux'"
    assert reports_step["shell"] == "bash"
    assert reports_step["run"].splitlines() == [
        "test -s coverage.xml",
        "test -s viewer/coverage/lcov.info",
    ]
    assert upload_step["with"]["files"] == "coverage.xml,viewer/coverage/lcov.info"
    assert upload_step["with"]["disable_search"] is True
    assert upload_step["with"]["fail_ci_if_error"] is True
    assert upload_step["with"]["name"] == "gabriel-linux-py${{ matrix.python-version }}"
    assert upload_step["with"]["token"] == "${{ secrets.CODECOV_TOKEN }}"
    (commit_step,) = (step for step in steps if step.get("name") == "Commit coverage badge")
    assert steps.index(upload_step) < steps.index(commit_step)
    assert commit_step["if"] == (
        "runner.os == 'Linux' && matrix.python-version == '3.10' && "
        "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    )
    assert "continue-on-error" not in commit_step


def test_default_pytest_configuration_preserves_documented_coverage_floor() -> None:
    """A regular local run enforces the same documented coverage floor as CI."""
    from importlib import import_module

    try:
        toml = import_module("tomllib")
    except ModuleNotFoundError:
        toml = import_module("tomli")

    config = toml.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert "--cov-fail-under=100" in config["tool"]["pytest"]["ini_options"]["addopts"].split()


def test_mkdocs_pages_deploys_only_when_pages_is_enabled() -> None:
    """The Pages workflow should validate docs on PRs and only deploy configured Pages sites."""
    workflow = load_workflow("mkdocs-pages.yml")
    build_job = workflow["jobs"]["build"]
    deploy_job = workflow["jobs"]["deploy"]
    concurrency = workflow["concurrency"]

    assert "github.event.pull_request.number" in concurrency["group"]
    assert "github.ref" in concurrency["group"]
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"
    assert build_job["outputs"]["pages-enabled"] == "${{ steps.pages.outputs.enabled }}"
    assert (
        deploy_job["if"]
        == "github.event_name != 'pull_request' && needs.build.outputs.pages-enabled == 'true'"
    )

    steps = build_job["steps"]
    pages_check = next(step for step in steps if step.get("id") == "pages")
    assert pages_check["if"] == "github.event_name != 'pull_request'"
    assert 'get("build_type", "")' in pages_check["run"]  # nosec B101
    assert '[ "$build_type" = "workflow" ]' in pages_check["run"]  # nosec B101
    assert "build_type='${build_type:-unknown}', not 'workflow'" in pages_check["run"]  # nosec B101

    upload_step = next(
        step for step in steps if step.get("uses") == "actions/upload-pages-artifact@v5"
    )
    assert (
        upload_step["if"]
        == "github.event_name != 'pull_request' && steps.pages.outputs.enabled == 'true'"
    )


def test_security_codeql_configuration_is_present_on_pull_requests() -> None:
    """Match every scheduled CodeQL configuration on pull requests without extra audits."""
    workflow = load_workflow("security.yml")
    # PyYAML's YAML 1.1 loader reads the unquoted GitHub Actions 'on' key as True.
    assert workflow[True] == {
        "schedule": [{"cron": "0 6 * * 1"}],
        "workflow_dispatch": None,
        "pull_request": None,
    }
    assert workflow["permissions"] == {"contents": "read", "security-events": "write"}

    jobs = workflow["jobs"]
    assert set(jobs) == {"codeql", "semgrep", "dependency-audits", "sphinx-dependency-audit"}
    codeql = jobs["codeql"]
    assert "if" not in codeql
    assert "permissions" not in codeql
    assert "continue-on-error" not in codeql
    assert codeql["runs-on"] == "ubuntu-latest"
    assert codeql["steps"] == [
        {"name": "Check out repository", "uses": "actions/checkout@v7"},
        {
            "name": "Initialize CodeQL",
            "uses": "github/codeql-action/init@v4",
            "with": {"languages": "python,javascript"},
        },
        {"name": "Autobuild", "uses": "github/codeql-action/autobuild@v4"},
        {"name": "Perform CodeQL Analysis", "uses": "github/codeql-action/analyze@v4"},
    ]
    for job_id in ("semgrep", "dependency-audits", "sphinx-dependency-audit"):
        assert jobs[job_id]["if"] == "github.event_name != 'pull_request'"
        assert "continue-on-error" not in jobs[job_id]


def test_existing_primary_codeql_workflow_keeps_main_and_pr_checks() -> None:
    """Keep the existing Python scan while qualifying the scheduled configuration."""
    workflow = load_workflow("codeql.yml")
    assert workflow[True] == {"push": {"branches": ["main"]}, "pull_request": None}
    assert workflow["permissions"] == {"contents": "read", "security-events": "write"}
    job = workflow["jobs"]["analyze"]
    assert "if" not in job
    assert "continue-on-error" not in job
    assert job["steps"][-1]["uses"] == "github/codeql-action/analyze@v4"
