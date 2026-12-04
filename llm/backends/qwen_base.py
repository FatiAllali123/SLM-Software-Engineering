
import json
import time
from pathlib import Path

from llm.backends.base import BaseBackend


class QwenBaseBackend(BaseBackend):

    def __init__(self, config_path=None, precision="fp16"):

        # Imports différés
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM

        # Conserver PyTorch dans l'objet
        self.torch = torch

        if config_path is None:
            project_root = Path(__file__).resolve().parents[2]
            config_path = project_root / "benchmarking" / "config.json"

        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        self.model_name = config["models"]["qwen"]
        self.generation_params = config["generation_params"]

        # Précision demandée
        self.precision = precision

        # Vérifier la précision demandée
        if self.precision == "bf16":
            torch_dtype = torch.bfloat16

        elif self.precision == "fp16":
            torch_dtype = torch.float16

        else:
            raise ValueError(
                "Précision non supportée. Choisir 'bf16' ou 'fp16'."
            )

        # Détecter automatiquement le périphérique
        if torch.cuda.is_available():

            self.device = "cuda"

            # Vérifier la compatibilité BF16
            if self.precision == "bf16":
                if not torch.cuda.is_bf16_supported():
                    raise RuntimeError(
                        "BF16 non supporté par ce GPU."
                    )

            print("GPU CUDA détecté.")

        else:

            self.device = "cpu"

            print("Aucun GPU détecté. Utilisation du CPU.")

            # Le CPU utilisera FP32 pour une meilleure compatibilité
            torch_dtype = torch.float32
            self.precision = "fp32"

        # Chargement du tokenizer
        print("Chargement du tokenizer...")

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name
        )

        # Chargement du modèle
        print(
            f"Chargement du modèle Qwen en {self.precision.upper()}..."
        )

        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name,
            torch_dtype=torch_dtype
        )

        # Déplacer le modèle vers le périphérique sélectionné
        self.model.to(self.device)

        self.model.eval()

        print("Qwen chargé avec succès.")
        print(f"Périphérique utilisé : {self.device}")
        print(f"Précision utilisée : {self.precision.upper()}")

    def generate(
        self,
        messages: list[dict],
        max_new_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict:

        # Vérifier les paramètres
        if max_new_tokens is not None:

            if not isinstance(max_new_tokens, int) or isinstance(max_new_tokens, bool):
                raise TypeError("max_new_tokens doit être un entier.")

            if max_new_tokens <= 0:
                raise ValueError("max_new_tokens doit être positif.")

        if temperature is not None:

            if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
                raise TypeError("temperature doit être un nombre.")

            if not 0 <= temperature <= 2:
                raise ValueError(
                    "temperature doit être comprise entre 0 et 2."
                )

        # Utiliser les valeurs de la configuration si aucun paramètre
        # n'est fourni lors de l'appel
        generation_length = (
            max_new_tokens
            if max_new_tokens is not None
            else self.generation_params["max_new_tokens"]
        )

        if temperature is None:
            do_sample = self.generation_params["do_sample"]
        else:
            do_sample = temperature > 0

        # Préparer les messages
        inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True
        )

        # Envoyer les entrées vers le même périphérique que le modèle
        inputs = {
            key: value.to(self.model.device)
            for key, value in inputs.items()
        }

        tokens_in = inputs["input_ids"].shape[1]

        # Préparer les paramètres de génération
        generation_kwargs = {
            "max_new_tokens": generation_length,
            "do_sample": do_sample
        }

        if do_sample and temperature is not None:
            generation_kwargs["temperature"] = temperature

        # Mesurer la latence
        if self.device == "cuda":
            self.torch.cuda.synchronize()

        start = time.perf_counter()

        with self.torch.inference_mode():

            outputs = self.model.generate(
                **inputs,
                **generation_kwargs
            )

        if self.device == "cuda":
            self.torch.cuda.synchronize()

        latency_s = time.perf_counter() - start

        # Extraire la réponse
        generated_ids = outputs[0][tokens_in:]

        response = self.tokenizer.decode(
            generated_ids,
            skip_special_tokens=True
        )

        return {
            "text": response,
            "tokens_in": int(tokens_in),
            "tokens_out": int(generated_ids.shape[0]),
            "latency_s": float(latency_s)
        }
