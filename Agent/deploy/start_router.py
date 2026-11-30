"""Un supervisor estable y, como máximo, un proceso con pesos cargados."""
import os
from pathlib import Path
import sys

from profiles import read_profiles, router_preset

profiles = read_profiles(Path("/app/deploy/models"), os.environ)
preset = Path("/tmp/biblioteca-models.ini")
preset.write_text(router_preset(profiles))
# Un perfil individual no debe sacar al servidor del modo router.
for key in ("LLAMA_ARG_HF_REPO", "LLAMA_ARG_HF_FILE", "LLAMA_ARG_ALIAS", "LLAMA_ARG_MODEL"):
    os.environ.pop(key, None)
os.execv("/app/llama-server", ["/app/llama-server", "--models-preset", str(preset),
                            "--models-max", "1", "--no-models-autoload", *sys.argv[1:]])
