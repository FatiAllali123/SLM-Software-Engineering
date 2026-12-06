"""Un vrai modèle est chargé une seule fois et partagé ; une génération à la fois."""
import threading
import time
import types

import pytest

from Backend.app.adapters import llm
from Backend.app.errors import AppError


@pytest.fixture(autouse=True)
def empty_cache(monkeypatch):
    monkeypatch.setattr(llm, "_CACHE", {})


def _patch_module(monkeypatch, factory):
    module = types.SimpleNamespace(get_llm_client=factory)
    monkeypatch.setattr("Backend.app.adapters.llm.load_optional", lambda name: module)


class _Client:
    def __init__(self, name):
        self.name = name

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        return f"{self.name}:{prompt}"


def test_real_model_is_loaded_once(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "auto")
    loads = []

    def factory(backend_type="stub", **kwargs):
        loads.append(backend_type)
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    for _ in range(5):
        assert llm.get_llm().generate("x") == "auto:x"
    assert loads == ["auto"]


def test_a_different_backend_is_a_different_model(monkeypatch):
    loads = []

    def factory(backend_type="stub", **kwargs):
        loads.append(backend_type)
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    monkeypatch.setenv("LLM_BACKEND", "qwen_nf4")
    llm.get_llm()
    monkeypatch.setenv("LLM_BACKEND", "qwen_base")
    llm.get_llm()
    llm.get_llm()
    assert loads == ["qwen_nf4", "qwen_base"]


def test_stub_is_never_cached(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "stub")
    loads = []

    def factory(backend_type="stub", **kwargs):
        loads.append(backend_type)
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    llm.get_llm()
    llm.get_llm()
    assert loads == ["stub", "stub"]


def test_a_failed_loading_is_not_cached(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "auto")
    attempts = []

    def factory(backend_type="stub", **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("detail-technique-123")
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    with pytest.raises(AppError) as error:
        llm.get_llm()
    assert error.value.code == "MODEL_ERROR" and "detail-technique-123" not in error.value.message
    assert llm.get_llm().generate("x") == "auto:x"      # la 2e tentative recharge
    assert len(attempts) == 2


def test_two_simultaneous_requests_load_the_model_only_once(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "auto")
    loads = []

    def factory(backend_type="stub", **kwargs):
        loads.append(1)
        time.sleep(0.3)                                  # chargement lent
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    threads = [threading.Thread(target=llm.get_llm) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(loads) == 1


def test_only_one_generation_runs_at_a_time(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "auto")
    state = {"running": 0, "max": 0}
    guard = threading.Lock()

    class Slow:
        def generate(self, prompt, max_new_tokens=512, temperature=0.0):
            with guard:
                state["running"] += 1
                state["max"] = max(state["max"], state["running"])
            time.sleep(0.1)
            with guard:
                state["running"] -= 1
            return "ok"

    _patch_module(monkeypatch, lambda backend_type="stub", **kwargs: Slow())
    threads = [threading.Thread(target=lambda: llm.get_llm().generate("x")) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert state["max"] == 1


def test_attributes_of_the_client_stay_reachable(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "qwen_lora")
    _patch_module(monkeypatch, lambda backend_type="stub", **kwargs: _Client("lora"))
    assert llm.get_llm().name == "lora"
