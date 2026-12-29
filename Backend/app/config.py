"""Configuration centrale du backend.

Toutes les valeurs modifiables (limites, outils autorisés...) sont ICI.
Pour changer une limite, on modifie seulement ce fichier.
Les valeurs par défaut viennent de docs/api_contract.md (section 8).
"""
import os
from dataclasses import dataclass, field

API_VERSION = "1.0"


@dataclass(frozen=True)
class Settings:
    # Limites (à confirmer avec D)
    max_code_bytes: int = 50 * 1024      # 50 Ko de code reçu au maximum
    max_exec_seconds: int = 10           # temps maximal d'exécution (et valeur par défaut)
    max_memory_mb: int = 256             # mémoire maximale du bac à sable
    max_output_chars: int = 10_000       # sortie d'exécution tronquée à ce nombre

    # Valeurs acceptées
    supported_languages: tuple = ("python",)
    allowed_tools: tuple = (
        "analyze_code",
        "generate_tests",
        "review_code",
        "execute_code",
    )

    # Choix du modèle : "stub" (faux modèle) ou "real" (vrai modèle)
    llm_backend: str = "stub"

    # Filtre de secrets (Backend/app/secret_filter/)
    entropy_min_length: int = 20        # longueur minimale d'une chaîne examinée par l'entropie
    entropy_threshold: float = 4.0      # bits par caractère à partir desquels une chaîne est "suspecte"
    max_decode_depth: int = 2           # niveaux d'encodage décodés (ex. Base64 d'un texte URL-encodé)

    # Bac à sable d'exécution (Backend/app/sandbox.py)
    # "docker" = vrai conteneur isolé ; "fake" = n'exécute RIEN (réponse fictive).
    # Aucun mode ne lance le code directement sur l'ordinateur.
    sandbox_mode: str = "docker"
    sandbox_image: str = "slm-sandbox:3"        # image construite avec Backend/sandbox_image/Dockerfile
    docker_binary: str = "docker"
    sandbox_cpus: float = 0.5                   # part de processeur
    sandbox_pids_limit: int = 64                # nombre maximal de processus (contre les bombes fork)
    sandbox_tmpfs_mb: int = 16                  # taille du seul dossier inscriptible (/tmp)
    sandbox_startup_grace_s: float = 3.0        # délai ajouté pour le démarrage du conteneur
    sandbox_max_output_bytes: int = 1_000_000   # au-delà, le conteneur est arrêté

    # Où chercher le code de B et de D (adaptateurs).
    # Si B ou D changent le nom de leur fichier, on change seulement ces deux lignes.
    llm_module: str = "models.factory"      # doit contenir get_llm_client()
    pipeline_module: str = "agents.pipeline"   # doit contenir run_pipeline()

    # Fichier du journal d'audit (SQLite)
    audit_db_path: str = "Backend/data/audit.db"

    # Contrôle d'accès (Backend/app/access.py)
    # Clé d'API attendue dans l'en-tête X-API-Key. Vide = pas d'authentification (développement local).
    # repr=False : la clé n'apparaît jamais si l'objet est affiché ou journalisé.
    api_key: str = field(default="", repr=False)
    rate_limit_per_minute: int = 60     # requêtes par minute et par client ; 0 = pas de limite
    approval_ttl_minutes: int = 15      # une validation non décidée expire après ce délai ; 0 = pas d'expiration

    # Réparation des tests générés (Backend/app/sandbox_runner.py) : nombre de corrections demandées au modèle
    # quand les tests générés échouent dans le bac à sable. 0 = désactivé (aucune exécution pendant l'appel).
    # Ignoré si le bac à sable est en mode "fake" : un faux « tests réussis » serait trompeur.
    test_repair_rounds: int = 0


def _int_env(name: str, default: int) -> int:
    """Entier lu dans l'environnement ; une valeur absente ou invalide donne la valeur par défaut."""
    try:
        return max(0, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def get_settings() -> Settings:
    """Construit les réglages en lisant les variables d'environnement."""
    return Settings(
        llm_backend=os.getenv("LLM_BACKEND", "stub"),
        llm_module=os.getenv("LLM_MODULE", "models.factory"),
        pipeline_module=os.getenv("PIPELINE_MODULE", "agents.pipeline"),
        audit_db_path=os.getenv("AUDIT_DB_PATH", "Backend/data/audit.db"),
        test_repair_rounds=min(_int_env("TEST_REPAIR_ROUNDS", 0), 3),
        sandbox_mode=os.getenv("SANDBOX_MODE", "docker"),
        sandbox_image=os.getenv("SANDBOX_IMAGE", "slm-sandbox:3"),
        docker_binary=os.getenv("DOCKER_BINARY", "docker"),
        api_key=os.getenv("API_KEY", ""),
        rate_limit_per_minute=_int_env("RATE_LIMIT_PER_MINUTE", 60),
        approval_ttl_minutes=_int_env("APPROVAL_TTL_MINUTES", 15),
    )
