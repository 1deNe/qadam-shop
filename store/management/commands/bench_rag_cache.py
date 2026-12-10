import json
from statistics import mean
from time import perf_counter
from uuid import uuid4

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from store.rag import answer, retrieve_chunks
from store.rag_cache import redis_client
from .eval_rag import QUESTIONS


class Command(BaseCommand):
    help = "Compare the same ten RAG requests with and without Upstash Redis."

    def handle(self, *args, **options):
        if not settings.REDIS_URL or not settings.QDRANT_URL or not settings.QDRANT_API_KEY:
            raise CommandError("Redis and Qdrant Cloud must be configured.")
        redis_client(settings.REDIS_URL).ping()
        retrieve_chunks(QUESTIONS[0])
        namespace = f"qadam:rag:benchmark:{uuid4().hex}"
        results = {}
        for mode, url in (("uncached", ""), ("cached", settings.REDIS_URL)):
            rows = []
            with override_settings(REDIS_URL=url, RAG_CACHE_NAMESPACE=namespace):
                for question in QUESTIONS * 2:
                    started = perf_counter()
                    result = answer(question)
                    rows.append({
                        "question": question,
                        "ms": round((perf_counter() - started) * 1000, 2),
                        "cache_hit": result["cache_hit"],
                        "llm_called": result["llm_called"],
                        "usage": result["usage"],
                    })
            results[mode] = {
                "mean_ms": round(mean(row["ms"] for row in rows), 2),
                "hits": sum(row["cache_hit"] for row in rows),
                "llm_calls": sum(row["llm_called"] for row in rows),
                "tokens": sum(row["usage"].get("total_tokens", 0) for row in rows),
                "rows": rows,
            }
            self.stdout.write(f"{mode}: " + json.dumps({k: v for k, v in results[mode].items() if k != "rows"}))
        output = settings.BASE_DIR / "results_lab14"
        output.mkdir(exist_ok=True)
        (output / "redis_benchmark.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if results["cached"]["hits"] != len(QUESTIONS):
            raise CommandError("Expected five cache hits. See the benchmark results.")
