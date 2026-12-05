"""Evaluación de recuperación sin crear ni aprobar ejemplos en la base."""
import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from apps.agent.rag_retrieval import MODEL_ID, encode


class Command(BaseCommand):
    help = "Calibra E5 con fixtures sintéticas; no modifica datos ni configuración."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        source = Path(__file__).resolve().parents[2] / "tests/fixtures/rag_retrieval_cases.json"
        raw = source.read_bytes()
        corpus = json.loads(raw)
        examples, cases = corpus["examples"], corpus["cases"] + corpus.get("holdout_cases", [])

        def batch_encode(texts, kind):
            return [vector for start in range(0, len(texts), 8)
                    for vector in encode(texts[start:start+8], kind, timeout=60)]

        vectors = batch_encode([row["user_message"] for row in examples], "passage")
        queries = batch_encode([row["query"] for row in cases], "query")
        scored = []
        for i, (case, query) in enumerate(zip(cases, queries)):
            ranked = sorted([{"id": row["id"], "similarity": sum(a*b for a, b in zip(query, vector))}
                             for row, vector in zip(examples, vectors) if row["stage"] == case["stage"]],
                            key=lambda item: -item["similarity"])
            split = "validation" if (i < 36 and i % 3 == 2) or (i >= 36 and (i-36) % 5 >= 3) else "calibration"
            scored.append({**case, "split": "holdout" if i >= len(corpus["cases"]) else split, "ranking": ranked})
        wrong = [item["similarity"] for case in scored if case["split"] == "calibration"
                 for item in case["ranking"] if item["id"] not in case["relevant"]]
        threshold = min(1.0, round(max(wrong) + 0.0005, 6))
        gaps = [case["ranking"][0]["similarity"] - item["similarity"]
                for case in scored if case["split"] == "calibration" and case["relevant"]
                and case["ranking"][0]["id"] in case["relevant"]
                for item in case["ranking"] if item["id"] not in case["relevant"]]
        max_gap = round(max(0, min(gaps) - 0.0005), 6)

        def metrics(split):
            tp = fp = fn = empty = 0
            for case in scored:
                if case["split"] != split:
                    continue
                selected = {item["id"] for item in case["ranking"][:3] if item["similarity"] >= threshold
                            and case["ranking"][0]["similarity"]-item["similarity"] <= max_gap}
                expected = set(case["relevant"])
                tp += len(selected & expected)
                fp += len(selected - expected)
                fn += len(expected - selected)
                empty += not selected
            return {"true_positives": tp, "false_positives": fp, "false_negatives": fn,
                    "precision": tp/(tp+fp) if tp+fp else None, "recall": tp/(tp+fn) if tp+fn else None,
                    "without_examples": empty}

        report = {"model_id": MODEL_ID, "corpus_sha256": hashlib.sha256(raw).hexdigest(),
                  "threshold": threshold, "max_gap": max_gap,
                  "method": "negative_max_plus_0.0005_and_min_wrong_peer_gap_minus_0.0005",
                  "calibration": metrics("calibration"), "validation": metrics("validation"), "holdout": metrics("holdout"), "cases": scored}
        Path(options["output"]).write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
        self.stdout.write(json.dumps({key: value for key, value in report.items() if key != "cases"}))
