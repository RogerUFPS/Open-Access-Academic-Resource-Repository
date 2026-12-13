# Modal - pruebas de inferencia GPU

Modal se usa exclusivamente para ejecutar las pruebas completas o la muestra
rápida con GPU. No reemplaza el proveedor llama.cpp local, no cambia el
servicio `agent-api` ni se activa accidentalmente en producción.

## Identidad

- Modelo de prueba: `Qwen/Qwen3-4B-Instruct-2507`
- Nombre servido: `biblioteca-qwen3-4b-instruct-2507`
- GPUs admitidas: NVIDIA L4, L40S o A10G; Modal selecciona una disponible
- Runtime: vLLM OpenAI-compatible
- Perfil CLI: configuración local de Modal

La GPU usa pesos no cuantizados del modelo. La ejecución local conserva su
GGUF Q4_K_M existente y no demuestra equivalencia de calidad con Modal.

## Configuración y despliegue con Docker

El proyecto ejecuta comandos y pruebas mediante Docker. El contenedor temporal
monta el repositorio y `~/.modal.toml` como solo lectura; instala la versión
documentada del CLI, pero no copia ni imprime las credenciales:

```bash
docker run --rm --network=bridge \
  --user "$(id -u):$(id -g)" \
  --env HOME=/app \
  --mount type=bind,src="$PWD",dst=/workspace,readonly \
  --mount type=bind,src="$HOME/.modal.toml",dst=/app/.modal.toml,readonly \
  --workdir /workspace \
  --entrypoint sh biblioteca-agent-api:latest -c \
  'python -m pip install --quiet --target /tmp/modal-site modal==1.7.0 && PYTHONPATH=/tmp/modal-site python -m modal deploy --stream-logs Agent/tests/modal/modal_qwen.py'
```

Para comprobar el perfil CLI antes del despliegue:

```bash
docker run --rm --network=bridge \
  --user "$(id -u):$(id -g)" \
  --env HOME=/app \
  --mount type=bind,src="$PWD",dst=/workspace,readonly \
  --mount type=bind,src="$HOME/.modal.toml",dst=/app/.modal.toml,readonly \
  --workdir /workspace \
  --entrypoint sh biblioteca-agent-api:latest -c \
  'python -m pip install --quiet --target /tmp/modal-site modal==1.7.0 && PYTHONPATH=/tmp/modal-site python -m modal profile current && PYTHONPATH=/tmp/modal-site python -m modal app list --limit 10'
```

No usar `modal setup` sin interacción explícita: si la autenticación no sirve,
preparar un perfil nuevo mediante el flujo oficial y mantener sus valores fuera
del repositorio y los logs. El servidor de inferencia se debe inspeccionar con:

```bash
python -m modal app info biblioteca-qwen-modal-tests
```

El script `modal_eval.sh url` ejecuta este comando; no existe el subcomando
`modal app show`.

Al desplegar aparece una URL HTTPS OpenAI-compatible. Configurarla solo en el
entorno efímero de pruebas como `AGENT_INFERENCE_BASE_URL=<URL>/v1`, sin activar el
modelo local ni modificar `.env` de producción. No persistir la URL en logs ni
evidencias sin sanear.

El servidor es privado por defecto (`unauthenticated=False`). Los requests
OpenAI-compatible deben usar un Proxy Token con `Authorization: Bearer
<token_id>.<token_secret>` como API key del cliente, o los headers separados
`Modal-Key` y `Modal-Secret`. El token API CLI (`ak/as`) no es Proxy Token
(`wk/ws`). Mantener las variables efímeras y no compartirlas en trazas,
informes o salidas del shell.

## Uso futuro

Las futuras ejecuciones del dataset deben usar Modal para el modo de prueba
GPU. Los modos `local-qwen`, `stub` y `replay` permanecen disponibles y conservan
su alcance original.

- `local-qwen`: hardware del propietario, ejecución real local.
- `modal-qwen`: prueba rápida o dataset completo en GPU de Modal.
- `stub/replay`: integración técnica; no acredita calidad de generación.
