"""Identificadores de modelos compartidos por Django y su cliente del agente."""

DEFAULT_MODEL = "qwen"
MODEL_CHOICES = [
    ("qwen", "Qwen3-4B-Instruct-2507"),
    ("qwen3", "Qwen3-4B"),
    ("qwen35", "Qwen3.5-4B"),
]
MODEL_NAMES = tuple(name for name, _ in MODEL_CHOICES)
