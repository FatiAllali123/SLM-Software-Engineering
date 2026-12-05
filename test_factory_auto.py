from models.factory import get_llm_client
print("========== TEST FACTORY AUTO ==========")

client = get_llm_client(backend_type="auto")

print("\nTEST FACTORY AUTO RÉUSSI.")