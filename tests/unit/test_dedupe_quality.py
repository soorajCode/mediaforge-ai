"""Acceptance criterion 1.4: precision >= 0.9 and recall >= 0.8 on 60 labeled pairs."""

from pathlib import Path

import numpy as np
import pytest
import yaml

from mediaforge.discovery.service import DedupeConfig, classify_pair
from mediaforge.media.adapters.embeddings import LexicalEmbedder
from mediaforge.platform.config import Settings
from mediaforge.platform.text import normalize_title

PAIRS = yaml.safe_load((Path(__file__).parents[1] / "fixtures" / "dedupe_pairs.yaml").read_text())


def classify(embedder, threshold, a, b):
    """Runs the production decision (discovery.service.classify_pair) with production defaults."""
    cfg = DedupeConfig(embedder, threshold, Settings().near_exact_threshold)
    va, vb = embedder.embed([a, b])
    return classify_pair(normalize_title(a), normalize_title(b), float(np.dot(va, vb)), cfg) is not None


def metrics(embedder, threshold):
    tp = sum(classify(embedder, threshold, a, b) for a, b in PAIRS["duplicates"])
    fp = sum(classify(embedder, threshold, a, b) for a, b in PAIRS["distinct"])
    fn = len(PAIRS["duplicates"]) - tp
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn)
    return precision, recall


def test_fixture_size():
    assert len(PAIRS["duplicates"]) + len(PAIRS["distinct"]) == 60


def test_lexical_embedder_meets_targets():
    emb = LexicalEmbedder()
    p, r = metrics(emb, emb.default_threshold)
    print(f"lexical: precision={p:.3f} recall={r:.3f}")
    assert p >= 0.9
    assert r >= 0.8


@pytest.mark.requires_model
def test_semantic_model_meets_targets():
    pytest.importorskip("fastembed")
    from mediaforge.media.adapters.embeddings import FastEmbedEmbedder

    try:
        emb = FastEmbedEmbedder()
    except Exception as e:  # model download blocked
        pytest.skip(f"embedding model unavailable: {e}")
    p, r = metrics(emb, emb.default_threshold)
    print(f"fastembed: precision={p:.3f} recall={r:.3f}")
    assert p >= 0.9
    assert r >= 0.8
