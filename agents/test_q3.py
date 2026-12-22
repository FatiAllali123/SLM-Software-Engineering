"""Tests de non-régression : expérience Q3 et filtre de secrets."""
import ast

import pytest

from . import evaluate_quality as eq
from .llm_protocol import LLMResponse
from .pipeline import run_pipeline
from .security import SecretFilter
from .test_generation import extract_code

ADDITION = eq.PROBLEMS[0]


class RecLLM:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        self.prompts.append(prompt)
        return LLMResponse("RESUME_DU_MODELE", 10, 5, 1, "rec", "none")


def test_multi_agent_passes_analysis_to_test_agent():
    single, multi = RecLLM(), RecLLM()
    run_pipeline("generate_tests", ADDITION["code"], "python", "single_agent", single)
    run_pipeline("generate_tests", ADDITION["code"], "python", "multi_agent", multi)
    assert "RESUME_DU_MODELE" in multi.prompts[-1]
    assert multi.prompts[-1] != single.prompts[-1]


def test_runner_works():
    eq.check_runner()  # affiche la raison exacte si pytest ne démarre pas


def test_good_test_is_valid():
    assert eq.check_tests("def test_a():\n    assert addition(1, 2) == 3", ADDITION)["valid"]


@pytest.mark.parametrize("tests_code", [
    "def test_a():\n    pass",                                    # test vide
    "def addition(a, b):\n    return 0\ndef test_a():\n    assert addition(1, 2) == 0",  # fonction réécrite
    "from mon_module import addition\ndef test_a():\n    assert addition(1, 2) == 3",     # import inventé
    "x = 1",                                                      # aucun test
])
def test_bad_tests_are_not_valid(tests_code):
    assert not eq.check_tests(tests_code, ADDITION)["valid"]


def test_infinite_loop_is_stopped(monkeypatch):
    monkeypatch.setattr(eq, "TIMEOUT_S", 3)
    assert not eq.check_tests("def test_a():\n    while True:\n        pass", ADDITION)["valid"]


def test_every_bug_is_different_from_the_correct_code():
    for problem in eq.PROBLEMS:
        ast.parse(problem["code"])
        ast.parse(problem["bug"])
        assert problem["code"] != problem["bug"]


def test_code_block_is_extracted_from_a_chatty_answer():
    assert extract_code("Voici :\n```python\nx = 1\n```\nBonne chance") == "x = 1"


@pytest.mark.parametrize("code", [
    "if password == h:\n    pass",
    "password = input()",
    "self.password = password",
    "connect(\n    password=pwd,\n)",
])
def test_secret_filter_leaves_normal_code_alone(code):
    assert SecretFilter.sanitize(code) == (code, False)


@pytest.mark.parametrize("code", ['password = "hunter2"', "DB_PASSWORD=hunter2", "export pwd=hunter2  # prod"])
def test_secret_filter_still_masks_secrets(code):
    masked, found = SecretFilter.sanitize(code)
    assert found and "hunter2" not in masked
