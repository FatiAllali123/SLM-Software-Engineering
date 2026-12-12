"""Statistiques simples pour ne pas sur-interpréter de petits échantillons."""
from math import comb, sqrt


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalle de confiance à 95 % d'une proportion (méthode de Wilson), en pourcentage."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denominateur = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominateur
    marge = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominateur
    return (round(100 * max(0.0, centre - marge), 1), round(100 * min(1.0, centre + marge), 1))


def sign_test(wins_a: int, wins_b: int) -> float:
    """p-valeur exacte (bilatérale) du test des signes : A et B gagnent-ils aussi souvent l'un que l'autre ?

    Les égalités sont ignorées. Une p-valeur grande (> 0,05) veut dire : différence non démontrée.
    """
    n = wins_a + wins_b
    if n == 0:
        return 1.0
    k = min(wins_a, wins_b)
    return round(min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n), 4)
