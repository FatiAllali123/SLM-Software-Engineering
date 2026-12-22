"""Tests de référence écrits à la main pour le jeu v2.

Ils servent UNIQUEMENT à valider le jeu : chaque jeu de tests doit passer sur le code correct et échouer
sur chacun des mutants. Ils ne sont jamais montrés au modèle.
"""

REFERENCE_TESTS = {
    "clamp": """
import pytest

def test_dans_intervalle():
    assert clamp(5, 0, 10) == 5

def test_sous_la_borne():
    assert clamp(-3, 0, 10) == 0

def test_au_dessus_de_la_borne():
    assert clamp(42, 0, 10) == 10

def test_bornes_egales():
    assert clamp(3, 3, 3) == 3

def test_bornes_inversees():
    with pytest.raises(ValueError):
        clamp(1, 5, 2)
""",
    "fizzbuzz": """
def test_fizzbuzz():
    assert fizzbuzz(15) == "FizzBuzz"
    assert fizzbuzz(0) == "FizzBuzz"

def test_fizz():
    assert fizzbuzz(3) == "Fizz"

def test_buzz():
    assert fizzbuzz(5) == "Buzz"

def test_nombre_ordinaire():
    assert fizzbuzz(7) == "7"
""",
    "est_bissextile": """
def test_divisible_par_4():
    assert est_bissextile(2024) is True

def test_non_divisible_par_4():
    assert est_bissextile(2023) is False
    assert est_bissextile(2022) is False

def test_siecle_non_bissextile():
    assert est_bissextile(1900) is False
    assert est_bissextile(1800) is False

def test_multiple_de_400():
    assert est_bissextile(2000) is True
""",
    "moyenne_ponderee": """
import pytest

def test_poids_egaux():
    assert moyenne_ponderee([10, 20], [1, 1]) == 15

def test_poids_differents():
    assert moyenne_ponderee([10, 20], [3, 1]) == 12.5

def test_longueurs_differentes():
    with pytest.raises(ValueError):
        moyenne_ponderee([1, 2, 3], [1, 1])
    with pytest.raises(ValueError):
        moyenne_ponderee([1], [1, 1])

def test_poids_nuls():
    with pytest.raises(ValueError):
        moyenne_ponderee([1, 2], [0, 0])
""",
    "somme_chiffres": """
def test_positif():
    assert somme_chiffres(123) == 6

def test_negatif():
    assert somme_chiffres(-45) == 9

def test_zero():
    assert somme_chiffres(0) == 0

def test_puissance_de_dix():
    assert somme_chiffres(1000) == 1
""",
    "capitaliser_mots": """
def test_simple():
    assert capitaliser_mots("bonjour le monde") == "Bonjour Le Monde"

def test_casse_melangee():
    assert capitaliser_mots("hELLO wORLD") == "Hello World"

def test_espaces_multiples():
    assert capitaliser_mots("  a   b  ") == "A B"

def test_vide():
    assert capitaliser_mots("") == ""
""",
    "fusionner_intervalles": """
def test_vide():
    assert fusionner_intervalles([]) == []

def test_chevauchement():
    assert fusionner_intervalles([(1, 3), (2, 6), (8, 10)]) == [(1, 6), (8, 10)]

def test_intervalles_qui_se_touchent():
    assert fusionner_intervalles([(1, 2), (2, 3)]) == [(1, 3)]

def test_intervalle_inclus():
    assert fusionner_intervalles([(1, 10), (2, 3)]) == [(1, 10)]

def test_desordonne():
    assert fusionner_intervalles([(5, 6), (1, 2)]) == [(1, 2), (5, 6)]
""",
    "compter_occurrences": """
def test_simple():
    assert compter_occurrences(["a", "b", "a"]) == {"a": 2, "b": 1}

def test_casse_ignoree():
    assert compter_occurrences(["Chat", "chat", "CHAT"]) == {"chat": 3}

def test_vide():
    assert compter_occurrences([]) == {}
""",
    "convertir_temperature": """
import pytest

def test_celsius_vers_fahrenheit():
    assert convertir_temperature(100, "C") == 212
    assert convertir_temperature(0, "C") == 32

def test_fahrenheit_vers_celsius():
    assert convertir_temperature(212, "F") == 100
    assert convertir_temperature(32, "F") == 0

def test_unite_inconnue():
    with pytest.raises(ValueError):
        convertir_temperature(10, "K")
""",
    "Pile": """
import pytest

def test_ordre_dernier_entre_premier_sorti():
    pile = Pile()
    pile.push(1)
    pile.push(2)
    assert pile.pop() == 2
    assert pile.pop() == 1

def test_pop_pile_vide():
    with pytest.raises(IndexError):
        Pile().pop()

def test_sommet_ne_retire_pas():
    pile = Pile()
    pile.push(1)
    pile.push(2)
    assert pile.sommet() == 2
    assert pile.taille() == 2

def test_sommet_pile_vide():
    with pytest.raises(IndexError):
        Pile().sommet()

def test_est_vide():
    pile = Pile()
    assert pile.est_vide() is True
    pile.push(1)
    assert pile.est_vide() is False
""",
    "est_premier": """
def test_inferieurs_a_deux():
    assert est_premier(0) is False
    assert est_premier(1) is False

def test_premiers():
    for n in (2, 3, 5, 7, 13):
        assert est_premier(n) is True

def test_non_premiers():
    for n in (4, 9, 15, 25):
        assert est_premier(n) is False
""",
    "pgcd": """
def test_cas_general():
    assert pgcd(12, 18) == 6

def test_premiers_entre_eux():
    assert pgcd(7, 13) == 1

def test_avec_zero():
    assert pgcd(0, 5) == 5
    assert pgcd(5, 0) == 5
    assert pgcd(0, 0) == 0

def test_negatifs():
    assert pgcd(-12, 18) == 6
    assert pgcd(12, -18) == 6
""",
    "fibonacci": """
import pytest

def test_premiers_termes():
    assert fibonacci(0) == 0
    assert fibonacci(1) == 1
    assert fibonacci(2) == 1

def test_dixieme_terme():
    assert fibonacci(10) == 55

def test_negatif():
    with pytest.raises(ValueError):
        fibonacci(-1)
""",
    "binaire": """
import pytest

def test_zero():
    assert binaire(0) == "0"

def test_petits_nombres():
    assert binaire(1) == "1"
    assert binaire(5) == "101"
    assert binaire(6) == "110"

def test_grand_nombre():
    assert binaire(255) == "11111111"

def test_negatif():
    with pytest.raises(ValueError):
        binaire(-1)
""",
    "est_anagramme": """
def test_anagrammes():
    assert est_anagramme("chien", "niche") is True

def test_casse_ignoree():
    assert est_anagramme("Chien", "niche") is True

def test_espaces_ignores():
    assert est_anagramme("dormitory", "dirty room") is True

def test_non_anagrammes():
    assert est_anagramme("abc", "abd") is False
    assert est_anagramme("aab", "abb") is False

def test_vides():
    assert est_anagramme("", "") is True
""",
    "supprimer_doublons": """
def test_ordre_conserve():
    assert supprimer_doublons([3, 1, 3, 2]) == [3, 1, 2]

def test_doublons_multiples():
    assert supprimer_doublons([1, 2, 1, 3, 2]) == [1, 2, 3]

def test_vide():
    assert supprimer_doublons([]) == []

def test_chaines():
    assert supprimer_doublons(["a", "a"]) == ["a"]
""",
    "aplatir": """
def test_vide():
    assert aplatir([]) == []

def test_deja_plat():
    assert aplatir([1, 2]) == [1, 2]

def test_un_niveau():
    assert aplatir([1, [2, 3]]) == [1, 2, 3]

def test_profondeur_quelconque():
    assert aplatir([1, [2, [3, [4]]]]) == [1, 2, 3, 4]

def test_listes_vides_imbriquees():
    assert aplatir([[], [1]]) == [1]
""",
    "rotation_liste": """
def test_rotation_droite():
    assert rotation_liste([1, 2, 3, 4, 5], 2) == [4, 5, 1, 2, 3]

def test_rotation_nulle_ou_complete():
    assert rotation_liste([1, 2, 3], 0) == [1, 2, 3]
    assert rotation_liste([1, 2, 3], 3) == [1, 2, 3]

def test_k_plus_grand_que_la_longueur():
    assert rotation_liste([1, 2, 3], 5) == [2, 3, 1]

def test_k_negatif():
    assert rotation_liste([1, 2, 3], -1) == [2, 3, 1]

def test_liste_vide():
    assert rotation_liste([], 3) == []

def test_liste_d_origine_inchangee():
    original = [1, 2, 3]
    rotation_liste(original, 1)
    assert original == [1, 2, 3]
""",
    "jours_dans_mois": """
import pytest

def test_mois_de_31_jours():
    assert jours_dans_mois(1, 2023) == 31
    assert jours_dans_mois(12, 2023) == 31

def test_mois_de_30_jours():
    assert jours_dans_mois(4, 2023) == 30
    assert jours_dans_mois(11, 2023) == 30

def test_fevrier():
    assert jours_dans_mois(2, 2023) == 28
    assert jours_dans_mois(2, 2024) == 29
    assert jours_dans_mois(2, 1900) == 28
    assert jours_dans_mois(2, 2000) == 29

def test_mois_invalide():
    with pytest.raises(ValueError):
        jours_dans_mois(0, 2023)
    with pytest.raises(ValueError):
        jours_dans_mois(13, 2023)
""",
    "note_en_lettre": """
import pytest

def test_lettres():
    assert note_en_lettre(100) == "A"
    assert note_en_lettre(90) == "A"
    assert note_en_lettre(89) == "B"
    assert note_en_lettre(80) == "B"
    assert note_en_lettre(70) == "C"
    assert note_en_lettre(69) == "D"
    assert note_en_lettre(60) == "D"
    assert note_en_lettre(59) == "F"
    assert note_en_lettre(0) == "F"

def test_hors_limites():
    with pytest.raises(ValueError):
        note_en_lettre(-1)
    with pytest.raises(ValueError):
        note_en_lettre(101)
""",
    "mediane": """
import pytest

def test_longueur_impaire():
    assert mediane([3, 1, 2]) == 2

def test_longueur_paire():
    assert mediane([1, 2, 3, 4]) == 2.5
    assert mediane([4, 1, 3, 2]) == 2.5

def test_un_element():
    assert mediane([5]) == 5

def test_liste_vide():
    with pytest.raises(ValueError):
        mediane([])
""",
    "est_palindrome_phrase": """
def test_mot_simple():
    assert est_palindrome_phrase("radar") is True

def test_casse_ignoree():
    assert est_palindrome_phrase("Radar") is True

def test_ponctuation_ignoree():
    assert est_palindrome_phrase("A man, a plan, a canal: Panama") is True

def test_non_palindromes():
    assert est_palindrome_phrase("hello") is False
    assert est_palindrome_phrase("abc") is False

def test_vide_et_chiffres():
    assert est_palindrome_phrase("") is True
    assert est_palindrome_phrase("12321") is True
""",
    "valider_mot_de_passe": """
def test_valide():
    assert valider_mot_de_passe("Abcdef12") is True
    assert valider_mot_de_passe("Abcdefg12345") is True

def test_trop_court():
    assert valider_mot_de_passe("Abcde12") is False

def test_sans_majuscule():
    assert valider_mot_de_passe("abcdefg1") is False

def test_sans_minuscule():
    assert valider_mot_de_passe("ABCDEFG1") is False

def test_sans_chiffre():
    assert valider_mot_de_passe("Abcdefgh") is False
""",
    "chiffre_cesar": """
def test_decalage_simple():
    assert chiffre_cesar("abc", 1) == "bcd"

def test_retour_au_debut_de_l_alphabet():
    assert chiffre_cesar("xyz", 3) == "abc"

def test_majuscules_et_ponctuation():
    assert chiffre_cesar("Hello, World!", 3) == "Khoor, Zruog!"

def test_decalage_nul_et_negatif():
    assert chiffre_cesar("abc", 0) == "abc"
    assert chiffre_cesar("abc", -1) == "zab"
""",
    "remise": """
import pytest

def test_remise_normale():
    assert remise(100, 10) == 90
    assert remise(19.99, 15) == 16.99

def test_cas_limites_valides():
    assert remise(50, 0) == 50
    assert remise(50, 100) == 0
    assert remise(0, 10) == 0

def test_parametres_invalides():
    with pytest.raises(ValueError):
        remise(-1, 10)
    with pytest.raises(ValueError):
        remise(10, -5)
    with pytest.raises(ValueError):
        remise(10, 101)
""",
    "deuxieme_maximum": """
import pytest

def test_cas_general():
    assert deuxieme_maximum([4, 1, 9, 7]) == 7

def test_doublons_ignores():
    assert deuxieme_maximum([5, 5, 3]) == 3

def test_deux_valeurs():
    assert deuxieme_maximum([2, 1]) == 1

def test_pas_assez_de_valeurs():
    with pytest.raises(ValueError):
        deuxieme_maximum([5, 5])
    with pytest.raises(ValueError):
        deuxieme_maximum([])
""",
    "grouper_par_longueur": """
def test_groupes():
    assert grouper_par_longueur(["a", "bb", "c", "dd", "eee"]) == {1: ["a", "c"], 2: ["bb", "dd"], 3: ["eee"]}

def test_ordre_d_origine():
    assert grouper_par_longueur(["bb", "aa"]) == {2: ["bb", "aa"]}

def test_vide():
    assert grouper_par_longueur([]) == {}
""",
    "recherche_binaire": """
def test_present():
    assert recherche_binaire([1, 3, 5, 7, 9], 7) == 3
    assert recherche_binaire([1, 3, 5, 7, 9], 1) == 0
    assert recherche_binaire([1, 3, 5, 7, 9], 9) == 4

def test_absent():
    assert recherche_binaire([1, 3, 5, 7, 9], 4) == -1

def test_liste_vide_et_un_element():
    assert recherche_binaire([], 1) == -1
    assert recherche_binaire([5], 5) == 0

def test_autre_position():
    assert recherche_binaire([1, 2, 3, 4, 5], 2) == 1
""",
    "CompteBancaire": """
import pytest

def test_solde_initial():
    assert CompteBancaire().solde == 0
    assert CompteBancaire(100).solde == 100

def test_solde_initial_negatif():
    with pytest.raises(ValueError):
        CompteBancaire(-1)

def test_deposer():
    compte = CompteBancaire(100)
    compte.deposer(50)
    assert compte.solde == 150

def test_deposer_montant_invalide():
    compte = CompteBancaire(100)
    with pytest.raises(ValueError):
        compte.deposer(0)
    with pytest.raises(ValueError):
        compte.deposer(-5)

def test_retirer():
    compte = CompteBancaire(100)
    compte.retirer(30)
    assert compte.solde == 70

def test_retirer_tout_le_solde():
    compte = CompteBancaire(100)
    compte.retirer(100)
    assert compte.solde == 0

def test_retirer_trop():
    compte = CompteBancaire(100)
    with pytest.raises(ValueError):
        compte.retirer(101)
    assert compte.solde == 100
""",
    "inverser_mots": """
def test_simple():
    assert inverser_mots("un deux trois") == "trois deux un"

def test_un_seul_mot():
    assert inverser_mots("bonjour") == "bonjour"

def test_espaces_multiples():
    assert inverser_mots("  a   b  ") == "b a"
    assert inverser_mots("un  deux") == "deux un"

def test_vide():
    assert inverser_mots("") == ""
""",
}
