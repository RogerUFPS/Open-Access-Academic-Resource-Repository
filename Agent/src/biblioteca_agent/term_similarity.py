"""Compara propuestas con su ancla en el codificador E5 privado."""
import math
import os

import httpx

from .config import settings


async def similarities(pairs):
    endpoint = os.getenv("AGENT_EMBEDDINGS_URL", "").strip()
    if not endpoint or not pairs:
        return None
    texts = list(dict.fromkeys(text for pair in pairs for text in pair))
    vectors = {}
    async with httpx.AsyncClient(timeout=3, trust_env=False, follow_redirects=False) as client:
        try:
            for start in range(0, len(texts), 16):
                batch = texts[start:start + 16]
                response = await client.post(f"{endpoint.rstrip('/')}/v1/encode",
                    headers={"X-API-Key": settings.api_key}, json={"kind": "query", "texts": batch})
                response.raise_for_status()
                data = response.json()
                rows = data["vectors"]
                if (not data.get("model_id", "").startswith("intfloat/multilingual-e5-small@")
                        or data["dimensions"] != 384 or len(rows) != len(batch)
                        or any(len(row) != 384 or not all(math.isfinite(value) for value in row)
                               or not .999 < sum(value * value for value in row) < 1.001 for row in rows)):
                    return None
                vectors.update(zip(batch, rows))
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return None
    return [sum(left * right for left, right in zip(vectors[anchor], vectors[term]))
            for anchor, term in pairs]
