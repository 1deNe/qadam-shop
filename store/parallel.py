from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter

from django.db import connections
from . import services


def run_parallel(fn, product_id, buyers=100, threads=20, **kwargs):
    gate = Barrier(min(buyers, threads), timeout=20)

    def worker(i):
        try:
            if i < min(buyers, threads):
                gate.wait()
            fn(product_id, **kwargs)
            return "ok"
        except services.OutOfStock:
            return "sold_out"
        except services.Conflict:
            return "conflict"
        finally:
            connections.close_all()

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as pool:
        outcomes = list(pool.map(worker, range(buyers)))
    return {"ok": outcomes.count("ok"), "sold_out": outcomes.count("sold_out"),
            "conflict": outcomes.count("conflict"),
            "seconds": round(perf_counter() - started, 3)}
