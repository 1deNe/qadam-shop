from decimal import Decimal, InvalidOperation
from random import uniform
from time import sleep

from django.core.mail import send_mail
from django.db import OperationalError, transaction
from django.db.models import F

from .models import Account, Order, Product, Purchase, WalletEntry


class OutOfStock(Exception):
    pass


class Conflict(Exception):
    pass


class Busy(Conflict):
    pass


@transaction.atomic
def top_up(account_id, amount, token):
    amount = Decimal(str(amount))
    if (not amount.is_finite() or not Decimal('1') <= amount <= Decimal('1000000')
            or amount != amount.quantize(Decimal('0.01'))):
        raise ValueError('Сома 1–1 000 000 ₸ аралығында болуы керек.')
    account = Account.objects.select_for_update().get(pk=account_id)
    existing = WalletEntry.objects.filter(topup_token=token).first()
    if existing:
        if existing.account_id != account_id:
            raise ValueError('Толтыру сұранысы жарамсыз.')
        return False
    if account.balance + amount > Decimal('9999999999.99'):
        raise ValueError('Баланс шегінен асып кетті.')
    account.balance += amount
    account.save(update_fields=['balance'])
    WalletEntry.objects.create(account=account, amount=amount, topup_token=token,
                               description='Оқу балансын толтыру')
    return True


@transaction.atomic
def transfer(from_id, to_id, amount):
    try:
        amount = Decimal(str(amount))
    except InvalidOperation as exc:
        raise ValueError("Сома дұрыс емес") from exc
    if (not amount.is_finite() or amount <= 0
            or amount != amount.quantize(Decimal("0.01")) or from_id == to_id):
        raise ValueError("Оң соманы және екі бөлек шотты көрсетіңіз")
    accounts = {a.pk: a for a in Account.objects.select_for_update()
                .filter(pk__in=[from_id, to_id]).order_by("pk")}
    if len(accounts) != 2:
        raise Account.DoesNotExist("Шот табылмады")
    # Екінші жазуда қате шықса, бірінші жазу да кері қайтады.
    dst, src = accounts[to_id], accounts[from_id]
    dst.balance += amount
    dst.save(update_fields=["balance"])
    src.balance -= amount
    src.save(update_fields=["balance"])


def _order(product_id, email=""):
    product = Product.objects.only("name", "price").get(pk=product_id)
    order = Order.objects.create(product_id=product_id, email=email,
                                 product_name=product.name, quantity=1,
                                 unit_price=product.price)
    if email:
        transaction.on_commit(lambda: send_receipt(order.pk, email))
    return order


def send_receipt(order_id, email):
    send_mail("Тапсырыс қабылданды", f"№{order_id} тапсырыс сақталды.",
              None, [email])


def buy_naive(product_id, delay=0.01, email="", after_read=None):
    """Әдейі қате нұсқа: жоғалған жаңартуды көрсету үшін."""
    p = Product.objects.get(pk=product_id)
    if after_read:
        after_read()
    if p.stock < 1:
        raise OutOfStock
    sleep(delay)
    p.stock -= 1
    p.save(update_fields=["stock"])
    return _order(product_id, email)


@transaction.atomic
def buy_f(product_id, delay=0.01, email=""):
    sleep(delay)
    updated = Product.objects.filter(pk=product_id, stock__gte=1).update(
        stock=F("stock") - 1, version=F("version") + 1)
    if not updated:
        raise OutOfStock
    return _order(product_id, email)


@transaction.atomic
def buy_locked(product_id, delay=0.01, email="", nowait=False, skip_locked=False):
    if nowait and skip_locked:
        raise ValueError("nowait пен skip_locked бірге қолданылмайды")
    try:
        p = Product.objects.select_for_update(
            nowait=nowait, skip_locked=skip_locked).filter(pk=product_id).first()
    except OperationalError as exc:
        if getattr(exc.__cause__, "sqlstate", None) == "55P03":
            raise Busy("Тауарды басқа транзакция өңдеп жатыр") from exc
        raise
    if p is None:
        if skip_locked:
            raise Busy("Құлыпталған тауар өткізіліп жіберілді")
        raise Product.DoesNotExist
    if p.stock < 1:
        raise OutOfStock
    sleep(delay)
    p.stock -= 1
    p.version += 1
    p.save(update_fields=["stock", "version"])
    return _order(product_id, email)


def buy_optimistic(product_id, delay=0.01, email="", expected_version=None,
                   max_attempts=100, on_conflict=None):
    for attempt in range(max_attempts):
        p = Product.objects.get(pk=product_id)
        if expected_version is not None and p.version != expected_version:
            raise Conflict("Деректер өзгерді, бетті жаңартыңыз")
        if p.stock < 1:
            raise OutOfStock
        sleep(delay)
        with transaction.atomic():
            updated = Product.objects.filter(
                pk=product_id, version=p.version, stock__gte=1).update(
                    stock=F("stock") - 1, version=F("version") + 1)
            if updated:
                return _order(product_id, email)
        if on_conflict:
            on_conflict()
        if expected_version is not None:
            raise Conflict("Деректер өзгерді, бетті жаңартыңыз")
        sleep(uniform(0.001, min(0.05, 0.002 * (attempt + 1))))
    raise Conflict("Қайталау шегі аяқталды")


@transaction.atomic
def buy_unlocked(product_id, delay=0.01, email="", after_read=None):
    """Тәжірибе: atomic бар, бірақ select_for_update алынып тасталған."""
    return buy_naive(product_id, delay, email, after_read)


@transaction.atomic
def checkout_once(user, cart, details, token):
    wallet = Account.objects.select_for_update().get(user=user)
    existing = Purchase.objects.filter(checkout_token=token, user=user).first()
    if existing:
        return existing, False
    return checkout(user, cart, details, token), True


@transaction.atomic
def checkout(user, cart, details, token=None):
    """Барлық тауар мен төлем бір транзакцияда, бірдей құлыптау ретімен."""
    wallet = Account.objects.select_for_update().get(user=user)
    quantities = {int(key): int(value) for key, value in cart.items()}
    if not quantities or any(q < 1 or q > 99 for q in quantities.values()):
        raise ValueError("Себет бос немесе тауар саны дұрыс емес.")
    products = list(Product.objects.select_for_update().filter(
        pk__in=quantities, active=True).order_by("pk"))
    if len(products) != len(quantities):
        raise ValueError("Себеттегі кейбір тауарлар сатылымнан алынды.")
    subtotal = Decimal("0")
    for p in products:
        if p.stock < quantities[p.pk]:
            raise OutOfStock(f"{p.name}: қоймада {p.stock} дана қалды.")
        subtotal += p.price * quantities[p.pk]
    delivery = Decimal("0") if subtotal >= 100000 else Decimal("2000")
    total = subtotal + delivery
    if details["payment"] == "wallet" and wallet.balance < total:
        raise ValueError("Оқу балансында қаражат жеткіліксіз. Басқа төлем тәсілін таңдаңыз.")
    purchase = Purchase.objects.create(user=user, total=total, delivery_fee=delivery, checkout_token=token, **details)
    if purchase.payment == "wallet":
        wallet.balance -= total
        wallet.save(update_fields=["balance"])
        WalletEntry.objects.create(account=wallet, amount=-total, description=f"№{purchase.pk} тапсырыс")
    for p in products:
        qty = quantities[p.pk]
        p.stock -= qty
        p.version += 1
        p.save(update_fields=["stock", "version"])
        Order.objects.create(purchase=purchase, product=p, product_name=p.name,
                             quantity=qty, unit_price=p.price, email=purchase.email)
    transaction.on_commit(lambda: send_receipt(purchase.pk, purchase.email))
    return purchase


@transaction.atomic
def cancel_purchase(purchase_id, user=None):
    query = Purchase.objects.select_for_update()
    if user is not None:
        query = query.filter(user=user)
    purchase = query.get(pk=purchase_id)
    if not purchase.can_cancel:
        raise ValueError("Бұл тапсырыстан бас тарту мүмкін емес.")
    wallet = Account.objects.select_for_update().get(user_id=purchase.user_id)
    items = list(purchase.items.all())
    products = {p.pk: p for p in Product.objects.select_for_update().filter(
        pk__in=[item.product_id for item in items]).order_by("pk")}
    for item in items:
        p = products[item.product_id]
        p.stock += item.quantity
        p.version += 1
        p.save(update_fields=["stock", "version"])
    if purchase.payment == "wallet":
        wallet.balance += purchase.total
        wallet.save(update_fields=["balance"])
        WalletEntry.objects.create(account=wallet, amount=purchase.total,
                                   description=f"№{purchase.pk} тапсырыс: қайтарым")
    purchase.status = "cancelled"
    purchase.save(update_fields=["status"])
    return purchase
