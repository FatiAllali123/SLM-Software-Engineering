
# Création et sélection des backends LLM.

import os


# Seuils initiaux de sélection automatique (en Go).
# À ajuster après les tests sur différentes configurations GPU.
AUTO_BF16_MIN_VRAM_GB = 6.0
AUTO_NF4_MIN_VRAM_GB = 4.0


def get_llm_client(backend_type=None, **backend_kwargs):
    """
    Crée le client LLM selon le backend choisi.

    Backends disponibles :
        - stub
        - qwen_base
        - qwen_nf4
        - qwen_lora
        - qwen_run1
        - auto

    En mode auto :
        - GPU avec VRAM suffisante : Qwen + Run1 en BF16.
        - GPU avec VRAM limitée : Qwen + Run1 en NF4.
        - Sans GPU : Qwen + Run1 en FP32 sur CPU.
    """

    # 1. Lire la variable d'environnement.
    if backend_type is None:
        backend_type = os.getenv("LLM_BACKEND", "stub")

    backend_type = backend_type.strip().lower()

    # 2. Backend Stub.
    if backend_type == "stub":

        from .llm_client import StubLLMClient

        if backend_kwargs:
            raise ValueError(
                "Le backend stub n'accepte pas de paramètres supplémentaires."
            )

        return StubLLMClient()

    # 3. Backends explicites.
    if backend_type == "qwen_base":

        from llm.backends.qwen_base import QwenBaseBackend
        from .llm_client import RealLLMClient

        backend = QwenBaseBackend(**backend_kwargs)

    elif backend_type == "qwen_nf4":

        from llm.backends.qwen_nf4 import QwenNF4Backend
        from .llm_client import RealLLMClient

        backend = QwenNF4Backend(**backend_kwargs)

    elif backend_type == "qwen_lora":

        from llm.backends.qwen_lora import QwenLoRABackend
        from .llm_client import RealLLMClient

        backend = QwenLoRABackend(**backend_kwargs)

    elif backend_type == "qwen_run1":

        from llm.backends.qwen_run1 import QwenRun1Backend
        from .llm_client import RealLLMClient

        backend = QwenRun1Backend(**backend_kwargs)

    # 4. Sélection automatique.
    elif backend_type == "auto":

        import torch

        from .llm_client import RealLLMClient

        if torch.cuda.is_available():

            # Mesurer la mémoire GPU réellement disponible.
            free_vram, total_vram = torch.cuda.mem_get_info()

            free_vram_gb = free_vram / (1024 ** 3)
            total_vram_gb = total_vram / (1024 ** 3)

            print("\n========== SÉLECTION AUTOMATIQUE ==========")
            print("GPU CUDA détecté.")
            print(f"VRAM disponible : {free_vram_gb:.2f} Go")
            print(f"VRAM totale : {total_vram_gb:.2f} Go")

            # Cas 1 : suffisamment de VRAM et support BF16.
            if (
                free_vram_gb >= AUTO_BF16_MIN_VRAM_GB
                and torch.cuda.is_bf16_supported()
            ):

                print("Sélection : Qwen Run1 BF16.")

                from llm.backends.qwen_run1 import QwenRun1Backend

                backend = QwenRun1Backend(**backend_kwargs)

            # Cas 2 : VRAM limitée, ou BF16 non supporté.
            elif free_vram_gb >= AUTO_NF4_MIN_VRAM_GB:

                print("Sélection : Qwen Run1 en NF4 + LoRA.")

                from llm.backends.qwen_lora import QwenLoRABackend

                # Préparer les paramètres du backend NF4.
                lora_kwargs = dict(backend_kwargs)

                # Chemin par défaut de l'adaptateur Run1.
                from pathlib import Path

                project_root = Path(__file__).resolve().parents[1]

                adapter_path = (
                    project_root / "finetuning" / "adapters"
                )

                adapters = lora_kwargs.pop(
                    "adapters",
                    {"run1": str(adapter_path)}
                )

                # L'auto sélectionne toujours Run1.
                lora_kwargs.pop("active", None)

                precision = lora_kwargs.pop(
                    "precision",
                    "bf16" if torch.cuda.is_bf16_supported() else "fp16"
                )

                backend = QwenLoRABackend(
                    adapters=adapters,
                    active="run1",
                    precision=precision,
                    **lora_kwargs
                )

            # Cas 3 : VRAM insuffisante même pour le mode NF4.
            else:

                raise RuntimeError(
                    f"VRAM insuffisante : {free_vram_gb:.2f} Go disponibles. "
                    "Minimum requis pour le mode NF4 : "
                    f"{AUTO_NF4_MIN_VRAM_GB:.2f} Go."
                )

        # Cas 4 : aucun GPU disponible.
        else:

            print(
                "\nAucun GPU CUDA détecté. "
                "Utilisation de Qwen Run1 sur CPU en FP32."
            )

            from llm.backends.qwen_run1 import QwenRun1Backend

            # Le backend détecte automatiquement le CPU
            # et charge Qwen + Run1 en FP32.
            backend = QwenRun1Backend(**backend_kwargs)

        return RealLLMClient(backend)

    else:

        raise ValueError(
            f"Backend inconnu : {backend_type}. "
            "Choix disponibles : stub, qwen_base, "
            "qwen_nf4, qwen_run1, qwen_lora, auto."
        )

    return RealLLMClient(backend)
