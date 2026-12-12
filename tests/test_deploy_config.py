"""CD の設定（ci.yml の deploy ジョブ・wrangler.jsonc）に、決めたことが書いてあるか。

公開そのものは main にマージしないと動かないので、ここでは設定のファイルだけを見る。
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def workflow():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


@pytest.fixture
def deploy_job(workflow):
    return workflow["jobs"]["deploy"]


def wrangler_lines():
    """wrangler.jsonc の、コメントでない行（前後の空白を除く）。"""
    text = (ROOT / "wrangler.jsonc").read_text(encoding="utf-8")
    lines = (line.strip() for line in text.splitlines())
    return [line for line in lines if line and not line.startswith("//")]


def test_deploy_waits_for_check(deploy_job):
    assert deploy_job["needs"] == "check"


def test_deploy_runs_only_on_push_to_main(deploy_job):
    assert deploy_job["if"] == (
        "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    )


def test_deploy_uses_production_environment(deploy_job):
    assert deploy_job["environment"] == "production"


def test_deploy_is_not_cancelled_midway(deploy_job):
    assert deploy_job["concurrency"] == {"group": "deploy", "cancel-in-progress": False}


def test_cloudflare_steps_run_in_order(deploy_job):
    runs = [
        step["run"] for step in deploy_job["steps"] if "wrangler" in step.get("run", "")
    ]

    assert runs == [
        "npx wrangler d1 time-travel info diary",
        "npx wrangler d1 migrations apply diary --remote",
        "uv run pywrangler deploy",
    ]


def test_token_is_given_only_to_cloudflare_steps(workflow, deploy_job):
    assert "env" not in workflow
    assert "env" not in deploy_job
    for step in deploy_job["steps"]:
        uses_cloudflare = "wrangler" in step.get("run", "")
        has_token = "CLOUDFLARE_API_TOKEN" in step.get("env", {})
        assert has_token == uses_cloudflare, step


def test_check_job_cannot_read_token(workflow):
    check_job = workflow["jobs"]["check"]

    assert "environment" not in check_job
    assert "CLOUDFLARE_API_TOKEN" not in str(check_job)


def test_workers_dev_url_is_enabled():
    assert '"workers_dev": true,' in wrangler_lines()


def test_version_urls_are_disabled():
    assert '"preview_urls": false,' in wrangler_lines()
