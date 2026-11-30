#!/usr/bin/env python3
"""Select and research 200 harvested DOAJ journals per UFPS program."""

import argparse
import json
import re
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import enrich_doaj_journals as enrichment
from enrich_doaj_journals import (
    country_for,
    fetch_doaj_records,
    research_page,
)

# Page metadata lives in the document head. Bounding the read prevents a
# malformed multi-megabyte body from monopolizing the HTML cleanup regexes.
enrichment.MAX_PAGE_BYTES = 64_000


FAMILIES = {
    "business": {
        "pattern": r"business|management|administration|econom|finance|account|audit|commerce|trade|marketing|entrepreneur|logistic|supply chain|cooperative|quality management|industrial productivity",
        "programs": (
            "administración de empresas", "comercio internacional", "contaduría pública",
            "ingeniería industrial", "administración financiera",
            "tecnología en procesos industriales",
            "especialización en educación, emprendimiento y economía solidaria",
            "especialización en gerencia y auditoría de la calidad en salud (en convenio)",
            "especialización en logística y negocios internacionales",
            "maestría en gerencia de empresas", "maestría en negocios internacionales",
            "maestría en transformación digital",
        ),
    },
    "construction": {
        "pattern": r"engineering|technology|architect|urban|construction|building|civil|structur|geotechn|hydraulic|hydrolog|water|mining|mineral|geolog|mechanic|machinery|manufactur|material|electric|electronic|energy|automation",
        "programs": (
            "arquitectura", "ingeniería civil", "ingeniería de minas",
            "ingeniería electromecánica", "ingeniería electrónica",
            "ingeniería mecánica", "tecnología en obras civiles",
            "tecnología en construcciones civiles", "especialización en estructuras",
            "maestría en ingeniería de recursos hidráulicos",
        ),
    },
    "computing": {
        "pattern": r"computer|computing|software|information technology|information system|data|artificial intelligence|machine learning|informatics|cyber|digital|telecommunication|educational technology",
        "programs": (
            "ingeniería de sistemas", "tecnología en analítica de datos",
            "especialización en educación mediada por las tecnologías de la información y la comunicación",
            "maestría en tecnologías de la información y la comunicación (tic) aplicadas a la educación",
            "maestría en transformación digital",
        ),
    },
    "health": {
        "pattern": r"medicine|medical|health|nursing|clinical|patient|disease|epidemiol|surgery|pharmac|drug|therapeut|toxicolog|occupational|workplace|industrial hygiene|safety",
        "programs": (
            "enfermería", "tecnología en regencia de farmacia",
            "seguridad y salud en el trabajo",
            "especialización en gerencia y auditoría de la calidad en salud (en convenio)",
            "especialización en gestión de la seguridad y la salud en el trabajo (en convenio)",
        ),
    },
    "life_environment": {
        "pattern": r"biology|biological|life science|biotechn|genetic|microbiolog|agricultur|agronom|plant|soil|animal|veterinar|livestock|food|environment|ecolog|climate|biodivers|natural science|chemistry|chemical",
        "programs": (
            "ingeniería agroindustrial", "ingeniería agronómica", "ingeniería ambiental",
            "ingeniería biotecnológica", "química industrial", "zootecnia",
            "maestría en ciencias biológicas",
            "licenciatura en ciencias naturales y educación ambiental",
            "diplomado en didáctica de las ciencias en educación superior",
        ),
    },
    "education": {
        "pattern": r"education|teaching|learning|pedagog|didactic|curricul|teacher|school|childhood|preschool|community|educational|higher education|mathematics education|science education",
        "programs": (
            "licenciatura en matemáticas",
            "licenciatura en ciencias naturales y educación ambiental",
            "licenciatura en educación infantil", "licenciatura en educación comunitaria",
            "especialización en educación, emprendimiento y economía solidaria",
            "especialización en educación mediada por las tecnologías de la información y la comunicación",
            "especialización en práctica pedagógica",
            "especialización en educación para la atención a la población afectada por el conflicto armado y en problemática fronteriza",
            "maestría en educación matemática", "maestría en práctica pedagógica",
            "maestría en estudios sociales y educación para la paz",
            "maestría en tecnologías de la información y la comunicación (tic) aplicadas a la educación",
            "diplomado en docencia y didáctica",
            "diplomado en didáctica de las ciencias en educación superior",
        ),
    },
    "social_legal": {
        "pattern": r"social science|sociolog|anthropolog|history|political|peace|conflict|human rights|law|legal|jurisprud|government|public administration|social work|welfare|communication|journalism|media|culture|psycholog|philosoph|community",
        "programs": (
            "comunicación social", "derecho", "trabajo social",
            "licenciatura en educación comunitaria",
            "especialización en educación para la atención a la población afectada por el conflicto armado y en problemática fronteriza",
            "maestría en estudios sociales y educación para la paz",
            "maestría en derecho público: gobierno, justicia y derechos humanos",
        ),
    },
    "mathematics": {
        "pattern": r"mathemat|statistics|algebra|geometry|analysis|physics|astronom|quantitative|operations research|data science",
        "programs": (
            "licenciatura en matemáticas", "tecnología en analítica de datos",
            "maestría en educación matemática",
        ),
    },
}


def normalized(value):
    value = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in value if not unicodedata.combining(char)).lower()


def load_snapshot(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    latest = {}
    for row in data["journals"]:
        latest[row["issn"].upper()] = row
    return data, latest


def select(rows, records, per_program):
    selected_programs = defaultdict(set)
    coverage = {}
    for family, config in FAMILIES.items():
        candidates = []
        for issn, row in rows.items():
            item = records.get(issn)
            if not item:
                continue
            bibjson = item.get("bibjson", {})
            subjects = " ".join(v.get("term", "") for v in bibjson.get("subject", []))
            keywords = " ".join(bibjson.get("keywords", []))
            text = normalized(" ".join((row["title"], subjects, keywords)))
            if not re.search(config["pattern"], text, flags=re.I):
                continue
            languages = {code.lower() for code in row.get("languages", [])}
            score = (100 if "es" in languages else 0) + len(subjects) + len(keywords) // 4
            candidates.append((-score, issn))
        candidates.sort()
        chosen = [issn for _, issn in candidates[:per_program]]
        if len(chosen) != per_program:
            raise RuntimeError(f"{family} solo produjo {len(chosen)} candidatas.")
        coverage[family] = {"candidates": len(candidates), "selected": len(chosen)}
        for program in config["programs"]:
            selected_programs[program].update(chosen)
    program_counts = {name: len(values) for name, values in selected_programs.items()}
    if any(value < per_program for value in program_counts.values()):
        raise RuntimeError(f"Cobertura incompleta: {program_counts}")
    by_issn = defaultdict(list)
    for program, issns in selected_programs.items():
        for issn in issns:
            by_issn[issn].append(program)
    return by_issn, program_counts, coverage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--per-program", type=int, default=200)
    args = parser.parse_args()

    harvest, rows = load_snapshot(args.snapshot)
    print(f"phase=doaj records={len(rows)}", flush=True)
    records = fetch_doaj_records(sorted(rows))
    print("phase=selection", flush=True)
    by_issn, counts, family_coverage = select(rows, records, args.per_program)
    print(f"phase=pages selected={len(by_issn)}", flush=True)
    pages = {}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(research_page, rows[issn]["url"]): issn
            for issn in by_issn
        }
        for index, future in enumerate(as_completed(futures), 1):
            pages[futures[future]] = future.result()
            if index % 50 == 0 or index == len(futures):
                print(f"pages={index}/{len(futures)}", flush=True)

    journals = []
    for issn in sorted(by_issn):
        source = rows[issn]
        item = records[issn]
        bibjson = item["bibjson"]
        page = pages[issn]
        year = bibjson.get("oa_start")
        if not isinstance(year, int) or not 1600 <= year <= datetime.now().year:
            year = datetime.fromisoformat(item["created_date"]).year
        country, country_source = country_for(source, bibjson, page)
        languages = source.get("languages") or (
            ["sr"] if country == "RS" else []
        )
        if not languages:
            raise RuntimeError(f"No language evidence for {issn}")
        journals.append({
            **source,
            "languages": languages,
            "publication_date": f"{year:04d}-01-01",
            "countries": [country],
            "material_types": ["revista"],
            "academic_programs": sorted(by_issn[issn]),
            "evidence": {
                "official_page": page,
                "doaj_id": item.get("id"),
                "doaj_last_updated": item.get("last_updated"),
                "oa_start": bibjson.get("oa_start"),
                "publisher": bibjson.get("publisher"),
                "institution": bibjson.get("institution"),
                "country_source": country_source,
                "subjects": [v.get("term", "") for v in bibjson.get("subject", [])],
                "keywords": bibjson.get("keywords", []),
            },
        })
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provenance": harvest["provenance"],
        "harvests": harvest["harvests"],
        "target_per_program": args.per_program,
        "program_counts": counts,
        "family_coverage": family_coverage,
        "journals": journals,
    }
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    spanish = sum("es" in {v.lower() for v in row.get("languages", [])} for row in journals)
    print(f"complete={len(journals)} spanish={spanish} programs={len(counts)}")


if __name__ == "__main__":
    main()
