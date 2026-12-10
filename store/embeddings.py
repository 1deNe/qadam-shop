from functools import lru_cache
from django.conf import settings


@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(settings.EMBEDDING_MODEL, device='cpu',
                               cache_folder=str(settings.EMBEDDING_CACHE))


def embed(texts, kind='passage'):
    if kind not in ('passage', 'query'):
        raise ValueError('Unknown embedding kind')
    single = isinstance(texts, str)
    texts = [texts] if single else list(texts)
    if not texts:
        return []
    vectors = get_model().encode([f'{kind}: {t}' for t in texts],
        normalize_embeddings=True, batch_size=16, show_progress_bar=False)
    return vectors[0].tolist() if single else vectors.tolist()
