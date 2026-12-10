from functools import partial
from threading import Lock
from django.core.management.base import BaseCommand, CommandError
from store import services
from store.models import Order, Product
from store.parallel import run_parallel


class Command(BaseCommand):
    help = "Сатып алу тәсілдерін салыстыру (тек жаңа тәжірибелік тауарлар)."

    def add_arguments(self, parser):
        parser.add_argument("--buyers", type=int, default=100)
        parser.add_argument("--stock", type=int, default=100)
        parser.add_argument("--threads", type=int, default=20)
        parser.add_argument("--delay", type=float, default=0.01)
        parser.add_argument("--extended", action="store_true")

    def handle(self, *args, **opts):
        if min(opts["buyers"], opts["threads"]) < 1 or opts["stock"] < 0 or opts["delay"] < 0:
            raise CommandError("buyers/threads > 0, stock/delay >= 0 болуы тиіс")
        methods = [("naive", services.buy_naive), ("F()", services.buy_f),
                   ("locked", services.buy_locked), ("optimistic", services.buy_optimistic)]
        if opts["extended"]:
            methods += [("atomic, no lock", services.buy_unlocked),
                        ("nowait", partial(services.buy_locked, nowait=True)),
                        ("skip_locked", partial(services.buy_locked, skip_locked=True))]
        self.stdout.write("| Тәсіл | Ағын | Сәтті | Таусылды | Қақтығыс | Қалдық | Жоғалған | Қайталау | Секунд |")
        self.stdout.write("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for label, fn in methods:
            p = Product.objects.create(name=f"race: {label}", stock=opts["stock"])
            retries = [0]
            mutex = Lock()

            def increment():
                with mutex:
                    retries[0] += 1

            extra = {"on_conflict": increment} if label == "optimistic" else {}
            try:
                result = run_parallel(fn, p.pk, opts["buyers"], opts["threads"],
                                      delay=opts["delay"], **extra)
                p.refresh_from_db()
                orders = Order.objects.filter(product=p).count()
                lost = orders - (opts["stock"] - p.stock)
                self.stdout.write(f"| {label} | {opts['threads']} | {orders} | {result['sold_out']} | "
                                  f"{result['conflict']} | {p.stock} | {lost} | {retries[0]} | {result['seconds']} |")
            finally:
                Order.objects.filter(product=p).delete()
                p.delete()
