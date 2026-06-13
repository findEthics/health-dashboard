import asyncio
import os

from huggingface_hub import InferenceClient

_client: InferenceClient | None = None


def _get_client() -> InferenceClient | None:
    token = os.getenv("HF_API_TOKEN")
    if not token:
        return None
    global _client
    if _client is None:
        _client = InferenceClient(token=token)
    return _client


async def generate_embedding(text: str) -> list[float] | None:
    try:
        client = _get_client()
        if client is None:
            return None
        import numpy as np
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: client.feature_extraction(
                text, model="sentence-transformers/all-MiniLM-L6-v2"
            ),
        )
        arr = np.array(result, dtype=float)
        # Mean-pool token embeddings if 2D (tokens × dims), otherwise already (dims,)
        if arr.ndim == 2:
            arr = arr.mean(axis=0)
        return arr.tolist()
    except Exception:
        return None
