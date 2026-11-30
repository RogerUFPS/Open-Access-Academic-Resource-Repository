"""Perfiles compartidos por la API y el supervisor de llama.cpp."""
from pathlib import Path


def read_profiles(root: Path, environ):
    profiles = {}
    for name in ("qwen", "qwen3", "qwen35"):
        filename = environ.get(f"AGENT_{name.upper()}_PROFILE", f"{name}.env")
        # Solo archivos locales del directorio de perfiles, nunca código shell.
        if Path(filename).name != filename:
            raise ValueError("El perfil debe ser un archivo del directorio de modelos.")
        values = dict(line.split("=", 1) for line in (root / filename).read_text().splitlines()
                      if line.strip() and not line.lstrip().startswith("#"))
        if values["AGENT_MODEL_NAME"] != name:
            raise ValueError("El perfil no corresponde al modelo seleccionado.")
        if environ.get("AGENT_MODEL_NAME", "qwen") == name and not environ.get(f"AGENT_{name.upper()}_PROFILE"):
            values.update({key: environ[key] for key in values if key in environ})
        profiles[name] = values
    return profiles


def router_preset(profiles):
    lines = ["version = 1", "", "[*]", "dedup-cache-models = true", ""]
    for profile in profiles.values():
        lines.extend([f'[{profile["AGENT_SERVED_MODEL"]}]',
                      f'hf-repo = {profile["MODEL_CHECKPOINT"]}',
                      f'hf-file = {profile["MODEL_FILE"]}', "load-on-startup = false"])
        lines.append("")
    return "\n".join(lines)
