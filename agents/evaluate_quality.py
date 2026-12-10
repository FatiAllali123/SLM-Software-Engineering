"""Évaluation de la qualité des tests générés (Q3).

Ce script mesure combien de tests générés par le pipeline s'exécutent
et passent, en mode Single-Agent et Multi-Agent.
"""
from .llm_client_stub import LLMClientStub
from .llm_protocol import LLMClient
from .pipeline import run_pipeline

# Jeu fixe de 10 problèmes Python (avec des fonctions à tester)
PROBLEMS = [
    {
        "name": "addition",
        "code": "def addition(a, b):\n    return a + b",
    },
    {
        "name": "factorielle",
        "code": "def factorielle(n):\n    if n <= 1:\n        return 1\n    return n * factorielle(n - 1)",
    },
    {
        "name": "est_pair",
        "code": "def est_pair(n):\n    return n % 2 == 0",
    },
    {
        "name": "maximum",
        "code": "def maximum(lst):\n    return max(lst) if lst else None",
    },
    {
        "name": "compte_voyelles",
        "code": "def compte_voyelles(s):\n    return sum(1 for c in s.lower() if c in 'aeiouy')",
    },
    {
        "name": "inverse_chaine",
        "code": "def inverse_chaine(s):\n    return s[::-1]",
    },
    {
        "name": "somme_liste",
        "code": "def somme_liste(lst):\n    return sum(lst)",
    },
    {
        "name": "est_palindrome",
        "code": "def est_palindrome(s):\n    return s == s[::-1]",
    },
    {
        "name": "compte_mots",
        "code": "def compte_mots(phrase):\n    return len(phrase.split())",
    },
    {
        "name": "moyenne",
        "code": "def moyenne(lst):\n    return sum(lst) / len(lst) if lst else 0",
    },
]


def _executer_tests(tests_code: str, code_original: str) -> tuple[int, int]:
    """Exécute les tests générés et renvoie (tests_passes, tests_total).
    
    Utilise exec() dans un espace de noms isolé.
    """
    if not tests_code or "def test_" not in tests_code:
        return 0, 0
    
    # On combine le code original et les tests
    full_code = code_original + "\n\n" + tests_code
    
    # Espace de noms isolé
    namespace = {}
    
    try:
        # On exécute le code (définit les fonctions et les tests)
        exec(full_code, namespace)
        
        # On trouve toutes les fonctions de test et on les exécute
        test_functions = [name for name in namespace if name.startswith("test_") and callable(namespace[name])]
        
        passed = 0
        for test_name in test_functions:
            try:
                namespace[test_name]()
                passed += 1
            except Exception:
                # On ignore les exceptions (les tests qui échouent)
                pass
        
        return passed, len(test_functions)
    except SyntaxError:
        return 0, 0
    except Exception:
        return 0, 0


def evaluate_quality(llm: LLMClient = None):
    """Évalue la qualité des tests générés en Single-Agent et Multi-Agent."""
    print("🚀 Évaluation de la qualité des tests générés (Q3)...\n")
    
    if llm is None:
        llm = LLMClientStub()
        print("⚠️ Utilisation du Stub (les chiffres sont simulés).")
    
    results_single = []
    results_multi = []
    
    for problem in PROBLEMS:
        print(f"Traitement de {problem['name']}...")
        
        # Mode Single-Agent
        res_single = run_pipeline(
            task="generate_tests",
            code=problem["code"],
            language="python",
            mode="single_agent",
            llm=llm
        )
        tests_single = res_single["result"].get("tests", "")
        passed_s, total_s = _executer_tests(tests_single, problem["code"])
        results_single.append({"name": problem["name"], "passed": passed_s, "total": total_s})
        
        # Mode Multi-Agent
        res_multi = run_pipeline(
            task="generate_tests",
            code=problem["code"],
            language="python",
            mode="multi_agent",
            llm=llm
        )
        tests_multi = res_multi["result"].get("tests", "")
        passed_m, total_m = _executer_tests(tests_multi, problem["code"])
        results_multi.append({"name": problem["name"], "passed": passed_m, "total": total_m})
    
    # Affichage du tableau
    print("\n" + "="*80)
    print("📊 TABLEAU DE QUALITÉ (Q3)")
    print("="*80)
    print("\n| Problème | Single-Agent (tests passés / total) | Multi-Agent (tests passés / total) |")
    print("|---|---|---|")
    
    total_single_passed = 0
    total_single_tests = 0
    total_multi_passed = 0
    total_multi_tests = 0
    
    for i, problem in enumerate(PROBLEMS):
        s = results_single[i]
        m = results_multi[i]
        print(f"| {problem['name']} | {s['passed']} / {s['total']} | {m['passed']} / {m['total']} |")
        total_single_passed += s["passed"]
        total_single_tests += s["total"]
        total_multi_passed += m["passed"]
        total_multi_tests += m["total"]
    
    print(f"\n**Total Single-Agent** : {total_single_passed} / {total_single_tests} tests passés")
    print(f"\n**Total Multi-Agent** : {total_multi_passed} / {total_multi_tests} tests passés")
    print("\n" + "="*80)


if __name__ == "__main__":
    evaluate_quality()