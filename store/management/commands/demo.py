from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import IntegrityError, OperationalError, connection, connections, transaction
from store.models import Account, Product
from store.services import transfer


class Command(BaseCommand):
    help = "atomic, autocommit, savepoint, on_commit және оқшаулауды көрсету."

    def handle(self, *args, **options):
        a = Account.objects.create(owner="Әру (demo)", balance=100)
        b = Account.objects.create(owner="Бек (demo)", balance=50)

        def balances():
            return list(Account.objects.filter(pk__in=[a.pk, b.pk])
                        .order_by("pk").values_list("owner", "balance"))

        transfer(a.pk, b.pk, 30)
        self.stdout.write(f"1) 30 аударылды: {balances()}")
        try:
            transfer(a.pk, b.pk, 500)
        except IntegrityError:
            self.stdout.write(f"500: ROLLBACK: {balances()}")
        try:
            b.refresh_from_db()
            b.balance += 500
            b.save(update_fields=["balance"])
            a.balance = Decimal("-430")
            a.save(update_fields=["balance"])
        except IntegrityError:
            self.stdout.write(f"2) Autocommit қатесі: {balances()}")
        # Тек осы демонстрация жасаған шотты қалпына келтіру.
        Account.objects.filter(pk=b.pk).update(balance=80)
        with transaction.atomic():
            Account.objects.filter(pk=a.pk).update(balance=0)
            try:
                with transaction.atomic():
                    Account.objects.filter(pk=a.pk).update(balance=-1)
            except IntegrityError:
                self.stdout.write("3) Ішкі SAVEPOINT кері қайтарылды")
        self.stdout.write(f"Сыртқы өзгеріс сақталды: {balances()}")
        events = []
        with transaction.atomic():
            transaction.on_commit(lambda: events.append("хат жіберілді"))
            self.stdout.write(f"4) Блок ішінде: {events}")
        self.stdout.write(f"COMMIT кейін: {events}")
        try:
            with transaction.atomic():
                transaction.on_commit(lambda: events.append("болмауы тиіс"))
                raise ValueError
        except ValueError:
            pass
        self.stdout.write(f"ROLLBACK кейін: {events}")
        for level in ("READ COMMITTED", "REPEATABLE READ"):
            p = Product.objects.create(name=f"demo: {level}", stock=10)

            def update_other():
                try:
                    Product.objects.filter(pk=p.pk).update(stock=7)
                finally:
                    connections.close_all()

            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(f"SET TRANSACTION ISOLATION LEVEL {level}")
                    first = Product.objects.get(pk=p.pk).stock
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        pool.submit(update_other).result(timeout=20)
                    second = Product.objects.get(pk=p.pk).stock
                    self.stdout.write(f"5) {level}: {first} -> {second}")
                    Product.objects.filter(pk=p.pk).update(stock=second - 1)
                self.stdout.write("Жазу сәтті")
            except OperationalError as exc:
                if getattr(exc.__cause__, "sqlstate", None) != "40001":
                    raise
                self.stdout.write("SerializationFailure: ескі snapshot арқылы жазуға болмайды")
            finally:
                p.delete()
        Product.objects.get_or_create(name="Ноутбук", defaults={"stock": 10})
