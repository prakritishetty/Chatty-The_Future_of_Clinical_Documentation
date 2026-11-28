import hashlib
import math
import re
import threading

import config
from models import EMBED_DIM

_model = None
_lock = threading.Lock()


def _hash_embed(text: str) -> list[float]:
    vec = [0.0] * EMBED_DIM
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    grams = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
    for gram in grams:
        h = int(hashlib.md5(gram.encode()).hexdigest(), 16)
        vec[h % EMBED_DIM] += 1.0 if (h >> 8) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed(text: str) -> list[float]:
    """Sync and CPU-bound: call through asyncio.to_thread."""
    global _model
    if config.EMBEDDINGS != "fastembed":
        return _hash_embed(text)
    try:
        with _lock:
            if _model is None:
                from fastembed import TextEmbedding

                _model = TextEmbedding("BAAI/bge-small-en-v1.5")
        return [float(x) for x in next(iter(_model.embed([text])))]
    except Exception as exc:
        print(f"Embedding model unavailable, using hashed fallback: {exc}")
        return _hash_embed(text)
