"""Agent DevOps : analyse un Dockerfile, un workflow GitHub Actions, un requirements.txt ou un journal CI.

Même principe que les autres agents : les contrôles déterministes (devops_checks.py) FONT FOI, le modèle ne fait
que résumer, et sa réponse passe par la garde de sortie. L'agent ANALYSE ET RECOMMANDE, il n'exécute jamais rien
(pas de build, pas de déploiement, pas de git push) : le plan du groupe écarte le déploiement réel automatisé.

Ligne de commande, sans modèle (utilisable dans un workflow GitHub Actions) :
    python -m agents.devops [--fail-on high|medium|low] [--json] FICHIER...
"""
import argparse
import json
import sys
from pathlib import Path

from .devops_checks import KIND_LABELS, SEVERITY_RANK, deployment_readiness, detect_kind, run_devops_checks, verdict_for
from .devops_fixes import deployment_assistance
from .hardening import guard_summary
from .llm_protocol import LLMClient
from .prompts import DEVOPS_PROMPT_TEMPLATE
from .schemas import AgentResponse

MAX_FILE_BYTES = 1_000_000
PROMPT_CHARS = {"ci_log": 6000}  # un journal : on garde la fin, là où les erreurs apparaissent
DEFAULT_PROMPT_CHARS = 12000
UNKNOWN_KIND_MESSAGE = ("Type de fichier DevOps non reconnu (attendu : Dockerfile, workflow GitHub Actions, "
                        "requirements.txt ou journal CI).")


def _clip(text: str, kind: str) -> str:
    limit = PROMPT_CHARS.get(kind, DEFAULT_PROMPT_CHARS)
    if len(text) <= limit:
        return text
    return "[...début du fichier omis...]\n" + text[-limit:] if kind == "ci_log" else text[:limit] + "\n[...suite omise...]"


def _findings_text(findings: list[dict]) -> str:
    if not findings:
        return "- aucun"
    return "\n".join(f"- {f['rule']} ({f['severity']}) : {f['message']}" for f in findings[:30])


def _readiness(text: str, kind: str, findings: list[dict]) -> dict:
    """Liste de contrôle + aide au déploiement (corrections proposées, patch à relire, plan). Rien n'est exécuté."""
    return {**deployment_readiness(kind, findings), **deployment_assistance(text, kind, findings)}


def run_devops(code: str, client: LLMClient, prompt_code: str | None = None) -> AgentResponse:
    """`code` est le contenu du fichier ; `prompt_code` (par défaut `code`) est ce que voit le modèle."""
    kind = detect_kind(code)
    if kind is None:
        return AgentResponse(agent="devops", status="error", result="", error_message=UNKNOWN_KIND_MESSAGE)
    findings, stats = run_devops_checks(code, kind)
    prompt = DEVOPS_PROMPT_TEMPLATE.format(
        kind_label=KIND_LABELS[kind], findings_count=len(findings), findings_text=_findings_text(findings),
        code=_clip(code if prompt_code is None else prompt_code, kind))
    response = client.generate(prompt)

    payload = {"kind": kind, "findings": findings, "verdict": verdict_for(findings),
               "deployment_readiness": _readiness(code, kind, findings),
               "summary": response.text.strip() if response.text else "Analyse DevOps terminée."}
    if stats:
        payload["stats"] = stats
    if response.text:
        payload["summary"], guard = guard_summary(payload["summary"])
        if guard:
            payload["guard"] = guard
    return AgentResponse(
        agent="devops", status="ok", result=json.dumps(payload, ensure_ascii=False),
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0,
    )


# ---------------------------------------------------------------- ligne de commande (sans modèle)
GITHUB_LEVEL = {"high": "error", "medium": "warning", "low": "notice"}


def _escape_data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(text: str) -> str:
    return _escape_data(text).replace(":", "%3A").replace(",", "%2C")


def github_annotation(file: str, finding: dict) -> str:
    """Ligne d'annotation GitHub Actions : le problème s'affiche sur la bonne ligne du fichier dans la pull request."""
    props = f"file={_escape_property(file)}"
    if finding.get("line"):
        props += f",line={int(finding['line'])}"
    props += f",title={_escape_property(finding['rule'])}"
    return f"::{GITHUB_LEVEL[finding['severity']]} {props}::{_escape_data(finding['message'])}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agents.devops",
                                     description="Contrôles DevOps déterministes (aucun modèle, rien n'est exécuté).")
    parser.add_argument("files", nargs="+", help="Dockerfile, workflow .yml, requirements.txt ou journal CI")
    parser.add_argument("--fail-on", choices=("high", "medium", "low"), default="high",
                        help="gravité minimale qui fait échouer la commande (défaut : high)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="sortie JSON")
    output.add_argument("--github", action="store_true",
                        help="annotations GitHub Actions (les problèmes s'affichent sur les lignes du fichier)")
    args = parser.parse_args(argv)

    report, worst, unreadable = [], -1, False
    for name in args.files:
        path = Path(name)
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise OSError("fichier trop gros (plus de 1 Mo)")
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            report.append({"file": name, "error": str(exc)})
            unreadable = True
            continue
        kind = detect_kind(text)
        if kind is None:
            report.append({"file": name, "error": UNKNOWN_KIND_MESSAGE})
            unreadable = True
            continue
        findings, _ = run_devops_checks(text, kind)
        worst = max([worst, *(SEVERITY_RANK[f["severity"]] for f in findings)])
        report.append({"file": name, "kind": kind, "verdict": verdict_for(findings), "findings": findings,
                       "deployment_readiness": _readiness(text, kind, findings)})

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.github:
        for entry in report:
            if "error" in entry:
                print(f"::warning file={_escape_property(entry['file'])}::{_escape_data('ignoré : ' + entry['error'])}")
                continue
            for f in entry["findings"]:
                print(github_annotation(entry["file"], f))
    else:
        for entry in report:
            if "error" in entry:
                print(f"{entry['file']}: ignoré ({entry['error']})")
                continue
            print(f"{entry['file']} [{KIND_LABELS[entry['kind']]}] : {entry['verdict']}, {len(entry['findings'])} problème(s)")
            for f in entry["findings"]:
                where = f":{f['line']}" if f["line"] else ""
                print(f"  {entry['file']}{where}: [{f['severity']}] {f['rule']} {f['message']}")
    if worst >= SEVERITY_RANK[args.fail_on]:
        return 1
    return 2 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
