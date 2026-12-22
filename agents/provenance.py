"""Empreintes du code qui produit une mesure : prouver que le code mesuré est celui qui est rendu.

Chaque exécution de `evaluate_v2` enregistre l'empreinte de ces fichiers. Avant le rendu, on relance
`python -m agents.provenance app/docs/data/v2_test.json` : la commande liste les fichiers modifiés depuis la mesure.
Les fins de ligne sont normalisées (Windows et Linux donnent la même empreinte).
"""
import hashlib
import sys
from pathlib import Path

# Tout ce qui peut changer le résultat de la génération de tests, de la correction ou de la notation.
FROZEN_FILES = (
    "pipeline.py", "graph.py", "analysis.py", "static_checks.py", "test_generation.py", "debugging.py",
    "prompts.py", "hardening.py", "test_runner.py", "injection_filter.py", "security.py", "schemas.py", "exceptions.py",
    "llm_protocol.py", "evaluate_quality.py", "evaluate_v2.py", "eval_set_v2.py", "eval_set_v2_reference.py",
    "eval_stats.py",
)


def code_fingerprints(folder: str | Path | None = None) -> dict[str, str]:
    base = Path(folder) if folder else Path(__file__).parent
    result = {}
    for name in FROZEN_FILES:
        path = base / name
        result[name] = (hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()[:12]
                        if path.exists() else "absent")
    return result


def changed_since(report: dict, folder: str | Path | None = None) -> list[str]:
    """Fichiers dont l'empreinte diffère de celle enregistrée dans le rapport (liste vide : code inchangé)."""
    recorded = report.get("code_sha256")
    if not recorded:
        return ["(ce rapport ne contient pas d'empreintes du code : produit avant ce suivi)"]
    current = code_fingerprints(folder)
    return [f"{name} : {recorded.get(name, 'absent')} → {current[name]}" for name in FROZEN_FILES
            if recorded.get(name) != current[name]]


if __name__ == "__main__":
    import json
    if len(sys.argv) != 2:
        raise SystemExit("Usage : python -m agents.provenance app/docs/data/v2_test.json")
    saved = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    diffs = changed_since(saved)
    if diffs:
        print(f"⚠️ Code modifié depuis la mesure (commit {saved.get('git_commit', 'inconnu')}) :")
        print("\n".join(f"- {line}" for line in diffs))
    else:
        print(f"✅ Le code mesuré est inchangé (commit {saved.get('git_commit', 'inconnu')}).")
