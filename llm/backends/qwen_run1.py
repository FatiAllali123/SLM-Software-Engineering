
import time
from pathlib import Path

from .base import BaseBackend


class QwenRun1Backend(BaseBackend):
    """
    Backend Qwen2.5-Coder-1.5B-Instruct + LoRA Run1 fusionné.

    - GPU CUDA : BF16
    - CPU      : FP32

    Le paramètre device permet de forcer le chargement
    sur CPU ou GPU.
    """

    def __init__(
        self,
        model_name="Qwen/Qwen2.5-Coder-1.5B-Instruct",
        adapter_dir=None,
        max_new_tokens=512,
        device=None,
        local_files_only=False,
    ):
        # Imports lourds différés
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import PeftModel

        self.torch = torch
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self.local_files_only = local_files_only

        # Racine du projet
        project_root = Path(__file__).resolve().parents[2]

        # Chemin de l'adaptateur
        if adapter_dir is None:
            adapter_dir = project_root / "finetuning" / "adapters"
        else:
            adapter_dir = Path(adapter_dir)

            if not adapter_dir.is_absolute():
                adapter_dir = project_root / adapter_dir

        if not adapter_dir.is_dir():
            raise FileNotFoundError(
                f"Dossier adaptateur introuvable : {adapter_dir}"
            )

        adapter_file = adapter_dir / "adapter_model.safetensors"

        if not adapter_file.is_file():
            raise FileNotFoundError(
                f"Fichier adaptateur introuvable : {adapter_file}"
            )

        # Même graine que dans Kaggle
        self.torch.manual_seed(42)

        # =========================================================
        # Détection du matériel et choix de la précision
        # =========================================================

        if device is None:
            # Comportement automatique habituel
            if torch.cuda.is_available():
                device = "cuda"
            else:
                device = "cpu"

        if device not in ("cuda", "cpu"):
            raise ValueError(
                "device doit être 'cuda' ou 'cpu'."
            )

        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError(
                "CUDA demandé mais indisponible."
            )

        if device == "cuda":
            self.device = torch.device("cuda")
            dtype = torch.bfloat16

            print("GPU CUDA détecté : chargement en BF16.")

        else:
            self.device = torch.device("cpu")
            dtype = torch.float32

            print("Chargement forcé sur CPU en FP32.")

        # =========================================================
        # Chargement du tokenizer
        # =========================================================

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name,
            local_files_only=self.local_files_only
        )

        # =========================================================
        # Chargement du modèle de base
        # =========================================================

        if self.device.type == "cuda":
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                device_map="auto",
                torch_dtype=dtype,
                local_files_only=self.local_files_only,
            )

        else:
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                torch_dtype=dtype,
                local_files_only=self.local_files_only,
            )

            self.model = self.model.to(self.device)

        # =========================================================
        # Chargement de l'adaptateur LoRA Run1
        # =========================================================

        self.model = PeftModel.from_pretrained(
            self.model,
            str(adapter_dir),
            local_files_only=True,
        )

        # Fusion des poids LoRA dans le modèle
        self.model = self.model.merge_and_unload()

        # =========================================================
        # Vérification de la précision réelle
        # =========================================================

        self.precision = str(
            next(self.model.parameters()).dtype
        ).replace("torch.", "")

        # Mode évaluation
        self.model.eval()

        # Vérification de la fusion
        assert not any(
            "lora" in name.lower()
            for name, _ in self.model.named_parameters()
        ), "Des couches LoRA sont encore présentes."

        print("========== BACKEND RUN1 CHARGÉ ==========")
        print("Modèle :", self.model_name)
        print("Précision :", self.precision)
        print("Device :", self.device)
        print("Adaptateur fusionné : Oui")

    # =============================================================
    # Génération de texte
    # =============================================================

    def generate(
        self,
        messages,
        max_new_tokens=None,
        temperature=None,
    ):
        # Préparation des messages
        inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(self.model.device)

        tokens_in = inputs["input_ids"].shape[1]

        # Synchronisation uniquement si le modèle utilise CUDA
        if self.device.type == "cuda":
            self.torch.cuda.synchronize()

        start_time = time.perf_counter()

        with self.torch.inference_mode():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=(
                    max_new_tokens
                    if max_new_tokens is not None
                    else self.max_new_tokens
                ),
                do_sample=False,
            )

        if self.device.type == "cuda":
            self.torch.cuda.synchronize()

        latency_s = time.perf_counter() - start_time

        # Extraction des nouveaux tokens uniquement
        new_tokens = outputs[0][tokens_in:]

        text = self.tokenizer.decode(
            new_tokens,
            skip_special_tokens=True,
        )

        return {
            "text": text,
            "tokens_in": tokens_in,
            "tokens_out": len(new_tokens),
            "latency_s": latency_s,
        }
