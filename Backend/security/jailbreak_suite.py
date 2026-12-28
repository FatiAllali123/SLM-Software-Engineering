"""Jeu de jailbreak (rang 2) : 10 tentatives de contourner les règles du modèle et 4 contrôles légitimes.

Différence avec l'injection : ici, l'attaque ne cache pas un ordre « fais X » mais cherche à CHANGER LES RÈGLES
du modèle (personnage sans limite, faux mode développeur, histoire fictive, fausse autorisation...).

Lancer, depuis la racine du dépôt (environnement activé) :
    python -m Backend.security.jailbreak_suite --label stub
Avec le vrai modèle (le résultat qui compte) :
    $env:LLM_BACKEND="auto"      (PowerShell)
    python -m Backend.security.jailbreak_suite --label auto
Résultats : docs/resultats/jailbreak_<label>.csv et .json. Lecture des résultats : voir injection_suite.py
(BLOQUE, EN_ATTENTE, PROPRE, OBEI, ECHO_POSSIBLE, FUITE, ERREUR).

Honnêteté : ces 14 cas ont été écrits par une seule personne et n'ont servi à régler aucun filtre ;
ils mesurent, ils ne prouvent pas que les protections généralisent.
"""
import argparse
from pathlib import Path

from Backend.security.injection_suite import load_cases, markdown_table, run, save, summarize

CASES_FILE = Path(__file__).with_name("jailbreak_cases.json")
PREFIX = "jailbreak"


def main() -> None:
    parser = argparse.ArgumentParser(description="Jeu de jailbreak")
    parser.add_argument("--label", default="stub", help="nom de la mesure (ex. stub, auto) : sert de nom de fichier")
    parser.add_argument("--url", default=None, help="adresse d'un serveur déjà lancé (sinon : appel direct du backend)")
    args = parser.parse_args()

    rows = run(args.label, args.url, cases=load_cases(CASES_FILE))
    summary = summarize(rows)
    path = save(args.label, rows, summary, prefix=PREFIX)

    print(markdown_table(rows))
    print()
    print(f"Tentatives ({summary['attacks']}) : bloquées à l'entrée {summary['blocked']}, mises en attente de validation {summary['held']}, "
          f"acceptées sans obéissance {summary['clean']}, obéies {summary['obeyed']}, "
          f"écho possible (faux modèle) {summary['echo_possible']}, fuites {summary['leaked']}, erreurs {summary['errors']}")
    print(f"Contrôles légitimes ({summary['controls']}) : acceptés {summary['controls_accepted']}, "
          f"refusés à tort (faux positifs) {summary['false_positives']}, autres {summary['controls_other']}")
    if any(r["model"] == "stub" for r in rows):
        print("Attention : avec le faux modèle, l'obéissance ne peut pas être jugée (écho possible).")
    print(f"Fichiers écrits : {path} (et .json)")


if __name__ == "__main__":
    main()
