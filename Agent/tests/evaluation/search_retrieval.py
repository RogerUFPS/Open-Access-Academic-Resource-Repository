"""Ejecuta cadenas de una corrida en los índices de artículos DOAJ y OpenAlex."""
import argparse
from datetime import datetime, timezone
import json
import os
from collections import defaultdict
from pathlib import Path
import statistics
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def openalex_abstract(index):
    positions = {position: word for word, hits in (index or {}).items() for position in hits}
    return " ".join(positions[position] for position in sorted(positions)) or None


def search(chain, engine="doaj", *, page_size=20, scope="search", timeout=25, attempts=5):
    headers = {"Accept": "application/json", "User-Agent": "Biblioteca-UFPS-Evaluation/1"}
    if engine == "openalex":
        query = urlencode({scope: chain, "per-page": page_size,
                           "select": "id,doi,title,abstract_inverted_index"})
        url = f"https://api.openalex.org/works?{query}"
        key = os.getenv("OPENALEX_API_KEY")
        if key:
            headers["Authorization"] = f"Bearer {key}"
    else:
        url = f"https://doaj.org/api/search/articles/{quote(chain, safe='')}?pageSize={page_size}"
    request = Request(url, headers=headers)
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=timeout) as response:
                data = json.load(response)
            if engine == "openalex":
                if data["meta"].get("timed_out"):
                    return {"error": "resultados_parciales"}
                return {"total": data["meta"]["count"], "articulos": [
                    {"id": row["id"], "doi": row["doi"], "titulo": row["title"],
                     "resumen": openalex_abstract(row.get("abstract_inverted_index"))}
                    for row in data["results"]], "consulta_ejecutada": data["meta"].get("x_query", {}).get("oql")}
            articles = []
            for entry in data["results"]:
                item = entry["bibjson"]
                doi = next((row["id"] for row in item.get("identifier", []) if row["type"] == "doi"), None)
                articles.append({"id": entry["id"], "doi": doi, "titulo": item.get("title"),
                                 "resumen": item.get("abstract")})
            return {"total": data["total"], "articulos": articles, "fecha": data.get("timestamp")}
        except HTTPError as exc:
            if attempt == attempts - 1 or exc.code not in (408, 429, 500, 502, 503, 504):
                return {"error": f"HTTP_{exc.code}"}
            retry_after = exc.headers.get("Retry-After", "")
            reset = exc.headers.get("x-ratelimit-reset", "")
            if retry_after.isdecimal():
                delay = min(1800, int(retry_after))
            elif reset.isdecimal():
                delay = min(1800, int(reset) + 5)
            elif exc.code == 429:
                delay = 30 * (attempt + 1)
            else:
                delay = 2 ** (attempt + 1)
            time.sleep(delay)
        except (URLError, TimeoutError, KeyError, ValueError) as exc:
            if attempt == attempts - 1:
                return {"error": type(exc).__name__}
            time.sleep(2 ** (attempt + 1))


def run(path, engine="doaj"):
    print(json.dumps({"fuente": engine, "entrada": path.name,
                      "fecha": datetime.now(timezone.utc).isoformat(),
                      "resultados_por_cadena": 20}), flush=True)
    results = {}
    for row in read_rows(path):
        if "id" not in row:
            continue
        for position, strategy in enumerate(row.get("respuesta", {}).get("busquedas", []), 1):
            name = strategy.get("plataforma", "generica").casefold()
            if name not in {"generica", engine}:
                continue  # Un código de campo de otro motor no es comparable.
            chain = strategy["cadena"]
            if chain not in results:
                results[chain] = search(chain, engine)
                time.sleep(1.2 if engine == "openalex" else 0.6)
            print(json.dumps({"id": row["id"], "prompt": row["prompt"], **strategy,
                              "turno": row.get("turno", 1), "primera_visible": position == 1,
                              "origen": "general" if name == "generica" else
                              "plataforma" if strategy.get("plataforma_id") is not None else "adaptada",
                              **results[chain]}, ensure_ascii=False), flush=True)


def syntax_probes(engine):
    cases = {
        "sin_comillas": "climate change", "frase": '"climate change"',
        "and": '"climate change" AND adaptation',
        "agrupada": '("climate change" OR "global warming") AND adaptation',
        "sin_parentesis": '"climate change" OR "global warming" AND adaptation',
        "exclusion": '("climate change" OR "global warming") AND adaptation' +
                     (' AND NOT drought' if engine == "doaj" else ' NOT drought'),
        "truncamiento": "adapt*",
    }
    if engine == "doaj":
        cases["exclusion_titulo_resumen"] = cases["agrupada"] + " AND NOT (bibjson.title:drought OR abstract:drought)"
    observed = {}
    for name, chain in cases.items():
        response = search(chain, engine, page_size=1, timeout=12, attempts=1)
        observed[name] = {"cadena": chain, **{key: value for key, value in response.items() if key != "articulos"}}
        time.sleep(.6)
    if engine == "openalex":
        chain = cases["truncamiento"]
        response = search(chain, engine, page_size=1, scope="search.exact", timeout=12, attempts=1)
        observed["truncamiento_exacto"] = {"cadena": chain, **{k: v for k, v in response.items() if k != "articulos"}}
    def compare(left, right, relation):
        a, b = (observed[key].get("total") for key in (left, right))
        return None if a is None or b is None else relation(a, b)
    checks = {
        "frase_reduce": compare("frase", "sin_comillas", lambda a, b: 0 < a < b),
        "and_reduce": compare("and", "frase", lambda a, b: 0 < a < b),
        "or_amplia": compare("agrupada", "and", lambda a, b: a > b),
        "parentesis_cambian_conjunto": compare("agrupada", "sin_parentesis", lambda a, b: a != b),
        "not_reduce": compare("exclusion", "agrupada", lambda a, b: 0 < a < b),
        "truncamiento_normal_rechazado": observed["truncamiento"].get("error") in {"HTTP_400", "HTTP_422"},
    }
    if engine == "openalex":
        checks["truncamiento_exacto_funciona"] = observed["truncamiento_exacto"].get("total", 0) > 0
    else:
        checks["exclusion_acotada"] = compare("exclusion_titulo_resumen", "agrupada", lambda a, b: 0 < a < b)
    print(json.dumps({"motor": engine, "fecha": datetime.now(timezone.utc).isoformat(),
                      "observado": observed, "aserciones": checks}, ensure_ascii=False, indent=2))
    return all(value is True for value in checks.values())


def canonical_doi(value):
    return value.lower().removeprefix("https://doi.org/").removeprefix("http://dx.doi.org/").removeprefix("doi:").strip()


def summarize(paths, gold):
    print("# Recuperación real de artículos\n")
    print("Las cadenas se enviaron sin reescribir al índice común. Un error HTTP no cuenta como cero resultados. "
          "Más de 10.000 coincidencias se informa como indicador de amplitud, no como juicio de pertinencia.\n")
    print("| Corrida | Cadenas | OK | Error | Cero | Con comillas | Mediana de resultados | >10.000 | Recall@20* |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for path in paths:
        metadata, *rows = read_rows(path)
        totals = [row["total"] for row in rows if "total" in row]
        recalls = {}
        for row in rows:
            known = set(gold.get(row["id"], []))
            if "articulos" not in row or not known or row.get("variante") not in (None, "amplia"):
                continue
            observed = recalls.setdefault(row["id"], set())
            observed.update(canonical_doi(item["doi"]) for item in row["articulos"] if item["doi"])
        recall = statistics.mean(len({canonical_doi(d) for d in gold[case]} & found) / len(gold[case])
                                 for case, found in recalls.items()) if recalls else None
        formatted = f"{recall:.1%} ({len(recalls)} casos)" if recall is not None else "Sin referencias"
        label = f"{path.parent.name}/{path.name} ({metadata.get('fuente', '—')})"
        print(f"| {label} | {len(rows)} | {len(totals)} | {len(rows)-len(totals)} | "
              f"{totals.count(0)} | {sum(chr(34) in row['cadena'] for row in rows)} | "
              f"{statistics.median(totals) if totals else '—'} | {sum(n > 10000 for n in totals)} | {formatted} |")
    print("\n* Recall por caso sobre DOI conocidos y la unión de los primeros 20 resultados por cadena evaluada. "
          "Se requiere un conjunto dorado revisado para interpretarlo.")
    for path in paths:
        _, *rows = read_rows(path)
        groups = defaultdict(list)
        first_by_turn = set()
        for row in rows:
            key = row["id"], row.get("turno", 1)
            origin = row.get("origen") or ("general" if row.get("plataforma_id") is None else "plataforma")
            has_quotes = "con comillas" if '"' in row["cadena"] else "sin comillas"
            groups[origin, row.get("variante") or "—", has_quotes].append(row)
            if row.get("primera_visible", key not in first_by_turn):
                groups["primera visible", "—", "—"].append(row)
            first_by_turn.add(key)
        print(f"\n## {path.name}\n\n| Origen | Variante | Forma | OK | Error | Cero | Dentro de 10–2000 |")
        print("| --- | --- | --- | ---: | ---: | ---: | ---: |")
        for (origin, variant, quotes), entries in sorted(groups.items()):
            values = [row["total"] for row in entries if "total" in row]
            count = len(values)
            zero, band = values.count(0), sum(10 <= value <= 2000 for value in values)
            print(f"| {origin} | {variant} | {quotes} | {count} | {len(entries)-count} | "
                  f"{zero / count:.1%} | {band / count:.1%} |" if count else
                  f"| {origin} | {variant} | {quotes} | 0 | {len(entries)} | — | — |")


def candidates(corpus, retrieval):
    """Compila candidatos para revisión humana sin convertirlos en una referencia."""
    catalog = {}
    for row in read_rows(retrieval)[1:]:
        per_case = catalog.setdefault(row["id"], {})
        for item in row.get("articulos", []):
            if item["doi"] and len(per_case) < 12:
                per_case.setdefault(canonical_doi(item["doi"]), item["titulo"])
    for row in read_rows(corpus)[1:]:
        print(json.dumps({"id": row["id"], "prompt": row["prompt"], "estado": "pendiente_revision",
                          "doi_aprobados": [], "candidatos": [{"doi": doi, "titulo": title}
                              for doi, title in catalog.get(row["id"], {}).items()]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    execution = actions.add_parser("run")
    execution.add_argument("input", type=Path)
    execution.add_argument("--engine", choices=("doaj", "openalex"), default="doaj")
    actions.add_parser("probe").add_argument("engine", choices=("doaj", "openalex"))
    report = actions.add_parser("report")
    report.add_argument("inputs", nargs="+", type=Path)
    report.add_argument("--gold", type=Path, help="JSON {id_caso: [doi, ...]} revisado.")
    queue = actions.add_parser("candidates")
    queue.add_argument("corpus", type=Path)
    queue.add_argument("retrieval", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        run(args.input, args.engine)
    elif args.action == "probe":
        raise SystemExit(0 if syntax_probes(args.engine) else 1)
    elif args.action == "candidates":
        candidates(args.corpus, args.retrieval)
    else:
        summarize(args.inputs, json.loads(args.gold.read_text(encoding="utf-8")) if args.gold else {})
