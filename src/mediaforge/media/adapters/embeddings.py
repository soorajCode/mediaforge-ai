"""Embedding adapters.

* ``lexical``: built-in, dependency-free hashed character/word n-gram vectors. Deterministic and fast; good at
  near-duplicates and shared terminology, weaker on pure paraphrase.
* ``fastembed``: local ONNX sentence-embedding model (default BAAI/bge-small-en-v1.5, MIT). Downloaded once
  on first use. Recommended for production semantic dedupe.
"""

from __future__ import annotations

import hashlib
import itertools
from typing import Any

import numpy as np

from mediaforge.platform.text import normalize_title

_DIM = 4096


def _h(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "little") % _DIM


class LexicalEmbedder:
    id = "lexical-v1"
    default_threshold = 0.55

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), _DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            norm = normalize_title(text)
            words = norm.split()
            for w in words:
                out[i, _h("w:" + w)] += 2.0
                padded = f" {w} "
                for n in (3, 4, 5):
                    for j in range(len(padded) - n + 1):
                        out[i, _h(f"c{n}:" + padded[j : j + n])] += 1.0
            for a, b in itertools.pairwise(words):
                out[i, _h(f"b:{a}_{b}")] += 1.5
            nrm = float(np.linalg.norm(out[i]))
            if nrm > 0:
                out[i] /= nrm
        return out


class FastEmbedEmbedder:
    # Calibrated in CI on tests/fixtures/dedupe_pairs.yaml (19 Dec 2026): 0.85 gave precision 0.879,
    # 0.89 gives precision 0.963 / recall 0.867. Same 60 pairs, so recheck on new labeled pairs.
    default_threshold = 0.89

    def __init__(self, model: str | None = None) -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError as e:  # pragma: no cover - optional extra
            raise RuntimeError("Install the 'embeddings' extra: uv sync --extra embeddings") from e
        self.model_name = model or "BAAI/bge-small-en-v1.5"
        self.id = f"fastembed:{self.model_name}"
        self._model: Any = TextEmbedding(model_name=self.model_name)

    def embed(self, texts: list[str]) -> np.ndarray:
        vecs = np.array(list(self._model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vecs / norms
