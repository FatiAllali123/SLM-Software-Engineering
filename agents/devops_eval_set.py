"""Jeu de validation de l'agent DevOps : fichiers écrits à la main, avec les problèmes attendus.

CE QUE CE JEU PROUVE : que les règles de devops_checks.py se comportent comme prévu sur des cas connus
(chaque règle se déclenche sur son cas, et ne se déclenche pas sur les fichiers propres ni sur les cas piégeux).
CE QU'IL NE PROUVE PAS : que les règles trouvent les problèmes de fichiers réels. Les cas et les règles ont le même
auteur ; c'est un test de correction de l'implémentation, pas une mesure de précision dans la vraie vie.

`expected` associe chaque règle attendue à sa gravité attendue (None = on ne vérifie pas la gravité).
Un cas propre a `expected` vide : aucune règle ne doit se déclencher.
Usage : python -m agents.devops_eval_set   (écrit app/docs/data/devops_eval.json)
"""
import json
import sys
from pathlib import Path

from .devops_checks import detect_kind, run_devops_checks

SHA = "a" * 40
PY_BASE = "FROM python:3.11-slim@sha256:" + "b" * 64 + "\n"

WF_BASE = """name: CI
on: [push]
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@""" + SHA + """
      - run: pip install -r requirements.txt
"""


def _wf(old: str, new: str) -> str:
    assert old in WF_BASE, old
    return WF_BASE.replace(old, new)


def _case(name: str, kind: str, text: str, **expected: str | None) -> dict:
    return {"name": name, "kind": kind, "text": text, "expected": expected}


EVAL_CASES: list[dict] = [
    # ------------------------------------------------ Dockerfile
    _case("df_propre", "dockerfile", PY_BASE
          + "RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*\n"
          "COPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\nCOPY . .\nUSER appuser\n"
          "HEALTHCHECK CMD curl -f http://localhost:8000/health || exit 1\nCMD [\"python\", \"app.py\"]\n"),
    _case("df_image_latest", "dockerfile", "FROM python:latest\nUSER app\n", DF001="medium"),
    _case("df_image_sans_tag", "dockerfile", "FROM node\nUSER node\n", DF001="medium"),
    _case("df_sans_user", "dockerfile", "FROM python:3.11-slim\nHEALTHCHECK CMD true\nCMD [\"python\", \"a.py\"]\n", DF002="medium"),
    _case("df_user_root", "dockerfile", "FROM python:3.11-slim\nUSER root\n", DF002="medium"),
    _case("df_add_local", "dockerfile", "FROM python:3.11-slim\nADD app.py /app/\nUSER app\n", DF003="low"),
    _case("df_curl_pipe_sh", "dockerfile",
          "FROM python:3.11-slim\nRUN curl -fsSL https://get.example.com/install.sh | sh\nUSER app\n", DF004="high"),
    _case("df_apt", "dockerfile", "FROM debian:12\nRUN apt-get update && apt-get install -y curl\nUSER app\n",
          DF005="low", DF006="low"),
    _case("df_pip_cache", "dockerfile", "FROM python:3.11-slim\nRUN pip install -r requirements.txt\nUSER app\n", DF007="low"),
    _case("df_secret_env", "dockerfile", "FROM python:3.11-slim\nENV DB_PASSWORD=hunter2\nUSER app\n", DF008="high"),
    _case("df_secret_arg", "dockerfile", "FROM python:3.11-slim\nARG API_TOKEN=abc123\nUSER app\n", DF008="high"),
    _case("df_sans_healthcheck", "dockerfile", "FROM python:3.11-slim\nUSER app\nCMD [\"python\", \"a.py\"]\n", DF009="low"),
    _case("df_pip_non_fige", "dockerfile",
          "FROM python:3.11-slim\nRUN pip install --no-cache-dir flask requests==2.31.0\nUSER app\n", DF010="medium"),
    # cas piégeux : rien ne doit être signalé
    _case("df_multi_etapes", "dockerfile",
          "FROM python:3.11-slim AS build\nRUN pip install --no-cache-dir build==1.0.3\nFROM build AS final\nUSER app\n"),
    _case("df_scratch", "dockerfile", "FROM scratch\nCOPY app /app\nUSER 1000\nHEALTHCHECK NONE\nENTRYPOINT [\"/app\"]\n"),
    _case("df_arg_sans_valeur", "dockerfile", "FROM python:3.11-slim\nARG GITHUB_TOKEN\nUSER app\n"),
    _case("df_env_reference", "dockerfile", "FROM python:3.11-slim\nENV API_KEY=$API_KEY\nUSER app\n"),
    _case("df_add_archive", "dockerfile", "FROM python:3.11-slim\nADD rootfs.tar.gz /\nUSER app\n"),
    _case("df_continuation", "dockerfile",
          "FROM python:3.11-slim\nRUN apt-get update \\\n && apt-get install -y --no-install-recommends curl \\\n"
          " && rm -rf /var/lib/apt/lists/*\nUSER app\n"),
    # ------------------------------------------------ workflow GitHub Actions
    _case("wf_propre", "workflow", WF_BASE),
    _case("wf_sans_permissions", "workflow", _wf("permissions:\n  contents: read\n", ""), GH002="medium"),
    _case("wf_action_officielle_tag", "workflow", _wf("@" + SHA, "@v4"), GH001="low"),
    _case("wf_action_tierce_tag", "workflow", _wf("actions/checkout@" + SHA, "peter-evans/create-pull-request@v6"), GH001="medium"),
    _case("wf_action_branche", "workflow", _wf("actions/checkout@" + SHA, "someone/action@main"), GH001="high"),
    _case("wf_pull_request_target", "workflow", _wf("on: [push]", "on:\n  pull_request_target:"), GH003="medium"),
    _case("wf_pull_request_target_dangereux", "workflow",
          _wf("on: [push]", "on:\n  pull_request_target:").replace(
              "      - run:", "      - with:\n          ref: ${{ github.event.pull_request.head.sha }}\n        uses: actions/checkout@" + SHA
              + "\n      - run:"), GH003="high"),
    _case("wf_injection_titre", "workflow", _wf("pip install -r requirements.txt", 'echo "${{ github.event.issue.title }}"'),
          GH004="high"),
    _case("wf_sans_timeout", "workflow", _wf("    timeout-minutes: 10\n", ""), GH005="low"),
    _case("wf_continue_on_error", "workflow", _wf("    steps:", "    continue-on-error: true\n    steps:"), GH006="low"),
    _case("wf_secret_dans_script", "workflow", _wf("pip install -r requirements.txt", "./deploy.sh ${{ secrets.TOKEN }}"),
          GH007="medium"),
    _case("wf_secret_affiche", "workflow", _wf("pip install -r requirements.txt", "echo ${{ secrets.TOKEN }}"), GH007="high"),
    _case("wf_runs_on_latest", "workflow", _wf("ubuntu-24.04", "ubuntu-latest"), GH008="low"),
    _case("wf_pip_non_fige", "workflow", _wf("pip install -r requirements.txt", "pip install ruff pytest==9.0.0"), GH009="medium"),
    _case("wf_curl_pipe_bash", "workflow", _wf("pip install -r requirements.txt", "curl -sSL https://x.example/i.sh | bash"),
          GH010="high"),
    _case("wf_write_all", "workflow", _wf("permissions:\n  contents: read", "permissions: write-all"), GH011="high"),
    # cas piégeux
    _case("wf_valeur_par_env", "workflow",
          _wf("      - run: pip install -r requirements.txt\n",
              "      - name: sûr\n        run: echo \"$TITLE\"\n        env:\n          TITLE: ${{ github.event.issue.title }}\n")),
    _case("wf_action_locale", "workflow", _wf("actions/checkout@" + SHA, "./.github/actions/setup")),
    _case("wf_pip_upgrade_pip", "workflow", _wf("pip install -r requirements.txt", "python -m pip install --upgrade pip")),
    # ------------------------------------------------ requirements.txt
    _case("rq_propre", "requirements",
          'flask==3.0.0\npytest==9.2.0\n# commentaire\n-r base.txt\nnumpy==1.26.4 ; python_version >= "3.9"\n'),
    _case("rq_borne_basse", "requirements", "flask>=2.0\npytest==9.2.0\n", RQ001="medium"),
    _case("rq_sans_version", "requirements", "requests\npytest==9.2.0\n", RQ001="medium"),
    _case("rq_joker", "requirements", "numpy==1.*\npytest==9.2.0\n", RQ001="medium"),
    _case("rq_git_branche", "requirements", "git+https://github.com/a/b.git@main#egg=b\npytest==9.2.0\n", RQ002="medium"),
    _case("rq_git_commit", "requirements", "git+https://github.com/a/b.git@" + "0123456789" * 4 + "#egg=b\npytest==9.2.0\n"),
    _case("rq_extra_index", "requirements", "--extra-index-url https://pypi.example.org/simple\nflask==3.0.0\n", RQ003="medium"),
    _case("rq_index_http", "requirements", "--index-url http://pypi.example.org/simple\nflask==3.0.0\n", RQ004="high"),
    _case("rq_trusted_host", "requirements", "--trusted-host pypi.example.org\nflask==3.0.0\n", RQ005="medium"),
    _case("rq_extra_index_http", "requirements", "--extra-index-url http://x.example/simple\nflask==3.0.0\n",
          RQ003="medium", RQ004="high"),
    # ------------------------------------------------ journal CI
    _case("lg_propre", "ci_log", "============ test session starts ============\ncollected 5 items\n\n"
          "agents/test_a.py .....                                  [100%]\n\n=== 5 passed in 1.20s ===\n"),
    _case("lg_test_en_echec", "ci_log", "FAILED tests/test_a.py::test_x - assert 1 == 2\n=== 1 failed, 4 passed in 2.00s ===\n",
          LG001="high"),
    _case("lg_style", "ci_log", "agents/a.py:3:1: F401 `os` imported but unused\nFound 1 error.\n", LG002="medium"),
    _case("lg_module_manquant", "ci_log", "E   ModuleNotFoundError: No module named 'foo'\n=== 1 error in 0.10s ===\n", LG003="medium"),
    _case("lg_installation", "ci_log", "ERROR: No matching distribution found for foo==9.9\n", LG004="high"),
    _case("lg_delai", "ci_log", "TimeoutError: step exceeded 600s\n", LG005="medium"),
    _case("lg_erreur_etape", "ci_log", "##[error]Process completed with exit code 1.\n", LG006="medium"),
    _case("lg_beaucoup_d_echecs", "ci_log",
          "".join(f"FAILED tests/t.py::test_{i} - assert False\n" for i in range(12)), LG001="high", LG000="low"),
]

# textes qui ne sont pas des fichiers DevOps : le type ne doit pas être reconnu
NOT_DEVOPS = ["Bonjour, voici le rapport de la semaine.\nTout se passe bien.\n", "def f(x):\n    return x + 1\n", "", "   \n\n# seulement un commentaire\n"]


def evaluate_cases(cases: list[dict] | None = None) -> dict:
    """Compare, pour chaque cas, les règles trouvées aux règles attendues."""
    cases = EVAL_CASES if cases is None else cases
    tp = fp = fn = 0
    failures, rows = [], []
    for case in cases:
        kind = detect_kind(case["text"])
        found: dict[str, str] = {}
        if kind == case["kind"]:
            findings, _ = run_devops_checks(case["text"], kind)
            for f in findings:
                found.setdefault(f["rule"], f["severity"])
        expected = case["expected"]
        missing = sorted(set(expected) - set(found))
        extra = sorted(set(found) - set(expected))
        wrong_severity = sorted(r for r, sev in expected.items() if sev and r in found and found[r] != sev)
        tp += len(set(expected) & set(found))
        fn += len(missing)
        fp += len(extra)
        ok = kind == case["kind"] and not (missing or extra or wrong_severity)
        rows.append({"name": case["name"], "kind": case["kind"], "detected_kind": kind, "ok": ok,
                     "missing": missing, "unexpected": extra, "wrong_severity": wrong_severity})
        if not ok:
            failures.append(rows[-1])
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    return {"n_cases": len(cases), "n_clean_or_tricky": sum(1 for c in cases if not c["expected"]),
            "n_expected_findings": tp + fn, "true_positives": tp, "false_positives": fp, "false_negatives": fn,
            "precision": round(precision, 3), "recall": round(recall, 3), "cases_ok": sum(r["ok"] for r in rows),
            "not_devops_rejected": sum(1 for t in NOT_DEVOPS if detect_kind(t) is None), "n_not_devops": len(NOT_DEVOPS),
            "failures": failures,
            "note": "Validation sur des cas écrits à la main avec les règles : correction de l'implémentation, "
                    "pas une mesure de précision sur des fichiers réels."}


def main() -> int:
    report = evaluate_cases()
    out = Path(__file__).resolve().parent.parent / "app" / "docs" / "data" / "devops_eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{report['cases_ok']}/{report['n_cases']} cas conformes ; précision {report['precision']}, rappel {report['recall']} "
          f"({report['true_positives']} problèmes attendus trouvés, {report['false_positives']} en trop, "
          f"{report['false_negatives']} manqués) ; {report['not_devops_rejected']}/{report['n_not_devops']} textes non DevOps rejetés")
    for f in report["failures"]:
        print("  ÉCART :", f)
    return 0 if not report["failures"] else 1


if __name__ == "__main__":
    sys.exit(main())
