from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

from django.core import mail
from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase, override_settings

from . import services
from .models import Account, Order, Product
from .parallel import run_parallel


class StoreTests(TransactionTestCase):
    def setUp(self):
        self.p = Product.objects.create(name="Тауар", stock=10)

    def check_safe(self, fn):
        result = run_parallel(fn, self.p.pk, buyers=40, threads=10, delay=0.001)
        self.p.refresh_from_db()
        self.assertEqual((self.p.stock, Order.objects.count(), result["ok"]), (0, 10, 10))
        self.assertEqual(result["sold_out"], 30)

    def test_f_expression(self):
        self.check_safe(services.buy_f)

    def test_lab_orders_store_product_snapshot(self):
        Product.objects.filter(pk=self.p.pk).update(price=12500)
        for fn in (services.buy_naive, services.buy_f, services.buy_locked, services.buy_optimistic):
            order = fn(self.p.pk, delay=0)
            self.assertEqual((order.product_name, order.quantity, order.unit_price),
                             (self.p.name, 1, 12500))

    def test_select_for_update(self):
        self.check_safe(services.buy_locked)

    def test_optimistic(self):
        self.check_safe(services.buy_optimistic)

    def check_lost_update(self, fn):
        gate = Barrier(2, timeout=10)

        def worker():
            try:
                fn(self.p.pk, delay=0, after_read=gate.wait)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            for future in futures:
                future.result(timeout=20)
        self.p.refresh_from_db()
        self.assertEqual((self.p.stock, Order.objects.count()), (9, 2))

    def test_naive_loses_updates(self):
        self.check_lost_update(services.buy_naive)

    def test_atomic_without_lock_loses_updates(self):
        self.check_lost_update(services.buy_unlocked)

    def test_transfer_rollback_on_error(self):
        a = Account.objects.create(owner="Әру", balance=70)
        b = Account.objects.create(owner="Бек", balance=80)
        with self.assertRaises(IntegrityError):
            services.transfer(a.pk, b.pk, 500)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.balance, b.balance), (70, 80))

    def test_opposite_transfers_no_deadlock(self):
        a = Account.objects.create(owner="Әру", balance=1000)
        b = Account.objects.create(owner="Бек", balance=1000)
        gate = Barrier(2, timeout=10)

        def worker(src, dst):
            try:
                gate.wait()
                for _ in range(30):
                    services.transfer(src, dst, 1)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, a.pk, b.pk), pool.submit(worker, b.pk, a.pk)]
            for future in futures:
                future.result(timeout=30)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.balance, b.balance), (1000, 1000))

    def test_savepoint(self):
        a = Account.objects.create(owner="Әру", balance=100)
        with transaction.atomic():
            Account.objects.filter(pk=a.pk).update(balance=70)
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    Account.objects.filter(pk=a.pk).update(balance=-1)
        a.refresh_from_db()
        self.assertEqual(a.balance, 70)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_only_after_commit(self):
        with transaction.atomic():
            services.buy_f(self.p.pk, delay=0, email="buyer@example.com")
            self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(len(mail.outbox), 1)
        with self.assertRaises(ValueError):
            with transaction.atomic():
                services.buy_f(self.p.pk, delay=0, email="buyer@example.com")
                raise ValueError
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Order.objects.count(), 1)

    def test_order_failure_rolls_back_stock(self):
        for fn in (services.buy_f, services.buy_locked, services.buy_optimistic):
            with patch("store.services.Order.objects.create", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    fn(self.p.pk, delay=0)
            self.p.refresh_from_db()
            self.assertEqual((self.p.stock, self.p.version), (10, 0))

    def test_nowait_and_skip_locked(self):
        ready, release = Event(), Event()

        def hold():
            try:
                with transaction.atomic():
                    Product.objects.select_for_update().get(pk=self.p.pk)
                    ready.set()
                    if not release.wait(timeout=10):
                        raise TimeoutError("Құлыпты босату сигналы келмеді")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(hold)
            try:
                self.assertTrue(ready.wait(timeout=10))
                for kwargs in ({"nowait": True}, {"skip_locked": True}):
                    with self.assertRaises(services.Busy):
                        services.buy_locked(self.p.pk, delay=0, **kwargs)
            finally:
                release.set()
            future.result(timeout=15)
        self.assertEqual(Order.objects.count(), 0)

    def test_http_conflict_and_validation(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("api_admin", is_staff=True))
        self.assertEqual(self.client.get(f"/buy/{self.p.pk}/").status_code, 405)
        self.assertEqual(self.client.post(f"/buy-opt/{self.p.pk}/").status_code, 400)
        response = self.client.post(f"/buy-opt/{self.p.pk}/", {"version": 0})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.post(f"/buy-opt/{self.p.pk}/", {"version": 0}).status_code, 409)
        Product.objects.filter(pk=self.p.pk).update(stock=0)
        self.assertEqual(self.client.post(f"/buy/{self.p.pk}/").status_code, 409)
        self.assertEqual(self.client.post("/buy/999999/").status_code, 404)
        self.assertContains(self.client.get("/"), "qadam")
