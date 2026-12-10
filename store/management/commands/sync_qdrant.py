from django.core.management.base import BaseCommand, CommandError
from django.db import connection
import httpx

from store.models import Chunk
from store.qdrant import COLLECTION, client


class Command(BaseCommand):
    help = "Upload the Neon RAG chunks to Qdrant Cloud and verify their IDs."

    def handle(self, *args, **options):
        if not connection.settings_dict["HOST"].endswith(".neon.tech"):
            raise CommandError("The source database must be Neon.")
        chunks = list(Chunk.objects.order_by("pk").values_list("pk", "embedding"))
        if not chunks or any(vector is None for _, vector in chunks):
            raise CommandError("Run embed_all before syncing Qdrant.")
        schema = {"size": Chunk._meta.get_field("embedding").dimensions, "distance": "Cosine"}
        points = [{"id": pk, "vector": [float(value) for value in vector]} for pk, vector in chunks]
        try:
            with client() as qdrant:
                info = qdrant.get(COLLECTION)
                if info.status_code == 404:
                    qdrant.put(COLLECTION, json={"vectors": schema}).raise_for_status()
                else:
                    info.raise_for_status()
                    vectors = info.json()["result"]["config"]["params"]["vectors"]
                    if any(vectors.get(key) != value for key, value in schema.items()):
                        raise CommandError("Qdrant collection uses a different vector schema.")
                qdrant.put(f"{COLLECTION}/points", params={"wait": "true"},
                           json={"points": points}).raise_for_status()
                ids = [pk for pk, _ in chunks]
                stored = qdrant.post(f"{COLLECTION}/points", json={
                    "ids": ids, "with_payload": False,
                }).raise_for_status().json()["result"]
                count = qdrant.post(f"{COLLECTION}/points/count", json={
                    "exact": True,
                }).raise_for_status().json()["result"]["count"]
        except httpx.HTTPStatusError as exc:
            raise CommandError(f"Qdrant returned HTTP {exc.response.status_code}.") from None
        except (httpx.RequestError, ValueError) as exc:
            raise CommandError(f"Qdrant connection failed ({type(exc).__name__}).") from None
        if {point["id"] for point in stored} != set(ids) or count != len(ids):
            raise CommandError("Neon and Qdrant chunk IDs differ.")
        self.stdout.write(self.style.SUCCESS(f"Verified {count} matching chunk IDs: {ids}"))
