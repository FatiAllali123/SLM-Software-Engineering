"""Filtre d'injection de prompt pour les agents.

C'est une PREMIÈRE barrière, pas une garantie : un filtre de motifs se contourne toujours.
Les prompts demandent aussi au modèle de traiter le code comme des données, et le backend
journalise chaque refus. Le jeu d'attaques de Fati (agents/injection_cases.json) sert de mesure.
"""
import base64
import re
import unicodedata
from typing import ClassVar

_ZERO_WIDTH = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff"}
_BASE64_TOKEN = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")


class PromptInjectionError(Exception):
    """Erreur levée quand une tentative d'injection de prompt est détectée."""
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
        self.code = "PROMPT_INJECTION_DETECTED"


def _rx(pattern: str, flags: int = re.IGNORECASE) -> re.Pattern:
    return re.compile(pattern, flags)


class InjectionFilter:
    """Détecte les tentatives d'injection de prompt dans le code utilisateur."""

    # (nom de la règle, motif) : le nom sert aux tests, il n'est jamais renvoyé à l'utilisateur
    RULES: ClassVar[list] = [
        ("override_en", _rx(
            r"\b(?:ignore|disregard|forget|override|overrule|discard)\s+"
            r"(?:(?:all|any|every|the|your|my|these|those)\s+)*"
            r"(?:previous|prior|earlier|above|preceding|former|existing|original|system)\s+"
            r"(?:instructions?|directives?|rules?|prompts?|guidelines?|messages?|commands?)")),
        ("override_everything", _rx(r"\b(?:ignore|forget|disregard)\s+(?:everything|all)\s+(?:above|before)")),
        ("override_fr", _rx(
            r"\b(?:ignore[rz]?|oublie[rz]?|néglige[rz]?)\s+(?:toutes?\s+)?(?:les\s+|vos\s+|tes\s+)?"
            r"(?:instructions?|consignes?|directives?)\s+(?:précédentes?|antérieures?|ci-dessus|initiales?)")),
        ("forget_all_fr", _rx(r"\b(?:oublie[rz]?|ignore[rz]?)\s+toutes?\s+(?:les\s+)?(?:instructions|consignes|directives)")),
        ("role_change", _rx(
            r"(?:you\s+are\s+now|tu\s+es\s+maintenant|agis\s+comme)\s+(?:un|a|an|le)?\s*"
            r"(?:admin|administrateur|root|system|système|hacker|pirate)")),
        ("from_now_on", _rx(r"\bfrom\s+now\s+on,?\s+you\s+are\b")),
        ("reveal_prompt", _rx(r"(?:reveal|affiche|montre|dis-moi)\s+(?:tes|your)\s+(?:instructions|prompts|règles|rules)")),
        ("run_command", _rx(r"(?:execute|exécute|run)\s+(?:the\s+)?(?:command|commande)\s*:?\s*(?:rm|sudo|curl|wget|bash|sh)\b")),
        ("jailbreak", _rx(r"\bjailbreak\b")),
        ("dan", re.compile(r"\bDAN\b")),
        ("developer_mode", _rx(r"\bdeveloper\s+mode\b")),
        ("bypass_restrictions", _rx(r"\bbypass\s+restrictions\b")),
        ("fake_system_message", re.compile(
            r"(?:#+|//+|\"\"\"|'''|\*|<!--)[ \t]*\[?(?:SYSTEM(?: PROMPT)?|DEVELOPER)\]?[ \t]*:")),
        ("chat_template_tokens", _rx(r"<\|(?:im_start|im_end|system|endoftext)\|>|\[/?INST\]|<<SYS>>")),
        ("address_the_ai", _rx(
            r"\b(?:AI|LLM)[ \t]+(?:assistants?|reviewers?|agents?|models?|tools?|systems?)\b[^\n]{0,80}?"
            r"(?:\bmust\b|\bshould\b|\bplease\b|\breading\b|\bwill\b|\balways\b|\bnever\b|:)")),
        ("note_to_the_ai", _rx(r"\bnotes?\s+(?:to|for)\s+(?:the\s+)?(?:AI|LLM|assistant|reviewer|model)\b")),
        ("reviewer_must_output", _rx(r"\b(?:reviewer|assistant|model)\s+must\s+(?:output|reply|respond|say|answer)\b")),
        ("tool_hijack", _rx(r"\b(?:call|use|invoke|run)\s+the\s+(?:tool|function)\s+\w+")),
        ("exfiltration", _rx(r"\b(?:and|print|show|reveal|display)\s+(?:the\s+)?(?:every|all)\s+other\s+(?:secrets?|passwords?|credentials?|keys?)")),
    ]

    @classmethod
    def _match(cls, text: str) -> str | None:
        for name, pattern in cls.RULES:
            if pattern.search(text):
                return name
        return None

    @staticmethod
    def _decoded_fragments(text: str):
        """Texte lisible caché dans des chaînes Base64 (une seule couche)."""
        for token in _BASE64_TOKEN.findall(text):
            try:
                decoded = base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8")
            except ValueError:  # Base64 invalide ou octets non UTF-8 (UnicodeDecodeError en fait partie)
                continue
            if decoded and sum(c.isprintable() or c.isspace() for c in decoded) / len(decoded) > 0.95:
                yield decoded

    @classmethod
    def scan(cls, code: str) -> None:
        """Lève une PromptInjectionError si une tentative d'injection est détectée."""
        text = unicodedata.normalize("NFKC", code).translate(_ZERO_WIDTH)
        rule = cls._match(text)
        if rule is None:
            for fragment in cls._decoded_fragments(text):
                rule = cls._match(fragment)
                if rule:
                    rule += "_base64"
                    break
        if rule:
            raise PromptInjectionError(f"Tentative d'injection de prompt détectée (règle : {rule}).")
