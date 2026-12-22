"""Text embeddings computed locally with ONNX."""

from collections.abc import Iterable
from typing import Protocol

import numpy as np
from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType
from numpy.typing import NDArray

Vector = NDArray[np.float32]
E5_SMALL = "intfloat/multilingual-e5-small"


class Embedder(Protocol):
    name: str
    dim: int

    def passages(self, texts: Iterable[str]) -> list[Vector]: ...

    def query(self, text: str) -> Vector: ...


class E5Embedder:
    """E5 models expect a prefix that tells questions from documents."""

    def __init__(self, name: str = E5_SMALL, cache: str | None = None) -> None:
        known = {str(m["model"]) for m in TextEmbedding.list_supported_models()}
        if name == E5_SMALL and name not in known:
            TextEmbedding.add_custom_model(
                model=name,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=name),
                dim=384,
            )
        self.name = name
        self._model = TextEmbedding(name, cache_dir=cache)
        self.dim = len(self.query("test"))

    def passages(self, texts: Iterable[str]) -> list[Vector]:
        return self._embed([f"passage: {text}" for text in texts])

    def query(self, text: str) -> Vector:
        return self._embed([f"query: {text}"])[0]

    def _embed(self, texts: list[str]) -> list[Vector]:
        return [v.astype(np.float32) for v in self._model.embed(texts, batch_size=16)]
