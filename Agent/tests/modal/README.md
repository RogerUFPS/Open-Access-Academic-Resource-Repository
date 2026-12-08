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

## Configuración

Instalar el CLI en el entorno aislado del operador:

```bash
python3 -m venv .venv-modal
.venv-modal/bin/pip install -U modal==1.7.0
```

Autenticación inicial si no existe un perfil:

```bash
.venv-modal/bin/modal setup
```

Desplegar el servidor:

```bash
Agent/tests/modal/modal_eval.sh deploy
```

Al desplegar aparece una URL HTTPS OpenAI-compatible. Configurarla solo en el
entorno efímero de pruebas como `AGENT_INFERENCE_BASE_URL`, sin activar el
modelo local ni modificar `.env` de producción.

El servidor es privado por defecto (`unauthenticated=False`). El acceso debe
realizarse desde el perfil Modal autenticado o desde un cliente que aplique el
mecanismo de autenticación del despliegue. No publicar una URL pública ni
compartir credenciales en trazas o informes.

## Uso futuro

Las futuras ejecuciones del dataset deben usar Modal para el modo de prueba
GPU. Los modos `local-qwen`, `stub` y `replay` permanecen disponibles y conservan
su alcance original.

- `local-qwen`: hardware del propietario, ejecución real local.
- `modal-qwen`: prueba rápida o dataset completo en GPU de Modal.
- `stub/replay`: integración técnica; no acredita calidad de generación.
