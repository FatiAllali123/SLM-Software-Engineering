
# Création et sélection des backends LLM.

import os


# Seuils initiaux de sélection automatique (en Go).
AUTO_BF16_MIN_VRAM_GB = 6.0
AUTO_NF4_MIN_VRAM_GB = 4.0


def _is_cuda_oom(error):
    """
    Détermine si une exception correspond à un manque
    de mémoire GPU CUDA.
    """
    import torch

    if isinstance(error, torch.cuda.OutOfMemoryError):
        return True

    message = str(error).lower()

    oom_indicators = (
        "cuda out of memory",
        "cuda error: out of memory",
        "cublas_status_alloc_failed",
        "cuda_error_out_of_memory",
    )

    return any(
        indicator in message
        for indicator in oom_indicators
    )


def _clear_cuda_memory():
    """
    Libère autant que possible la mémoire CUDA après un OOM.
    """
    import gc
    import torch

    gc.collect()

    if torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
        except RuntimeError:
            pass


def _load_run1_on_cpu(backend_kwargs):
    """
    Charge explicitement Qwen Run1 sur CPU en FP32.

    Retire les paramètres spécifiques au backend NF4
    et conserve les paramètres compatibles avec Run1.
    """
    from llm.backends.qwen_run1 import QwenRun1Backend

    print(
        "\n========== FALLBACK CPU ==========\n"
        "Chargement de Qwen Run1 sur CPU en FP32."
    )

    cpu_kwargs = dict(backend_kwargs)

    # Retirer les paramètres propres à NF4.
    adapters = cpu_kwargs.pop("adapters", None)
    cpu_kwargs.pop("active", None)
    cpu_kwargs.pop("precision", None)
    cpu_kwargs.pop("config_path", None)

    # Compatibilité avec le nom du modèle NF4.
    base_model = cpu_kwargs.pop("base_model", None)

    if base_model is not None:
        cpu_kwargs.setdefault("model_name", base_model)

    # Récupérer l'adaptateur Run1 s'il est fourni
    # sous la forme d'un dictionnaire NF4.
    if adapters is not None and "run1" in adapters:
        cpu_kwargs.setdefault(
            "adapter_dir",
            adapters["run1"]
        )

    # Forcer le chargement sur CPU.
    cpu_kwargs.pop("device", None)

    return QwenRun1Backend(
        device="cpu",
        **cpu_kwargs
    )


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
        - GPU avec VRAM suffisante : Run1 en BF16.
        - GPU avec VRAM limitée : Run1 en NF4.
        - VRAM insuffisante : Run1 en CPU FP32.
        - Échec CUDA OOM : tentative de chargement sur CPU.
        - Sans GPU : Run1 en CPU FP32.
    """

    # =============================================================
    # 1. Lire la variable d'environnement.
    # =============================================================

    if backend_type is None:
        backend_type = os.getenv("LLM_BACKEND", "stub")

    backend_type = backend_type.strip().lower()

    # =============================================================
    # 2. Backend Stub.
    # =============================================================

    if backend_type == "stub":

        from .llm_client import StubLLMClient

        if backend_kwargs:
            raise ValueError(
                "Le backend stub n'accepte pas de paramètres supplémentaires."
            )

        return StubLLMClient()

    # =============================================================
    # 3. Backends explicites.
    # =============================================================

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

    # =============================================================
    # 4. Sélection automatique.
    # =============================================================

    elif backend_type == "auto":

        import torch

        from .llm_client import RealLLMClient

        # ---------------------------------------------------------
        # Cas 1 : aucun GPU CUDA disponible.
        # ---------------------------------------------------------

        if not torch.cuda.is_available():

            print(
                "\nAucun GPU CUDA détecté. "
                "Utilisation de Qwen Run1 sur CPU en FP32."
            )

            backend = _load_run1_on_cpu(backend_kwargs)

        else:

            # -----------------------------------------------------
            # Mesurer la mémoire GPU réellement disponible.
            # -----------------------------------------------------

            free_vram, total_vram = torch.cuda.mem_get_info()

            free_vram_gb = free_vram / (1024 ** 3)
            total_vram_gb = total_vram / (1024 ** 3)

            print("\n========== SÉLECTION AUTOMATIQUE ==========")
            print("GPU CUDA détecté.")
            print(f"VRAM disponible : {free_vram_gb:.2f} Go")
            print(f"VRAM totale : {total_vram_gb:.2f} Go")

            # -----------------------------------------------------
            # Cas 2 : VRAM insuffisante pour NF4.
            # -----------------------------------------------------

            if free_vram_gb < AUTO_NF4_MIN_VRAM_GB:

                print(
                    f"VRAM insuffisante pour NF4 "
                    f"({free_vram_gb:.2f} Go)."
                )

                backend = _load_run1_on_cpu(backend_kwargs)

            else:

                # -------------------------------------------------
                # Préparer les paramètres communs.
                # -------------------------------------------------

                from pathlib import Path

                lora_kwargs = dict(backend_kwargs)

                project_root = Path(__file__).resolve().parents[1]

                default_adapter_path = (
                    project_root / "finetuning" / "adapters"
                )

                # Adapter model_name vers base_model pour NF4.
                model_name = lora_kwargs.pop("model_name", None)

                if model_name is not None:
                    lora_kwargs.setdefault(
                        "base_model",
                        model_name
                    )

                # Adapter adapter_dir vers adapters pour NF4.
                adapter_dir = lora_kwargs.pop("adapter_dir", None)

                adapters = lora_kwargs.pop(
                    "adapters",
                    {"run1": str(default_adapter_path)}
                )

                adapters = dict(adapters)

                if adapter_dir is not None:
                    adapters["run1"] = adapter_dir

                if "run1" not in adapters:
                    raise ValueError(
                        "Le backend auto nécessite un adaptateur "
                        "nommé 'run1'."
                    )

                # L'auto sélectionne toujours Run1.
                lora_kwargs.pop("active", None)

                # Récupérer max_new_tokens.
                max_new_tokens = lora_kwargs.pop(
                    "max_new_tokens",
                    None
                )

                # Paramètres de précision.
                precision = lora_kwargs.pop(
                    "precision",
                    "bf16"
                    if torch.cuda.is_bf16_supported()
                    else "fp16"
                )

                # -------------------------------------------------
                # Sélection BF16 ou NF4.
                # -------------------------------------------------

                use_bf16 = (
                    free_vram_gb >= AUTO_BF16_MIN_VRAM_GB
                    and torch.cuda.is_bf16_supported()
                )

                try:

                    if use_bf16:

                        print("Sélection : Qwen Run1 BF16.")

                        from llm.backends.qwen_run1 import QwenRun1Backend

                        # Paramètres compatibles avec Run1.
                        run1_kwargs = dict(backend_kwargs)

                        # Convertir base_model en model_name.
                        if "base_model" in run1_kwargs:
                            run1_kwargs.setdefault(
                                "model_name",
                                run1_kwargs.pop("base_model")
                            )

                        # Convertir adapters["run1"] en adapter_dir.
                        adapters_input = run1_kwargs.pop(
                            "adapters",
                            None
                        )

                        if (
                            adapters_input is not None
                            and "run1" in adapters_input
                        ):
                            run1_kwargs.setdefault(
                                "adapter_dir",
                                adapters_input["run1"]
                            )

                        run1_kwargs.pop("active", None)
                        run1_kwargs.pop("precision", None)
                        run1_kwargs.pop("config_path", None)
                        run1_kwargs.pop("device", None)

                        # En mode auto, forcer le GPU.
                        backend = QwenRun1Backend(
                            device="cuda",
                            **run1_kwargs
                        )

                    else:

                        print(
                            "Sélection : Qwen Run1 NF4 + LoRA."
                        )

                        from llm.backends.qwen_lora import QwenLoRABackend

                        backend = QwenLoRABackend(
                            adapters=adapters,
                            active="run1",
                            precision=precision,
                            **lora_kwargs
                        )

                        # Appliquer le nombre de tokens demandé.
                        if max_new_tokens is not None:
                            backend.generation_params[
                                "max_new_tokens"
                            ] = max_new_tokens

                except Exception as error:

                    # Ne traiter que les erreurs de mémoire CUDA.
                    if not _is_cuda_oom(error):
                        raise

                    print(
                        "\n[ATTENTION] CUDA Out of Memory détecté."
                    )

                    print(
                        "Libération de la mémoire GPU "
                        "et tentative de chargement sur CPU."
                    )

                    # Nettoyer la mémoire GPU.
                    _clear_cuda_memory()

                    # Réessayer sur CPU.
                    backend = _load_run1_on_cpu(
                        backend_kwargs
                    )

        return RealLLMClient(backend)

    # =============================================================
    # 5. Backend inconnu.
    # =============================================================

    else:

        raise ValueError(
            f"Backend inconnu : {backend_type}. "
            "Choix disponibles : stub, qwen_base, "
            "qwen_nf4, qwen_lora, qwen_run1, auto."
        )

    return RealLLMClient(backend)
