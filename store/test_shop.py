from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from io import StringIO
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase

from . import services
from .models import Account, Category, Favorite, Product, Profile, Purchase, Review, WalletEntry


DETAILS = {"full_name": "Сатып алушы", "email": "buyer@example.com", "phone": "+7 700 123 45 67",
           "city": "Қызылорда", "address": "Абай 10", "note": "", "payment": "wallet"}


class ShopTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Аудио", slug="audio", icon="♫")
        cls.p = Product.objects.create(name="Sony Sound", category=cls.category, brand="Sony", stock=5,
                                       price=10000, old_price=12000, featured=True,
                                       image_url="/static/store/images/headphones.jpg", description="Таза дыбыс")
        cls.p2 = Product.objects.create(name="JBL Tune", category=cls.category, brand="JBL", stock=2, price=20000)
        cls.user = User.objects.create_user("buyer", "buyer@example.com", "Strong!Password837", first_name="Ару")
        cls.other = User.objects.create_user("other", "other@example.com", "Strong!Password837")
        cls.staff = User.objects.create_user("manager", "manager@example.com", "Strong!Password837", is_staff=True, is_superuser=True)
        for user in (cls.user, cls.other, cls.staff):
            Profile.objects.create(user=user, phone=DETAILS["phone"], city=DETAILS["city"], address=DETAILS["address"])
            Account.objects.create(user=user, owner=user.username, balance=300000)

    def login(self):
        self.client.force_login(self.user)

    def test_all_public_pages_render(self):
        for url in ("/", "/catalog/", f"/product/{self.p.pk}/", "/cart/", "/login/", "/register/",
                    "/info/about/", "/info/delivery/", "/info/contacts/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/info/unknown/").status_code, 404)

    def test_all_account_pages_render(self):
        self.login()
        for url in ("/account/", "/account/profile/", "/account/transfer/", "/orders/", "/favorites/", "/password/change/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_registration_and_unique_email(self):
        data = {"username": "newbuyer", "first_name": "Бек", "email": "new@example.com",
                "password1": "Unique!Pass3947", "password2": "Unique!Pass3947"}
        self.assertRedirects(self.client.post("/register/", data), "/account/")
        new = User.objects.get(username="newbuyer")
        self.assertTrue(new.check_password(data["password1"]))
        self.assertFalse(new.is_staff)
        self.assertEqual(new.wallet.balance, 300000)
        self.assertEqual(new.wallet.entries.count(), 1)
        self.client.logout()
        data.update(username="duplicate", email="NEW@example.com")
        self.assertContains(self.client.post("/register/", data), "Бұл поштаға тіркелген")
        self.assertFalse(User.objects.filter(username="duplicate").exists())

    def test_login_logout_and_password_change(self):
        self.assertContains(self.client.post("/login/", {"username": "buyer", "password": "wrong"}), "Логин немесе құпиясөз дұрыс емес")
        self.assertRedirects(self.client.post("/login/", {"username": "buyer", "password": "Strong!Password837"}), "/account/")
        self.assertRedirects(self.client.post("/password/change/", {"old_password": "Strong!Password837",
            "new_password1": "Changed!Password529", "new_password2": "Changed!Password529"}), "/account/")
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertRedirects(self.client.post("/logout/"), "/")
        self.assertTrue(self.client.login(username="buyer", password="Changed!Password529"))

    def test_catalog_search_filters_and_sort(self):
        self.assertContains(self.client.get("/catalog/?q=Sony"), "Sony Sound")
        self.assertNotContains(self.client.get("/catalog/?q=Sony"), "JBL Tune")
        self.assertNotContains(self.client.get("/catalog/?min_price=15000"), "Sony Sound")
        self.assertNotContains(self.client.get("/catalog/?brand=JBL"), "Sony Sound")
        response = self.client.get("/catalog/?sort=price_desc&category=audio")
        self.assertEqual(list(response.context["page_obj"]), [self.p2, self.p])
        self.assertEqual(self.client.get("/catalog/?min_price=NaN&max_price=no&page=bad").status_code, 200)

    def test_cart_add_update_remove_and_stock_validation(self):
        self.client.post(f"/cart/add/{self.p.pk}/", {"quantity": 2})
        self.assertEqual(self.client.session["cart"][str(self.p.pk)], 2)
        self.client.post(f"/cart/add/{self.p.pk}/", {"quantity": 99})
        self.assertEqual(self.client.session["cart"][str(self.p.pk)], 2)
        self.client.post(f"/cart/update/{self.p.pk}/", {"quantity": 3})
        self.assertContains(self.client.get("/cart/"), "30 000 ₸")
        self.client.post(f"/cart/update/{self.p.pk}/", {"remove": 1})
        self.assertEqual(self.client.session["cart"], {})

    def test_external_redirect_is_rejected(self):
        response = self.client.post(f"/cart/add/{self.p.pk}/", {"next": "https://evil.example"})
        self.assertEqual(response.url, "/catalog/")

    def test_checkout_and_duplicate_post(self):
        self.login()
        self.client.post(f"/cart/add/{self.p.pk}/", {"quantity": 2})
        self.client.post(f"/cart/add/{self.p2.pk}/", {"quantity": 1})
        response = self.client.get("/checkout/")
        token = response.context["checkout_token"]
        response = self.client.post("/checkout/", {**DETAILS, "checkout_token": token})
        purchase = Purchase.objects.get(user=self.user)
        self.assertRedirects(response, f"/orders/{purchase.pk}/")
        self.assertEqual(purchase.total, 42000)
        self.assertEqual(purchase.items.count(), 2)
        self.p.refresh_from_db()
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.p.stock, 3)
        self.assertEqual(self.user.wallet.balance, 258000)
        self.client.post("/checkout/", {**DETAILS, "checkout_token": token})
        self.assertEqual(Purchase.objects.count(), 1)
        self.assertEqual(self.client.get(f"/orders/{purchase.pk}/").status_code, 200)

    def test_insufficient_balance_rolls_back_entire_cart(self):
        Account.objects.filter(user=self.user).update(balance=1)
        with self.assertRaises(ValueError):
            services.checkout(self.user, {str(self.p.pk): 1, str(self.p2.pk): 1}, DETAILS)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 5)
        self.assertEqual(Purchase.objects.count(), 0)

    def test_stock_conflict_rolls_back_entire_cart(self):
        with self.assertRaises(services.OutOfStock):
            services.checkout(self.user, {str(self.p.pk): 1, str(self.p2.pk): 3}, DETAILS)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 5)
        self.assertEqual(Purchase.objects.count(), 0)

    def test_cancel_restores_balance_and_stock_once(self):
        self.login()
        purchase = services.checkout(self.user, {str(self.p.pk): 2}, DETAILS)
        self.client.post(f"/orders/{purchase.pk}/cancel/")
        purchase.refresh_from_db()
        self.p.refresh_from_db()
        self.user.wallet.refresh_from_db()
        self.assertEqual((purchase.status, self.p.stock, self.user.wallet.balance), ("cancelled", 5, 300000))
        self.client.post(f"/orders/{purchase.pk}/cancel/")
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 5)

    def test_cod_payment_and_shipped_cancellation(self):
        purchase = services.checkout(self.user, {str(self.p.pk): 1}, {**DETAILS, "payment": "cod"})
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, 300000)
        purchase.status = "shipped"
        purchase.save()
        with self.assertRaises(ValueError):
            services.cancel_purchase(purchase.pk, self.user)

    def test_order_ownership_and_admin_access(self):
        purchase = services.checkout(self.other, {str(self.p.pk): 1}, DETAILS)
        self.login()
        self.assertEqual(self.client.get(f"/orders/{purchase.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/orders/{purchase.pk}/cancel/").status_code, 404)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.get("/lab/").status_code, 302)
        self.assertEqual(self.client.post(f"/buy/{self.p.pk}/").status_code, 302)
        self.client.force_login(self.staff)
        for url in ("/admin/", "/admin/store/product/", "/admin/store/purchase/", "/admin/auth/user/", "/lab/"):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_favorites_toggle(self):
        self.login()
        self.client.post(f"/favorites/{self.p.pk}/")
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)
        self.assertContains(self.client.get("/favorites/"), self.p.name)
        self.client.post(f"/favorites/{self.p.pk}/")
        self.assertEqual(Favorite.objects.count(), 0)

    def test_review_create_update_and_validation(self):
        self.login()
        self.client.post(f"/product/{self.p.pk}/review/", {"rating": 5, "text": "Өте жақсы тауар"})
        self.assertContains(self.client.get(f"/product/{self.p.pk}/"), "Өте жақсы тауар")
        self.client.post(f"/product/{self.p.pk}/review/", {"rating": 4, "text": "Жаңартылған пікір"})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.get().rating, 4)
        self.client.post(f"/product/{self.p.pk}/review/", {"rating": 8, "text": "Жарамсыз"})
        self.assertEqual(Review.objects.get().rating, 4)

    def test_profile_update_and_wallet_transfer(self):
        self.login()
        self.client.post("/account/profile/", {"first_name": "Ару", "last_name": "Бек", "phone": "+77001234567",
                                             "city": "Алматы", "address": "Абай 12"})
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.city, "Алматы")
        self.client.post("/account/transfer/", {"username": "other", "amount": "1000"})
        self.user.wallet.refresh_from_db()
        self.other.wallet.refresh_from_db()
        self.assertEqual((self.user.wallet.balance, self.other.wallet.balance), (299000, 301000))
        self.assertContains(self.client.post("/account/transfer/", {"username": "other", "amount": "999999"}), "қаражат жеткіліксіз")

    def test_csrf_and_login_required(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(f"/cart/add/{self.p.pk}/").status_code, 403)
        for url in ("/account/", "/orders/", "/checkout/", "/favorites/"):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_seed_is_repeatable_and_preserves_stock(self):
        stream = StringIO()
        with patch.dict("os.environ", {"SHOP_ADMIN_PASSWORD": "OnlyForTests!837"}):
            call_command("seed_shop", stdout=stream)
        product = Product.objects.get(name="Apple MacBook Air 13")
        product.stock = 3
        product.save()
        call_command("seed_shop", stdout=stream)
        product.refresh_from_db()
        self.assertEqual(product.stock, 3)
        self.assertEqual(Product.objects.filter(category__isnull=False).count(), 38)
        self.assertEqual(Category.objects.count(), 6)


class CheckoutConcurrencyTests(TransactionTestCase):
    def test_two_buyers_last_unit_and_repeated_token(self):
        p = Product.objects.create(name="Соңғы тауар", stock=1, price=10000)
        users = [User.objects.create_user(f"buyer{i}") for i in range(2)]
        for user in users:
            Account.objects.create(user=user, owner=user.username, balance=300000)
        barrier = Barrier(2, timeout=10)

        def worker(user):
            try:
                barrier.wait()
                try:
                    services.checkout(user, {str(p.pk): 1}, DETAILS)
                    return "ok"
                except services.OutOfStock:
                    return "sold_out"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, users))
        self.assertCountEqual(results, ["ok", "sold_out"])
        p.refresh_from_db()
        self.assertEqual((p.stock, Purchase.objects.count()), (0, 1))

    def test_same_token_concurrent_checkout_is_idempotent(self):
        p = Product.objects.create(name="Тауар", stock=10, price=10000)
        user = User.objects.create_user("buyer")
        Account.objects.create(user=user, owner="buyer", balance=300000)
        token, barrier = str(uuid4()), Barrier(2, timeout=10)

        def worker(_):
            try:
                barrier.wait()
                purchase, _ = services.checkout_once(user, {str(p.pk): 1}, DETAILS, token)
                return purchase.pk
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, range(2)))
        self.assertEqual(results[0], results[1])
        p.refresh_from_db()
        self.assertEqual((p.stock, Purchase.objects.count()), (9, 1))
