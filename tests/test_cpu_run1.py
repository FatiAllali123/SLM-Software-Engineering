
import torch

from llm.backends.qwen_run1 import QwenRun1Backend

print("========== TEST CPU RUN1 ==========")

print("PyTorch :", torch.__version__)
print("CUDA disponible :", torch.cuda.is_available())

if torch.cuda.is_available():
    raise RuntimeError(
        "Un GPU CUDA est détecté. "
        "Ce test doit être effectué sur CPU."
    )

# Chargement du modèle Qwen + adaptateur Run1
backend = QwenRun1Backend()

# Vérification du device et de la précision
print("\n========== VÉRIFICATIONS ==========")

print("Device :", backend.device)
print("Précision :", backend.precision)

assert backend.device.type == "cpu"
assert backend.precision == "float32"

# Test de génération
messages = [
    {
        "role": "user",
        "content": "Write a Python function that adds two numbers."
    }
]

result = backend.generate(messages, max_new_tokens=100)

print("\n========== RÉSULTAT ==========")
print("Réponse :", result["text"])
print("Tokens entrée :", result["tokens_in"])
print("Tokens sortie :", result["tokens_out"])
print("Latence :", result["latency_s"], "secondes")

print("\nTEST CPU RUN1 RÉUSSI.")
