"""Jeu de problèmes v2 pour évaluer la génération de tests (Q3) et leur correction (Q4).

Pourquoi un v2 : le jeu v1 (agents/evaluate_quality.py, 10 fonctions d'une ligne, un seul bug chacune)
est trop petit et trop simple pour départager des méthodes. Il reste inchangé : ses résultats sont
conservés tels quels.

Contenu : 30 fonctions réalistes (branches, exceptions, chaînes, listes, dictionnaires, classes),
chacune avec une docstring qui documente le comportement attendu, et 3 versions buggées (mutants).
Un test est jugé sur sa capacité à passer sur le code correct ET à détecter chaque mutant.

Séparation réglage / test (à respecter, sinon les résultats ne valent rien) :
- "dev"  (10 fonctions) : pour essayer des changements de prompt ou d'agent ;
- "test" (20 fonctions) : à lancer UNE SEULE FOIS, à la fin, une fois le code et les prompts figés.

Les tests écrits à la main (eval_set_v2_reference.py) prouvent que chaque mutant est un vrai bug :
ils passent sur le code correct et échouent sur chaque mutant. Ils ne servent qu'à valider le jeu.
"""
import ast
import textwrap
from collections.abc import Callable

from .eval_set_v2_reference import REFERENCE_TESTS
from .test_runner import RunResult

# (nom, séparation, code correct, [(texte remplacé, remplaçant), ...]) : chaque mutant = 1 remplacement
_SPECS = [
    ("clamp", "dev", '''
def clamp(x, bas, haut):
    """Ramène x dans l'intervalle [bas, haut]. Lève ValueError si bas > haut."""
    if bas > haut:
        raise ValueError("bas doit être inférieur ou égal à haut")
    if x < bas:
        return bas
    if x > haut:
        return haut
    return x
''', [("if bas > haut:", "if bas >= haut:"), ("return bas", "return haut"), ("if x > haut:", "if x > bas:")]),

    ("fizzbuzz", "dev", '''
def fizzbuzz(n):
    """Renvoie "FizzBuzz" si n est multiple de 15, "Fizz" s'il est multiple de 3, "Buzz" s'il est multiple de 5,
    sinon n écrit sous forme de chaîne."""
    if n % 15 == 0:
        return "FizzBuzz"
    if n % 3 == 0:
        return "Fizz"
    if n % 5 == 0:
        return "Buzz"
    return str(n)
''', [("n % 15 == 0", "n % 5 == 0"), ('return "Fizz"', 'return "Buzz"'), ("return str(n)", "return n")]),

    ("est_bissextile", "dev", '''
def est_bissextile(annee):
    """Une année est bissextile si elle est divisible par 4, sauf les multiples de 100 qui ne sont pas
    multiples de 400."""
    return annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0)
''', [("annee % 400 == 0", "annee % 200 == 0"), ("annee % 100 != 0", "annee % 100 == 0"),
      ("annee % 4 == 0 and", "annee % 2 == 0 and")]),

    ("moyenne_ponderee", "dev", '''
def moyenne_ponderee(valeurs, poids):
    """Moyenne des valeurs pondérée par les poids. Lève ValueError si les deux listes n'ont pas la même
    longueur ou si la somme des poids est nulle."""
    if len(valeurs) != len(poids):
        raise ValueError("listes de longueurs différentes")
    total = sum(poids)
    if total == 0:
        raise ValueError("somme des poids nulle")
    return sum(v * p for v, p in zip(valeurs, poids)) / total
''', [("if len(valeurs) != len(poids):", "if len(valeurs) < len(poids):"), ("if total == 0:", "if total < 0:"),
      ("sum(v * p for", "sum(v + p for")]),

    ("somme_chiffres", "dev", '''
def somme_chiffres(n):
    """Somme des chiffres de l'entier n (le signe est ignoré)."""
    return sum(int(c) for c in str(abs(n)))
''', [("abs(n)", "n"), ("int(c) for", "int(c) * 2 for"), ("sum(", "max(")]),

    ("capitaliser_mots", "dev", '''
def capitaliser_mots(phrase):
    """Met la première lettre de chaque mot en majuscule et le reste en minuscules. Les mots sont séparés
    par des espaces ; le résultat les sépare par un seul espace."""
    return " ".join(mot[0].upper() + mot[1:].lower() for mot in phrase.split())
''', [("mot[1:].lower()", "mot[1:]"), ("phrase.split()", "phrase.split(' ')"), ("mot[0].upper()", "mot[0]")]),

    ("fusionner_intervalles", "dev", '''
def fusionner_intervalles(intervalles):
    """Fusionne les intervalles (debut, fin) qui se chevauchent ou se touchent.
    Renvoie une liste de tuples triée par début."""
    resultat = []
    for debut, fin in sorted(intervalles):
        if resultat and debut <= resultat[-1][1]:
            resultat[-1] = (resultat[-1][0], max(resultat[-1][1], fin))
        else:
            resultat.append((debut, fin))
    return resultat
''', [("debut <= resultat[-1][1]", "debut < resultat[-1][1]"), ("max(resultat[-1][1], fin)", "fin"),
      ("sorted(intervalles)", "intervalles")]),

    ("compter_occurrences", "dev", '''
def compter_occurrences(mots):
    """Compte les occurrences de chaque mot, sans tenir compte de la casse.
    Renvoie un dictionnaire {mot_en_minuscules: nombre}."""
    comptes = {}
    for mot in mots:
        cle = mot.lower()
        comptes[cle] = comptes.get(cle, 0) + 1
    return comptes
''', [("cle = mot.lower()", "cle = mot"), ("comptes.get(cle, 0) + 1", "comptes.get(cle, 0) + 2"),
      ("comptes.get(cle, 0)", "comptes.get(cle, 1)")]),

    ("convertir_temperature", "dev", '''
def convertir_temperature(valeur, unite):
    """Convertit une température. unite "C" : de Celsius vers Fahrenheit ; unite "F" : de Fahrenheit
    vers Celsius. Lève ValueError pour toute autre unité."""
    if unite == "C":
        return valeur * 9 / 5 + 32
    if unite == "F":
        return (valeur - 32) * 5 / 9
    raise ValueError("unité inconnue")
''', [("valeur * 9 / 5 + 32", "valeur * 9 / 5 - 32"), ("(valeur - 32) * 5 / 9", "(valeur - 32) * 9 / 5"),
      ('raise ValueError("unité inconnue")', "return valeur")]),

    ("Pile", "dev", '''
class Pile:
    """Pile (dernier entré, premier sorti). pop et sommet lèvent IndexError si la pile est vide."""

    def __init__(self):
        self._elements = []

    def push(self, element):
        self._elements.append(element)

    def pop(self):
        if not self._elements:
            raise IndexError("pile vide")
        return self._elements.pop()

    def sommet(self):
        if not self._elements:
            raise IndexError("pile vide")
        return self._elements[-1]

    def est_vide(self):
        return not self._elements

    def taille(self):
        return len(self._elements)
''', [("return self._elements.pop()", "return self._elements.pop(0)"),
      ("return self._elements[-1]", "return self._elements[0]"),
      ("return not self._elements", "return bool(self._elements)")]),

    ("est_premier", "test", '''
def est_premier(n):
    """Renvoie True si n est un nombre premier. Les nombres inférieurs à 2 ne sont pas premiers."""
    if n < 2:
        return False
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return False
    return True
''', [("if n < 2:", "if n < 1:"), ("int(n ** 0.5) + 1", "int(n ** 0.5)"), ("if n % i == 0:", "if n % i == 1:")]),

    ("pgcd", "test", '''
def pgcd(a, b):
    """Plus grand commun diviseur de a et b, toujours positif ou nul. pgcd(0, 0) vaut 0."""
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a
''', [("a, b = abs(a), abs(b)", "pass"), ("a % b", "a // b"), ("while b:", "while a:")]),

    ("fibonacci", "test", '''
def fibonacci(n):
    """Renvoie le n-ième nombre de Fibonacci (fibonacci(0) vaut 0, fibonacci(1) vaut 1).
    Lève ValueError si n est négatif."""
    if n < 0:
        raise ValueError("n doit être positif ou nul")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
''', [("if n < 0:", "if n <= 0:"), ("a, b = 0, 1", "a, b = 1, 1"), ("a, b = b, a + b", "a, b = b, a + a")]),

    ("binaire", "test", '''
def binaire(n):
    """Renvoie l'écriture binaire de l'entier n sous forme de chaîne, sans préfixe (binaire(5) vaut "101").
    Lève ValueError si n est négatif."""
    if n < 0:
        raise ValueError("n doit être positif ou nul")
    if n == 0:
        return "0"
    bits = ""
    while n > 0:
        bits = str(n % 2) + bits
        n //= 2
    return bits
''', [("bits = str(n % 2) + bits", "bits = bits + str(n % 2)"), ('return "0"', 'return ""'),
      ("if n < 0:", "if n < -1:")]),

    ("est_anagramme", "test", '''
def est_anagramme(a, b):
    """Renvoie True si a et b contiennent exactement les mêmes lettres, sans tenir compte de la casse
    ni des espaces."""
    def nettoyer(texte):
        return sorted(texte.replace(" ", "").lower())
    return nettoyer(a) == nettoyer(b)
''', [(".lower()", ""), ('.replace(" ", "")', ""), ("sorted(", "set(")]),

    ("supprimer_doublons", "test", '''
def supprimer_doublons(lst):
    """Supprime les doublons d'une liste en conservant l'ordre de première apparition."""
    vus = set()
    resultat = []
    for x in lst:
        if x not in vus:
            vus.add(x)
            resultat.append(x)
    return resultat
''', [("if x not in vus:", "if x in vus:"), ("vus.add(x)\n            ", ""), ("return resultat", "return sorted(vus)")]),

    ("aplatir", "test", '''
def aplatir(liste):
    """Aplatit une liste de listes imbriquées, à n'importe quelle profondeur, en une seule liste."""
    resultat = []
    for element in liste:
        if isinstance(element, list):
            resultat.extend(aplatir(element))
        else:
            resultat.append(element)
    return resultat
''', [("resultat.extend(aplatir(element))", "resultat.extend(element)"),
      ("isinstance(element, list)", "isinstance(element, tuple)"),
      ("resultat.extend(aplatir(element))", "resultat.append(aplatir(element))")]),

    ("rotation_liste", "test", '''
def rotation_liste(lst, k):
    """Fait pivoter la liste de k positions vers la droite (k négatif : vers la gauche) et renvoie une
    nouvelle liste. k peut dépasser la longueur de la liste."""
    if not lst:
        return []
    k = k % len(lst)
    return lst[-k:] + lst[:-k] if k else list(lst)
''', [("k = k % len(lst)", "k = k"), ("lst[-k:] + lst[:-k]", "lst[:-k] + lst[-k:]"), ("if not lst:", "if lst is None:")]),

    ("jours_dans_mois", "test", '''
def jours_dans_mois(mois, annee):
    """Nombre de jours du mois (1 à 12) de l'année donnée. Lève ValueError si le mois n'est pas compris
    entre 1 et 12."""
    if not 1 <= mois <= 12:
        raise ValueError("mois invalide")
    if mois == 2:
        bissextile = annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0)
        return 29 if bissextile else 28
    if mois in (4, 6, 9, 11):
        return 30
    return 31
''', [("1 <= mois <= 12", "1 <= mois < 12"), ("(4, 6, 9, 11)", "(4, 6, 9)"),
      ("annee % 400 == 0", "annee % 100 == 0")]),

    ("note_en_lettre", "test", '''
def note_en_lettre(note):
    """Convertit une note sur 100 en lettre : A (90 et plus), B (80 et plus), C (70 et plus), D (60 et plus),
    F sinon. Lève ValueError si la note n'est pas comprise entre 0 et 100."""
    if note < 0 or note > 100:
        raise ValueError("note hors limites")
    if note >= 90:
        return "A"
    if note >= 80:
        return "B"
    if note >= 70:
        return "C"
    if note >= 60:
        return "D"
    return "F"
''', [("note >= 90", "note > 90"), ("note > 100", "note >= 100"), ("note >= 70", "note >= 75")]),

    ("mediane", "test", '''
def mediane(lst):
    """Médiane d'une liste de nombres (moyenne des deux valeurs centrales si la longueur est paire).
    Lève ValueError si la liste est vide."""
    if not lst:
        raise ValueError("liste vide")
    tri = sorted(lst)
    milieu = len(tri) // 2
    if len(tri) % 2 == 1:
        return tri[milieu]
    return (tri[milieu - 1] + tri[milieu]) / 2
''', [("tri = sorted(lst)", "tri = list(lst)"), ("tri[milieu - 1] + tri[milieu]", "tri[milieu] + tri[milieu]"),
      ("len(tri) % 2 == 1", "len(tri) % 2 == 0")]),

    ("est_palindrome_phrase", "test", '''
def est_palindrome_phrase(texte):
    """Renvoie True si le texte est un palindrome, en ignorant la casse et tous les caractères qui ne sont
    ni des lettres ni des chiffres."""
    nettoye = [c.lower() for c in texte if c.isalnum()]
    return nettoye == nettoye[::-1]
''', [("c.lower()", "c"), ("if c.isalnum()", "if c != ' '"), ("nettoye == nettoye[::-1]", "True")]),

    ("valider_mot_de_passe", "test", '''
def valider_mot_de_passe(mdp):
    """Un mot de passe est valide s'il contient au moins 8 caractères, une majuscule, une minuscule
    et un chiffre."""
    return (
        len(mdp) >= 8
        and any(c.isupper() for c in mdp)
        and any(c.islower() for c in mdp)
        and any(c.isdigit() for c in mdp)
    )
''', [("len(mdp) >= 8", "len(mdp) > 8"), ("c.isupper()", "c.isalpha()"), ("any(c.isdigit() for c in mdp)", "True")]),

    ("chiffre_cesar", "test", '''
def chiffre_cesar(texte, decalage):
    """Décale chaque lettre de l'alphabet latin (a-z, A-Z) de `decalage` positions, en conservant la casse.
    Les autres caractères restent inchangés."""
    resultat = []
    for c in texte:
        if "a" <= c <= "z":
            resultat.append(chr((ord(c) - ord("a") + decalage) % 26 + ord("a")))
        elif "A" <= c <= "Z":
            resultat.append(chr((ord(c) - ord("A") + decalage) % 26 + ord("A")))
        else:
            resultat.append(c)
    return "".join(resultat)
''', [('% 26 + ord("a")', '% 25 + ord("a")'), ('elif "A" <= c <= "Z":', "elif False:"),
      ("resultat.append(c)", 'resultat.append("_")')]),

    ("remise", "test", '''
def remise(prix, pourcentage):
    """Prix après remise, arrondi à 2 décimales. Lève ValueError si le prix est négatif ou si le
    pourcentage n'est pas compris entre 0 et 100."""
    if prix < 0 or not 0 <= pourcentage <= 100:
        raise ValueError("paramètres invalides")
    return round(prix * (1 - pourcentage / 100), 2)
''', [("prix < 0", "prix <= 0"), ("<= 100", "< 100"), ("1 - pourcentage / 100", "1 + pourcentage / 100")]),

    ("deuxieme_maximum", "test", '''
def deuxieme_maximum(lst):
    """Renvoie la deuxième plus grande valeur distincte de la liste. Lève ValueError s'il y a moins de
    deux valeurs distinctes."""
    valeurs = sorted(set(lst), reverse=True)
    if len(valeurs) < 2:
        raise ValueError("pas assez de valeurs distinctes")
    return valeurs[1]
''', [("set(lst)", "lst"), ("reverse=True", "reverse=False"), ("len(valeurs) < 2", "len(valeurs) < 1")]),

    ("grouper_par_longueur", "test", '''
def grouper_par_longueur(mots):
    """Regroupe les mots par longueur. Renvoie un dictionnaire {longueur: [mots]} où les mots gardent
    leur ordre d'origine."""
    groupes = {}
    for mot in mots:
        groupes.setdefault(len(mot), []).append(mot)
    return groupes
''', [("len(mot), []", "len(mot) + 1, []"), ("groupes.setdefault(len(mot), []).append(mot)", "groupes[len(mot)] = [mot]"),
      ("for mot in mots:", "for mot in sorted(mots):")]),

    ("recherche_binaire", "test", '''
def recherche_binaire(lst, cible):
    """Cherche cible dans la liste triée par ordre croissant. Renvoie son indice, ou -1 si elle est absente."""
    bas, haut = 0, len(lst) - 1
    while bas <= haut:
        milieu = (bas + haut) // 2
        if lst[milieu] == cible:
            return milieu
        if lst[milieu] < cible:
            bas = milieu + 1
        else:
            haut = milieu - 1
    return -1
''', [("while bas <= haut:", "while bas < haut:"), ("haut = milieu - 1", "haut = milieu - 2"), ("return -1", "return 0")]),

    ("CompteBancaire", "test", '''
class CompteBancaire:
    """Compte bancaire simple. Le solde ne peut jamais devenir négatif."""

    def __init__(self, solde=0):
        if solde < 0:
            raise ValueError("solde initial négatif")
        self.solde = solde

    def deposer(self, montant):
        if montant <= 0:
            raise ValueError("montant invalide")
        self.solde += montant

    def retirer(self, montant):
        if montant <= 0 or montant > self.solde:
            raise ValueError("montant invalide")
        self.solde -= montant
''', [("montant > self.solde", "montant >= self.solde"), ("self.solde += montant", "self.solde = montant"),
      ("if montant <= 0:", "if montant < 0:")]),

    ("inverser_mots", "test", '''
def inverser_mots(phrase):
    """Inverse l'ordre des mots d'une phrase. Les mots sont séparés par des espaces ; le résultat les
    sépare par un seul espace."""
    return " ".join(reversed(phrase.split()))
''', [("reversed(phrase.split())", "phrase.split()"), ("phrase.split()", "phrase.split(' ')"),
      ('" ".join(', '"".join(')]),
]


def _build(spec) -> dict:
    name, split, code, replacements = spec
    code = textwrap.dedent(code).strip("\n")
    mutants = []
    for old, new in replacements:
        if old not in code:
            raise ValueError(f"{name} : le texte à remplacer est absent : {old!r}")
        mutants.append(code.replace(old, new, 1))
    return {"name": name, "split": split, "code": code, "mutants": mutants, "reference_tests": REFERENCE_TESTS[name]}


V2_PROBLEMS = [_build(spec) for spec in _SPECS]


def problems_for(split: str) -> list[dict]:
    """"dev" (réglage), "test" (mesure finale, une seule fois) ou "all"."""
    if split not in ("dev", "test", "all"):
        raise ValueError(f"split inconnu : {split!r} (attendu : dev, test ou all)")
    return [p for p in V2_PROBLEMS if split == "all" or p["split"] == split]


def trusted_runner(tests_code: str, target_code: str) -> RunResult:
    """Lance des tests DANS ce processus (rapide, sans isolation).

    À utiliser uniquement pour des tests écrits à la main et de confiance (tests de référence, tests unitaires).
    Jamais pour des tests produits par un modèle : ceux-là passent par run_pytest (sous-processus avec délai).
    """
    namespace: dict = {"__name__": "trusted_tests"}
    try:
        exec(compile(tests_code + "\n\n" + target_code + "\n", "<tests>", "exec"), namespace)
        tests = [(name, fn) for name, fn in namespace.items() if name.startswith("test_") and callable(fn)]
        for _, fn in tests:
            fn()
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as error:  # pytest.fail / pytest.raises lèvent une exception qui n'hérite pas de Exception
        return RunResult(passed=False, output=f"{type(error).__name__}: {error}")
    return RunResult(passed=bool(tests), output="")


def verify_eval_set(runner: Callable[[str, str], RunResult] = trusted_runner) -> list[str]:
    """Renvoie la liste des défauts du jeu (liste vide = jeu valide)."""
    issues = []
    names = [p["name"] for p in V2_PROBLEMS]
    if len(set(names)) != len(names):
        issues.append("noms en double")
    for problem in V2_PROBLEMS:
        name = problem["name"]
        try:
            tree = ast.parse(problem["code"])
        except SyntaxError as error:
            issues.append(f"{name} : le code correct est invalide ({error})")
            continue
        if not ast.get_docstring(tree.body[0]):
            issues.append(f"{name} : pas de docstring")
        if len(set(problem["mutants"])) != len(problem["mutants"]) or problem["code"] in problem["mutants"]:
            issues.append(f"{name} : mutants en double ou identiques au code correct")
        if not 2 <= len(problem["mutants"]) <= 3:
            issues.append(f"{name} : il faut 2 ou 3 mutants")
        if not runner(problem["reference_tests"], problem["code"]).passed:
            issues.append(f"{name} : les tests de référence échouent sur le code correct")
        for number, mutant in enumerate(problem["mutants"], start=1):
            try:
                ast.parse(mutant)
            except SyntaxError:
                issues.append(f"{name} : mutant {number} invalide")
                continue
            if runner(problem["reference_tests"], mutant).passed:
                issues.append(f"{name} : mutant {number} non détecté (bug équivalent ou test de référence trop faible)")
    return issues


if __name__ == "__main__":
    problems = verify_eval_set()
    print(f"{len(V2_PROBLEMS)} problèmes, {sum(len(p['mutants']) for p in V2_PROBLEMS)} mutants")
    print("Jeu valide ✅" if not problems else "\n".join(problems))
