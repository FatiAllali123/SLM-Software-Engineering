
import time
from pathlib import Path

from .base import BaseBackend


class QwenRun1Backend(BaseBackend):
    """
    Backend reproduisant le protocole de validation Kaggle Run1 :
    Qwen2.5-Coder-1.5B-Instruct + LoRA fusionné + BF16.
    """

    def __init__(
        self,
        model_name="Qwen/Qwen2.5-Coder-1.5B-Instruct",
        adapter_dir=None,
        max_new_tokens=512,
    ):
        # Imports lourds différés
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import PeftModel

        self.torch = torch
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens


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

        # Vérification de la disponibilité du GPU
        if not self.torch.cuda.is_available():
            raise RuntimeError(
                "QwenRun1Backend nécessite un GPU CUDA."
            )

        # Chargement du tokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name
        )

        # Chargement du modèle de base en BF16
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name,
            device_map="auto",
            torch_dtype=self.torch.bfloat16,
        )

        # Chargement de l'adaptateur LoRA
        self.model = PeftModel.from_pretrained(
            self.model,
            str(adapter_dir),
        )

        # Fusion des poids LoRA dans le modèle
        self.model = self.model.merge_and_unload()

        # Enregistrement de la précision réelle du modèle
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
        print("Précision :", next(self.model.parameters()).dtype)
        print("Device :", self.model.device)
        print("Adaptateur fusionné : Oui")

    def generate(
        self,
        messages,
        max_new_tokens=None,
        temperature=None,
    ):
        # Préparation des messages avec le template du tokenizer
        inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(self.model.device)

        tokens_in = inputs["input_ids"].shape[1]

        if self.torch.cuda.is_available():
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

        if self.torch.cuda.is_available():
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
