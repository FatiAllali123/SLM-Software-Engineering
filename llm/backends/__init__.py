
from .base import BaseBackend
from .stub import StubBackend

def __getattr__(name):
    if name == "QwenBaseBackend":
        from .qwen_base import QwenBaseBackend
        return QwenBaseBackend

    if name == "QwenNF4Backend":
        from .qwen_nf4 import QwenNF4Backend
        return QwenNF4Backend

    if name == "QwenLoRABackend":
        from .qwen_lora import QwenLoRABackend
        return QwenLoRABackend

    if name == "QwenRun1Backend":
        from .qwen_run1 import QwenRun1Backend
        return QwenRun1Backend

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
