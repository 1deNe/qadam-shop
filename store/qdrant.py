from urllib.parse import urlsplit

import httpx
from django.conf import settings


COLLECTION = "/collections/qadam_chunks"


def client():
    url = urlsplit(settings.QDRANT_URL)
    if url.scheme != "https" or not (url.hostname or "").endswith(".cloud.qdrant.io"):
        raise ValueError("QDRANT_URL must be an HTTPS Qdrant Cloud endpoint.")
    if not settings.QDRANT_API_KEY:
        raise ValueError("QDRANT_API_KEY is required.")
    return httpx.Client(base_url=settings.QDRANT_URL,
                        headers={"api-key": settings.QDRANT_API_KEY}, timeout=15)


def query(vector, k):
    with client() as connection:
        response = connection.post(f"{COLLECTION}/points/query", json={
            "query": vector, "limit": k, "with_payload": False,
        })
        response.raise_for_status()
    return response.json()["result"]["points"]
