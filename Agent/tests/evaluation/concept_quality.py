"""Ejecuta casos públicos con el runtime real y agrega la evidencia del mapa."""
import argparse
import asyncio
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import statistics
import time


def emit(row):
    print(json.dumps(row, ensure_ascii=False), flush=True)


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


async def replay(rows, *, render_catalog=False):
    """Fuerza el respaldo usando los temas ya validados de la corrida histórica."""
    from biblioteca_agent.concept_map import render_variants
    from biblioteca_agent.contracts import QueryRequest, QueryState
    from biblioteca_agent.request_context import analysis
    from biblioteca_agent.runtime import AgentRuntime, Intent
    from biblioteca_agent.search_engines import NAMES, render_engine, requested_engines

    class LiteralRuntime(AgentRuntime):
        async def search_tool(self, *args, **kwargs):
            return None

    runtime = LiteralRuntime()
    for row in rows:
        history = row.get("analisis", {})
        topic = history.get("tema")
        if not topic or not row["respuesta"]["busquedas"]:
            continue
        state = QueryState.model_validate(history.get("estado_consulta") or {"tema": topic})
        intent = Intent(tipo="buscar_literatura", tema=topic, idioma=state.idioma)
        prompt = row["prompt"]
        details = {}
        token = analysis.set(details)
        try:
            languages = next(iter(history.get("filtros_catalogo", {}).values()), [])
            plan, _ = await runtime.design_search(QueryRequest(prompt=prompt), state, intent, languages, source=prompt)
            previous_platforms = {search["plataforma_id"]: search["plataforma"]
                                  for search in row["respuesta"]["busquedas"] if search["plataforma_id"] is not None}
            catalog_strategies = []
            if render_catalog and previous_platforms:
                syntaxes = await runtime.script("get_valid_sintaxis", {"plataformas": list(previous_platforms)})
                for syntax in syntaxes["sintaxis"]:
                    platform_id = syntax["plataforma_id"]
                    variants, _ = render_variants(plan, syntax, platform=True)
                    catalog_strategies.extend({
                        "plataforma_id": platform_id, "plataforma": previous_platforms[platform_id],
                        "variante": kind, "cadena": chain,
                        "justificacion": "Prueba de sintaxis con la selección histórica de plataforma.",
                    } for kind, chain in variants)
        finally:
            analysis.reset(token)
        result = runtime.general_result(plan, {}, [])
        adapted = [{"plataforma_id": None, "plataforma": NAMES[engine], "variante": kind, "cadena": chain,
                    "justificacion": "Adaptación de sintaxis."}
                   for engine in requested_engines(row["prompt"]) if engine in NAMES
                   for kind, chain in render_engine(plan, engine)]
        result["busquedas"] = adapted + result["busquedas"] + catalog_strategies
        emit({"id": row["id"], "turno": 1, "prompt": prompt, "respuesta": result, "analisis": details})


async def evaluate(rows, runtime):
    from biblioteca_agent.contracts import QueryRequest
    from biblioteca_agent.request_context import analysis
    try:
        for row in rows:
            history = {}
            for index, prompt in enumerate(row.get("turnos") or [row["prompt"]], 1):
                details = {}
                token = analysis.set(details)
                try:
                    response = await runtime.run(QueryRequest(prompt=prompt, **history))
                finally:
                    analysis.reset(token)
                emit({"id": row["id"], "turno": index, "grupo": row.get("grupo"), "prompt": prompt,
                      "respuesta": response, "analisis": details})
                if response["estado"] != "error_sistema":
                    history = {"previous_prompt": details.get("consulta_resuelta", prompt),
                               "previous_topic": details.get("tema", ""), "previous_state": details.get("estado_consulta")}
    finally:
        await runtime.stop()


def modal_run(rows, dataset, catalog, revision):
    from modal_cases import inference_messages
    from modal_rpc import MODEL, Qwen, SERVED, app
    from openai.types.chat import ChatCompletion

    os.environ.update(AGENT_SERVED_MODEL=SERVED, AGENT_CLASSIFICATION_MODE="stable", AGENT_MODEL_ROUTER="false",
                      AGENT_CATALOG_SNAPSHOT=str(catalog))
    from biblioteca_agent.request_context import analysis
    from biblioteca_agent.runtime import AgentRuntime

    class ModalRuntime(AgentRuntime):
        async def completion(self, stage, **options):
            started = time.monotonic()
            response = None
            try:
                options["messages"] = inference_messages(stage, options["messages"])
                extra = options.pop("extra_body", {})
                response = ChatCompletion.model_validate(await worker.complete.remote.aio({**options, **extra}))
                return response
            finally:
                self.record_usage(stage, response)
                details = analysis.get()
                if details is not None:
                    details["inferencias"][-1].update(segundos=round(time.monotonic() - started, 4),
                                                      max_tokens=options.get("max_tokens"))

    emit({"revision": revision, "proveedor": "Modal GPU por RPC", "modelo": MODEL,
          "runtime": "vLLM", "gpus_solicitadas": ["L4", "L40S", "A10G"],
          "casos": [row["id"] for row in rows],
          "huellas": {key: hashlib.sha256(path.read_bytes()).hexdigest()
                      for key, path in (("dataset", dataset), ("catalogo", catalog))}})
    inputs_per_container = 4
    containers = 2 if len(rows) > 30 else 1
    concurrency = min(len(rows), containers * inputs_per_container)
    configured_model = Qwen.with_options(max_containers=containers).with_concurrency(
        max_inputs=inputs_per_container, target_inputs=inputs_per_container)

    async def execute():
        await asyncio.gather(*(evaluate(rows[offset::concurrency], ModalRuntime())
                               for offset in range(concurrency)))

    with app.run(environment_name=os.environ.get("MODAL_ENVIRONMENT", "main")):
        worker = configured_model()
        asyncio.run(execute())


def report(rows):
    print("### Prompts y cadenas\n")
    for row in rows:
        if "id" not in row:
            continue
        response = row["respuesta"]
        print(f"#### {row['id']} · turno {row.get('turno', 1)} · `{response['estado']}`\n")
        print(f"**Prompt:** {row['prompt']}\n")
        if response.get("mensaje"):
            print(f"{response['mensaje']}\n")
        if not response["busquedas"]:
            print("Sin cadenas.\n")
        for chain in response["busquedas"]:
            print(f"- **{chain['plataforma']} / {chain.get('variante') or '—'}:** `{chain['cadena']}`")
        print()


def metrics(rows):
    analyzed = [row["analisis"] for row in rows if
                "fallback" in row.get("analisis", {}).get("mapa_conceptos", {})]
    maps = [row["mapa_conceptos"] for row in analyzed]
    technical = []
    for row in analyzed:
        languages = next(iter(row.get("filtros_catalogo", {}).values()), [])
        if not languages or "en" in languages:
            technical.extend(group for group in row["mapa_conceptos"]["concepts"] if group.get("technical"))
    rejections = Counter()
    stages = defaultdict(list)
    for row in rows:
        details = row.get("analisis", {})
        for term in details.get("revision_mapa", {}).get("terminos", []):
            if not term["aceptado"]:
                rejections[term["tipo"], term.get("motivo") or "sin_motivo"] += 1
        for usage in details.get("inferencias", []):
            stages[usage["etapa"]].append(usage)
        stages["turno_completo"].append({"segundos": details.get("segundos_total")})
    print(f"Mapas con respaldo determinista: {sum(plan['fallback'] for plan in maps)}/{len(maps)}.")
    translated = sum(any(term["language"] == "en" for term in group["terms"]) for group in technical)
    print(f"Grupos técnicos con inglés, donde la publicación en inglés es admisible: {translated}/{len(technical)}.")
    for (kind, reason), count in sorted(rejections.items()):
        print(f"- Rechazos · {kind} · {reason}: {count}")
    for name, times in sorted(stages.items()):
        measures = []
        for field in ("segundos", "tokens_total"):
            values = sorted(row[field] for row in times if row.get(field) is not None)
            if values:
                p95 = statistics.quantiles(values, n=20, method="inclusive")[18] if len(values) > 1 else values[0]
                measures.append(f"{field}: p50={statistics.median(values):g}, p95={p95:g}")
        print(f"- Etapa {name} ({len(times)}): {'; '.join(measures)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "replay", "report", "metrics"))
    parser.add_argument("input", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--revision", help="Commit usado para construir la copia exacta de Agent.")
    parser.add_argument("--group", choices=("desarrollo", "reserva"))
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    rows = [row for row in load(args.input) if "id" in row]
    if args.ids:
        rows = [row for row in rows if row["id"] in args.ids]
        if {row["id"] for row in rows} != set(args.ids):
            parser.error("Hay IDs que no existen en la entrada.")
    if args.group:
        rows = [row for row in rows if row.get("grupo") == args.group]
    if args.action == "run":
        if args.catalog is None or not args.revision:
            parser.error("--catalog y --revision son obligatorios para ejecutar en Modal GPU")
        if not rows:
            parser.error("La selección no contiene casos.")
        modal_run(rows, args.input, args.catalog, args.revision)
    elif args.action == "replay":
        if args.catalog:
            os.environ["AGENT_CATALOG_SNAPSHOT"] = str(args.catalog)
        asyncio.run(replay(rows, render_catalog=bool(args.catalog)))
    elif args.action == "report":
        report(rows)
    else:
        metrics(rows)
