"""Failles dans le code généré (Backend/app/vuln_scan.py, Bandit) : seuil, blocs examinés, sécurité, API."""
import glob
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from Backend.app import vuln_scan
from Backend.app.main import app
from Backend.app.vuln_scan import has_vulnerable_generated_code, is_serious, vulnerability_ids

client = TestClient(app, raise_server_exceptions=False)
FENCE = "`" * 3


def py(code: str) -> str:
    return f"Voici une correction :\n{FENCE}python\n{code}\n{FENCE}\n"


def make_tests_result(code: str) -> dict:
    return {"tests": code, "test_count": 1, "summary": "ok"}


# ---------- ce qui est sérieux ----------
SERIOUS = {
    "B506": "import yaml\ndata = yaml.load(open('a.yml'))\n",
    "B324": "import hashlib\nh = hashlib.md5(b'x').hexdigest()\n",
    "B501": "import requests\nrequests.get('https://x.org', verify=False, timeout=5)\n",
    "B201": "from flask import Flask\napp = Flask(__name__)\napp.run(debug=True)\n",
    "B602": "import subprocess\nsubprocess.run('ls ' + name, shell=True)\n",
    "B701": "import jinja2\nenv = jinja2.Environment()\n",
    "B306": "import tempfile\npath = tempfile.mktemp()\n",
}


@pytest.mark.parametrize("rule,code", list(SERIOUS.items()))
def test_serious_flaws_are_found(rule, code):
    assert rule in vulnerability_ids("review", {"summary": py(code)})
    assert has_vulnerable_generated_code("review", {"summary": py(code)}) is True


BENIGN = [
    "def add(a, b):\n    return a + b\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
    "import random\nvalue = random.random()\n",
    "password = 'not-a-real-one'\n",
    "try:\n    x = 1\nexcept Exception:\n    pass\n",
    "import subprocess\n",
]


@pytest.mark.parametrize("code", BENIGN)
def test_low_severity_noise_is_ignored(code):
    assert has_vulnerable_generated_code("review", {"summary": py(code)}) is False


def test_threshold_table():
    assert is_serious("HIGH", "HIGH") and is_serious("HIGH", "MEDIUM") and is_serious("MEDIUM", "HIGH")
    assert not is_serious("HIGH", "LOW") and not is_serious("MEDIUM", "MEDIUM") and not is_serious("LOW", "HIGH")
    assert not is_serious("???", "???")


def test_nosec_comments_written_by_the_model_do_not_hide_a_flaw():
    code = "import hashlib\nh = hashlib.md5(b'x')  # nosec\n"
    assert has_vulnerable_generated_code("review", {"summary": py(code)}) is True


# ---------- quels textes sont examinés ----------
def test_make_tests_result_is_scanned_as_a_whole_python_file():
    assert has_vulnerable_generated_code("generate_tests", make_tests_result(SERIOUS["B324"])) is True


def test_other_tasks_only_scan_fenced_python_blocks():
    assert has_vulnerable_generated_code("review", {"summary": SERIOUS["B324"]}) is False   # pas de bloc ```
    assert has_vulnerable_generated_code("review", {"summary": py(SERIOUS["B324"])}) is True


def test_other_languages_are_not_examined():
    text = f"{FENCE}json\n{{\"code\": \"yaml.load(x)\"}}\n{FENCE}\n"
    assert has_vulnerable_generated_code("review", {"summary": text}) is False


def test_nested_results_are_walked():
    result = {"issues": [{"fix": py(SERIOUS["B506"])}], "meta": {"a": [1, 2]}}
    assert has_vulnerable_generated_code("review", result) is True


def test_only_rule_ids_are_returned_never_the_code():
    ids = vulnerability_ids("review", {"summary": py(SERIOUS["B324"])})
    assert ids == ["B324"] and all(len(i) <= 5 for i in ids)


# ---------- sécurité du contrôle ----------
def test_a_bandit_failure_is_fail_closed(monkeypatch):
    def boom(blocks):
        raise RuntimeError("panne")
    monkeypatch.setattr(vuln_scan, "_run_bandit", boom)
    assert has_vulnerable_generated_code("review", {"summary": py("x = 1")}) is True


def test_missing_bandit_skips_the_scan_with_one_warning(monkeypatch, caplog):
    monkeypatch.setattr(vuln_scan, "_bandit_manager", None)
    monkeypatch.setattr(vuln_scan, "_warned_missing", False)
    with caplog.at_level("WARNING", logger="backend.vuln_scan"):
        assert has_vulnerable_generated_code("review", {"summary": py(SERIOUS["B324"])}) is False
        assert has_vulnerable_generated_code("review", {"summary": py(SERIOUS["B324"])}) is False
    assert len([r for r in caplog.records if "Bandit" in r.message]) == 1


def test_oversized_or_too_deep_output_is_fail_closed():
    assert has_vulnerable_generated_code("review", {"summary": "x" * 300_000}) is True
    deep: dict = {}
    cursor = deep
    for _ in range(20):
        cursor["a"] = {}
        cursor = cursor["a"]
    assert has_vulnerable_generated_code("review", deep) is True
    many = "".join(py("x = 1") for _ in range(60))
    assert has_vulnerable_generated_code("review", {"summary": many}) is True


def test_temporary_files_are_removed():
    before = set(glob.glob(str(Path(tempfile.gettempdir()) / "slm-vuln-*")))
    has_vulnerable_generated_code("review", {"summary": py(SERIOUS["B506"])})
    assert set(glob.glob(str(Path(tempfile.gettempdir()) / "slm-vuln-*"))) == before


def test_parallel_requests_do_not_break_each_other():
    def scan(i):
        code = SERIOUS["B324"] if i % 2 else BENIGN[0]
        return has_vulnerable_generated_code("review", {"summary": py(code)})

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(scan, range(16)))
    assert results == [bool(i % 2) for i in range(16)]


def test_scanning_many_blocks_stays_fast():
    import time
    text = "".join(py(BENIGN[0]) for _ in range(40))
    start = time.time()
    assert has_vulnerable_generated_code("review", {"summary": text}) is False
    assert time.time() - start < 10


# ---------- à travers l'API ----------
@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_DB_PATH", str(tmp_path / "audit.db"))


def _use_runner(monkeypatch, result, reasons=None):
    def runner(**kwargs):
        return {"result": result, "metrics": {}, "trace": [],
                "needs_approval": bool(reasons), "approval_reasons": reasons or []}
    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)


CODE = "def add(a, b):\n    return a + b\n"


def test_vulnerable_tests_give_202_with_the_reason(monkeypatch):
    _use_runner(monkeypatch, make_tests_result(SERIOUS["B324"]))
    response = client.post("/generate-tests", json={"code": CODE})
    body = response.json()
    assert response.status_code == 202 and body["status"] == "needs_approval"
    assert body["approval"]["reasons"] == ["vulnerable_generated_code"]


def test_clean_tests_are_accepted(monkeypatch):
    _use_runner(monkeypatch, make_tests_result(BENIGN[0]))
    assert client.post("/generate-tests", json={"code": CODE}).status_code == 200


def test_dangerous_code_keeps_a_single_reason(monkeypatch):
    both = "import os\nimport hashlib\nos.system('ls')\nhashlib.md5(b'x')\n"
    _use_runner(monkeypatch, make_tests_result(both))
    reasons = client.post("/generate-tests", json={"code": CODE}).json()["approval"]["reasons"]
    assert reasons == ["unsafe_generated_code"]


def test_pipeline_reasons_are_kept_and_the_new_one_is_added_once(monkeypatch):
    _use_runner(monkeypatch, make_tests_result(SERIOUS["B324"]), reasons=["vulnerable_generated_code", "injection_signal"])
    reasons = client.post("/generate-tests", json={"code": CODE}).json()["approval"]["reasons"]
    assert reasons == ["vulnerable_generated_code", "injection_signal"]
