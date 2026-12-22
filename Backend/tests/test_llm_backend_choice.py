"""LLM_BACKEND est transmis à la fabrique de B (models/factory.py : backend_type)."""
import types

import pytest

from Backend.app.adapters import llm
from Backend.app.errors import AppError


def _module_with(factory):
    return types.SimpleNamespace(get_llm_client=factory)


def _patch_module(monkeypatch, factory):
    module = None if factory is None else _module_with(factory)
    monkeypatch.setattr("Backend.app.adapters.llm.load_optional", lambda name: module)


class _Client:
    def __init__(self, backend_type="?"):
        self.backend_type = backend_type


def test_default_is_stub(monkeypatch):
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    calls = []

    def factory(backend_type="stub", **kwargs):
        calls.append(backend_type)
        return _Client(backend_type)

    _patch_module(monkeypatch, factory)
    assert llm.get_llm().backend_type == "stub"
    assert calls == ["stub"]


@pytest.mark.parametrize("name", ["qwen_base", "qwen_nf4", "qwen_lora"])
def test_llm_backend_is_passed_to_b_factory(monkeypatch, name):
    monkeypatch.setenv("LLM_BACKEND", name)
    _patch_module(monkeypatch, lambda backend_type="stub", **kwargs: _Client(backend_type))
    assert llm.get_llm().backend_type == name


def test_factory_without_parameter_still_works(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "qwen_lora")
    _patch_module(monkeypatch, lambda: _Client("sans-parametre"))
    assert llm.get_llm().backend_type == "sans-parametre"


def test_unknown_backend_gives_model_error_without_details(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "real")

    def factory(backend_type="stub", **kwargs):
        raise ValueError("Backend inconnu : detail-technique-123")

    _patch_module(monkeypatch, factory)
    with pytest.raises(AppError) as error:
        llm.get_llm()
    assert error.value.code == "MODEL_ERROR"
    assert "detail-technique-123" not in error.value.message


def test_b_absent_and_stub_uses_local_stub(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "stub")
    _patch_module(monkeypatch, None)
    assert llm.get_llm().generate("bonjour").model == "stub"


@pytest.mark.parametrize("name", ["real", "qwen_nf4"])
def test_b_absent_and_real_backend_is_refused(monkeypatch, name):
    monkeypatch.setenv("LLM_BACKEND", name)
    _patch_module(monkeypatch, None)
    with pytest.raises(AppError) as error:
        llm.get_llm()
    assert error.value.code == "MODEL_ERROR" 