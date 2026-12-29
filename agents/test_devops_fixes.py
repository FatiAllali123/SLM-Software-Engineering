"""Aide au déploiement : corrections sûres, corrections à compléter, patch, plan, secrets, passage par le pipeline."""
import json

import pytest

from agents.devops import run_devops
from agents.devops_checks import detect_kind, run_devops_checks
from agents.devops_fixes import apply_fixes, deployment_assistance
from agents.pipeline import format_result_for_backend
from agents.schemas import AgentResponse

BAD_DOCKERFILE = (
    "FROM python:3.11\n"
    "ADD app.py /app/app.py\n"
    "RUN apt-get update && apt-get install -y curl\n"
    "RUN pip install flask\n"
    "CMD [\"python\", \"/app/app.py\"]\n"
)
BAD_WORKFLOW = (
    "name: ci\n"
    "on: [push]\n"
    "jobs:\n"
    "  build:\n"
    "    runs-on: ubuntu-latest\n"
    "    steps:\n"
    "      - uses: actions/checkout@v4\n"
    "      - run: echo hi\n"
)
BAD_REQUIREMENTS = "--trusted-host pypi.example.com\nflask\n--index-url http://pypi.example.com/simple\n"


def analyse(text):
    kind = detect_kind(text)
    findings, _ = run_devops_checks(text, kind)
    return kind, findings


def rules(text):
    return {f["rule"] for f in analyse(text)[1]}


def test_safe_dockerfile_fixes_make_their_rules_disappear():
    kind, findings = analyse(BAD_DOCKERFILE)
    fixed = apply_fixes(BAD_DOCKERFILE, kind, findings)
    assert {"DF003", "DF005", "DF006", "DF007", "DF002"} <= {f["rule"] for f in findings}
    assert not rules(fixed) & {"DF003", "DF005", "DF006", "DF007", "DF002"}
    assert "COPY app.py" in fixed and "USER app" in fixed and "--no-cache-dir" in fixed


def test_workflow_fixes_make_their_rules_disappear():
    kind, findings = analyse(BAD_WORKFLOW)
    fixed = apply_fixes(BAD_WORKFLOW, kind, findings)
    assert {"GH002", "GH005", "GH008"} <= {f["rule"] for f in findings}
    assert not rules(fixed) & {"GH002", "GH005", "GH008"}
    assert "ubuntu-24.04" in fixed and "timeout-minutes: 15" in fixed and "permissions:" in fixed


def test_requirements_fixes_make_their_rules_disappear():
    kind, findings = analyse(BAD_REQUIREMENTS)
    fixed = apply_fixes(BAD_REQUIREMENTS, kind, findings)
    assert not rules(fixed) & {"RQ004", "RQ005"}
    assert "https://pypi.example.com/simple" in fixed and "--trusted-host" not in fixed


def test_fixing_twice_changes_nothing_more():
    for text in (BAD_DOCKERFILE, BAD_WORKFLOW, BAD_REQUIREMENTS):
        kind, findings = analyse(text)
        once = apply_fixes(text, kind, findings)
        kind2, findings2 = analyse(once)
        assert apply_fixes(once, kind2, findings2) == once


def test_multi_line_instruction_is_never_rewritten_automatically():
    text = "FROM python:3.11\nRUN pip install \\\n    flask\nUSER app\n"
    kind, findings = analyse(text)
    assert "DF007" in {f["rule"] for f in findings}
    assert apply_fixes(text, kind, findings) == text
    assert deployment_assistance(text, kind, findings)["suggested_patch"] == ""


def test_fixes_that_need_a_human_choice_are_to_complete_and_invent_no_value():
    out = deployment_assistance(BAD_WORKFLOW, "workflow", analyse(BAD_WORKFLOW)[1])
    pinned = [f for f in out["suggested_fixes"] if f["rules"] == ["GH001"]]
    assert pinned and pinned[0]["action"] == "to_complete" and pinned[0]["after"] is None
    assert "gh api repos/actions/checkout" in pinned[0]["note"]

    docker = "FROM python:latest\nUSER app\nHEALTHCHECK CMD true\n"
    out = deployment_assistance(docker, "dockerfile", analyse(docker)[1])
    latest = [f for f in out["suggested_fixes"] if f["rules"] == ["DF001"]]
    assert latest and latest[0]["action"] == "to_complete" and latest[0]["after"] is None


def test_patch_is_a_unified_diff_with_expected_content():
    out = deployment_assistance(BAD_DOCKERFILE, "dockerfile", analyse(BAD_DOCKERFILE)[1])
    patch = out["suggested_patch"]
    assert patch.startswith("--- a/Dockerfile\n+++ b/Dockerfile\n")
    assert "-ADD app.py /app/app.py" in patch and "+COPY app.py /app/app.py" in patch
    assert out["patch_masked"] is False


def test_secrets_never_appear_in_fixes_or_patch_and_the_patch_says_so():
    text = "FROM python:3.11\nENV API_KEY=abcdef1234567890abcdef\nADD a.py /a.py\nUSER app\nHEALTHCHECK CMD true\n"
    out = deployment_assistance(text, "dockerfile", analyse(text)[1])
    assert "abcdef1234567890abcdef" not in json.dumps(out)
    assert out["patch_masked"] is True


def test_clean_files_get_no_fix_but_still_a_plan():
    clean = "FROM python:3.11-slim\nUSER app\nHEALTHCHECK CMD true\nCOPY a.py /a.py\n"
    out = deployment_assistance(clean, "dockerfile", analyse(clean)[1])
    assert out["suggested_fixes"] == [] and out["suggested_patch"] == ""
    assert out["deployment_plan"][-1]["action"].startswith("Déployer seulement après validation humaine")


def test_plan_is_numbered_starts_with_blocking_rules_and_runs_nothing():
    text = "FROM python:3.11\nENV API_KEY=abcdef1234567890abcdef\nUSER app\nHEALTHCHECK CMD true\n"
    kind, findings = analyse(text)
    assert any(f["severity"] == "high" for f in findings)
    plan = deployment_assistance(text, kind, findings)["deployment_plan"]
    assert [s["step"] for s in plan] == list(range(1, len(plan) + 1))
    assert plan[0]["action"].startswith("Corriger d'abord") and "DF008" in plan[0]["action"]
    assert all(isinstance(s["commands"], list) for s in plan)


def test_no_blocking_rule_means_no_correction_step_first():
    kind, findings = analyse("FROM python:latest\nUSER root\n")
    assert not deployment_assistance("FROM python:latest\nUSER root\n", kind, findings)["deployment_plan"][0][
        "action"].startswith("Corriger d'abord")


def test_log_and_unknown_kinds_get_no_patch():
    out = deployment_assistance("npm ERR! code ELIFECYCLE", "ci_log", [])
    assert out["suggested_patch"] == "" and out["suggested_fixes"] == []
    assert deployment_assistance("x", "autre", [])["suggested_patch"] == ""


class _Response:
    text = "Résumé."
    input_tokens = 10
    output_tokens = 5
    latency_ms = 1.0


class _Client:
    def generate(self, prompt):
        return _Response()


def test_assistance_survives_the_frozen_pipeline_formatter():
    response = run_devops(BAD_DOCKERFILE, _Client())
    assert isinstance(response, AgentResponse) and response.status == "ok"
    formatted = format_result_for_backend("devops", response.result)
    readiness = formatted["deployment_readiness"]
    assert readiness["suggested_fixes"] and readiness["suggested_patch"] and readiness["deployment_plan"]
    assert {"ready", "reason", "checklist", "next_steps"} <= set(readiness)


@pytest.mark.parametrize("text", [BAD_DOCKERFILE, BAD_WORKFLOW, BAD_REQUIREMENTS])
def test_assistance_is_deterministic_and_bounded(text):
    kind, findings = analyse(text)
    first = deployment_assistance(text, kind, findings)
    assert first == deployment_assistance(text, kind, findings)
    assert len(first["suggested_fixes"]) <= 30 and len(first["suggested_patch"]) <= 20100
