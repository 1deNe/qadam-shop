from decimal import Decimal, InvalidOperation
from uuid import uuid4
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command
from django.core import signing
from io import StringIO
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q, Sum
from django.http import JsonResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from . import services
from .cart import cart_data
from .forms import CheckoutForm, ProfileForm, RegisterForm, ReviewForm, TransferForm
from .forms import TopUpForm
from .models import Account, Category, Favorite, Product, Profile, Purchase, Review, WalletEntry


def ensure_profile(user):
    Profile.objects.get_or_create(user=user)
    account, _ = Account.objects.get_or_create(user=user, defaults={"owner": (user.get_full_name() or user.username)[:100],
                                                                  "balance": 0})
    return account


def safe_back(request, fallback="catalog"):
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect(fallback)


def index(request):
    products = Product.objects.filter(active=True, category__isnull=False).select_related("category")
    return render(request, "store/index.html", {
        "featured": products.filter(featured=True)[:8], "new_products": products.order_by("-pk")[:4],
        "categories": Category.objects.annotate(product_count=Count("products", filter=Q(products__active=True))),
        "product_count": products.count()})


def catalog(request):
    products = Product.objects.filter(active=True, category__isnull=False).select_related("category")
    q = request.GET.get("q", "").strip()[:100]
    category, brand = request.GET.get("category", ""), request.GET.get("brand", "")
    if q:
        products = products.filter(Q(name__icontains=q) | Q(brand__icontains=q) | Q(description__icontains=q))
    selected_category = Category.objects.filter(slug=category).first() if category else None
    if category:
        products = products.filter(category__slug=category)
    if brand:
        products = products.filter(brand=brand)
    for key, lookup in [("min_price", "price__gte"), ("max_price", "price__lte")]:
        try:
            value = Decimal(request.GET.get(key, ""))
            if value.is_finite() and value >= 0:
                products = products.filter(**{lookup: value})
        except (InvalidOperation, ValueError):
            pass
    if request.GET.get("in_stock"):
        products = products.filter(stock__gt=0)
    sort = request.GET.get("sort", "popular")
    ordering = {"price_asc": "price", "price_desc": "-price", "new": "-pk", "popular": "-featured", "name": "name"}
    products = products.order_by(ordering.get(sort, "-featured"), "pk")
    return render(request, "store/catalog.html", {"page_obj": Paginator(products, 12).get_page(request.GET.get("page")),
        "q": q, "selected_category": selected_category, "selected_brand": brand,
        "brands": Product.objects.filter(active=True).exclude(brand="").values_list("brand", flat=True).distinct().order_by("brand"),
        "sort": sort, "result_count": products.count()})


def product_detail(request, pk):
    p = get_object_or_404(Product.objects.select_related("category"), pk=pk, active=True)
    reviews = p.reviews.select_related("user")
    review = reviews.filter(user=request.user).first() if request.user.is_authenticated else None
    return render(request, "store/product.html", {"product": p, "reviews": reviews,
        "rating": reviews.aggregate(value=Avg("rating"))["value"], "review_form": ReviewForm(instance=review),
        "related": Product.objects.filter(category=p.category, active=True).exclude(pk=p.pk)[:4]})


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            Profile.objects.create(user=user)
            wallet = Account.objects.create(user=user, owner=(user.first_name or user.username)[:100], balance=300000)
            WalletEntry.objects.create(account=wallet, amount=300000, description="Тіркелу: бастапқы оқу балансы")
        login(request, user)
        messages.success(request, "Тіркелу сәтті! Оқу балансыңызға 300 000 ₸ қосылды. Бұл — демонстрациялық қаражат.")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


@require_POST
def cart_add(request, pk):
    p = get_object_or_404(Product, pk=pk, active=True)
    try:
        qty = int(request.POST.get("quantity", 1))
        if not 1 <= qty <= 99:
            raise ValueError
    except (ValueError, TypeError):
        messages.error(request, "Тауар саны 1–99 аралығында болуы керек.")
        return safe_back(request)
    cart = request.session.get("cart", {}).copy()
    wanted = int(cart.get(str(pk), 0)) + qty
    if wanted > p.stock:
        messages.error(request, f"Қоймада {p.stock} дана ғана бар.")
    else:
        cart[str(pk)] = wanted
        request.session["cart"] = cart
        messages.success(request, f"{p.name} себетке қосылды.")
    return safe_back(request)


def cart_view(request):
    return render(request, "store/cart.html", {"cart": cart_data(request)})


@require_POST
def cart_update(request, pk):
    cart = request.session.get("cart", {}).copy()
    if request.POST.get("remove"):
        cart.pop(str(pk), None)
    else:
        p = get_object_or_404(Product, pk=pk, active=True)
        try:
            qty = int(request.POST.get("quantity", 1))
            if not 1 <= qty <= min(p.stock, 99):
                raise ValueError
            cart[str(pk)] = qty
        except (ValueError, TypeError):
            messages.error(request, f"Саны дұрыс емес. Қоймада: {p.stock} дана.")
    request.session["cart"] = cart
    return redirect("cart")


@login_required
def checkout(request):
    wallet = ensure_profile(request.user)
    if request.method == "POST":
        token = request.POST.get("checkout_token")
        if not token or token != request.session.get("checkout_token"):
            messages.warning(request, "Тапсырыс өңделген немесе бет ескірген. Себетті тексеріңіз.")
            return redirect("orders")
    cart = cart_data(request)
    if not cart["rows"]:
        messages.info(request, "Алдымен себетке тауар қосыңыз.")
        return redirect("catalog")
    profile = request.user.profile
    form = CheckoutForm(request.POST or None, initial={
        "full_name": request.user.get_full_name() or request.user.username,
        "email": request.user.email, "phone": profile.phone, "city": profile.city,
        "address": profile.address, "payment": "cod"})
    if request.method == "POST" and form.is_valid():
        try:
            purchase, _ = services.checkout_once(request.user, request.session.get("cart", {}), form.cleaned_data, token)
            request.session["cart"] = {}
            request.session.pop("checkout_token", None)
            messages.success(request, f"№{purchase.pk} тапсырыс қабылданды!")
            return redirect("order_detail", pk=purchase.pk)
        except (ValueError, services.OutOfStock) as exc:
            form.add_error(None, str(exc))
    if "checkout_token" not in request.session:
        request.session["checkout_token"] = str(uuid4())
    return render(request, "store/checkout.html", {"form": form, "cart": cart, "wallet": wallet,
        "checkout_token": request.session["checkout_token"]})


@login_required
def dashboard(request):
    wallet = ensure_profile(request.user)
    purchases = request.user.purchases.all()
    return render(request, "store/dashboard.html", {"wallet": wallet,
        "recent_orders": purchases[:4], "order_count": purchases.count(),
        "favorite_count": Favorite.objects.filter(user=request.user).count(),
        "spent": purchases.exclude(status="cancelled").aggregate(v=Sum("total"))["v"] or 0,
        "entries": wallet.entries.all()[:8]})


@login_required
def profile_edit(request):
    ensure_profile(request.user)
    form = ProfileForm(request.POST or None, instance=request.user.profile, initial={
        "first_name": request.user.first_name, "last_name": request.user.last_name})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            request.user.first_name = form.cleaned_data["first_name"]
            request.user.last_name = form.cleaned_data["last_name"]
            request.user.save(update_fields=["first_name", "last_name"])
        messages.success(request, "Жеке мәліметтер сақталды.")
        return redirect("dashboard")
    return render(request, "store/profile.html", {"form": form})


@login_required
def orders(request):
    return render(request, "store/orders.html", {"orders": request.user.purchases.all()})


@login_required
def order_detail(request, pk):
    purchase = get_object_or_404(Purchase.objects.prefetch_related("items__product"), pk=pk, user=request.user)
    return render(request, "store/order_detail.html", {"purchase": purchase})


@login_required
@require_POST
def cancel_order(request, pk):
    get_object_or_404(Purchase, pk=pk, user=request.user)
    try:
        services.cancel_purchase(pk, request.user)
        messages.success(request, "Тапсырыстан бас тартылды. Қалдық пен төленген оқу қаражаты қайтарылды.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("order_detail", pk=pk)


@login_required
def favorites(request):
    products = Product.objects.filter(favorite__user=request.user, active=True).select_related("category")
    return render(request, "store/favorites.html", {"products": products})


@login_required
@require_POST
def favorite_toggle(request, pk):
    p = get_object_or_404(Product, pk=pk, active=True)
    obj, created = Favorite.objects.get_or_create(user=request.user, product=p)
    if not created:
        obj.delete()
    messages.success(request, "Таңдаулыларға қосылды." if created else "Таңдаулылардан алынды.")
    return safe_back(request, "favorites")


@login_required
@require_POST
def review_save(request, pk):
    p = get_object_or_404(Product, pk=pk, active=True)
    review = Review.objects.filter(user=request.user, product=p).first()
    form = ReviewForm(request.POST, instance=review)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.user, obj.product = request.user, p
        obj.save()
        messages.success(request, "Пікіріңіз сақталды.")
    else:
        messages.error(request, "Бағаны таңдап, 2000 таңбадан аспайтын пікір енгізіңіз.")
    return redirect("product", pk=pk)


@login_required
def wallet_transfer(request):
    wallet = ensure_profile(request.user)
    form = TransferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        recipient = User.objects.filter(username=form.cleaned_data["username"], is_active=True).first()
        if not recipient or recipient == request.user:
            form.add_error("username", "Өзіңізден басқа белсенді қолданушының логинін енгізіңіз.")
        else:
            destination = ensure_profile(recipient)
            try:
                with transaction.atomic():
                    services.transfer(wallet.pk, destination.pk, form.cleaned_data["amount"])
                    WalletEntry.objects.create(account=wallet, amount=-form.cleaned_data["amount"],
                                               description=f"Аударым: {recipient.username}")
                    WalletEntry.objects.create(account=destination, amount=form.cleaned_data["amount"],
                                               description=f"Аударым: {request.user.username}")
                messages.success(request, "Оқу қаражаты сәтті аударылды.")
                return redirect("dashboard")
            except IntegrityError:
                form.add_error("amount", "Баланста қаражат жеткіліксіз.")
    return render(request, "store/transfer.html", {"form": form, "wallet": wallet})


@login_required
def wallet_topup(request):
    wallet = ensure_profile(request.user)
    token = signing.dumps({'user': request.user.pk, 'nonce': str(uuid4())}, salt='wallet-topup')
    form = TopUpForm(request.POST if request.method == 'POST' else None,
                     initial={'token': token, 'amount': 10000})
    if request.method == 'POST' and form.is_valid():
        try:
            payload = signing.loads(form.cleaned_data['token'], salt='wallet-topup', max_age=3600)
            if payload['user'] != request.user.pk:
                raise signing.BadSignature()
            added = services.top_up(wallet.pk, form.cleaned_data['amount'], payload['nonce'])
        except signing.BadSignature:
            form.add_error(None, 'Сұраныс ескірген немесе жарамсыз. Бетті қайта ашыңыз.')
        except ValueError as exc:
            form.add_error('amount', str(exc))
        else:
            if added:
                messages.success(request, 'Оқу балансы сәтті толтырылды.')
            else:
                messages.info(request, 'Бұл толтыру бұрын орындалған.')
            return redirect('dashboard')
    return render(request, 'store/topup.html', {'form': form, 'wallet': wallet})


def info(request, page):
    content = {
        "delivery": ("Жеткізу және төлем", "Қала ішінде жеткізу — 2 000 ₸. 100 000 ₸-ден жоғары тапсырыстарға жеткізу тегін. Мерзімі: 1–3 жұмыс күні. Тапсырысты алған кезде немесе оқу балансымен төлеуге болады. Бұл оқу жобасында банк картасынан нақты ақша алынбайды."),
        "about": ("Технологияны жақындатамыз", "Qadam — Django мен PostgreSQL негізінде жасалған техника дүкенінің оқу жобасы. Тауар іздеңіз, себет жинаңыз, тапсырыс рәсімдеңіз. Бағалар мен қорлар — демонстрациялық деректер. Тауар суреттері иллюстрация ретінде берілген."),
        "contacts": ("Бізбен байланыс", "Шымкент қаласы. Дүйсенбі–сенбі: 09:00–19:00. Бұл оқу жобасы: нақты байланыс орталығы және сыртқы төлем жүйесі қосылмаған. Тапсырыстың күйін жеке кабинеттен қадағалаңыз."),
    }
    if page not in content:
        raise Http404
    title, text = content[page]
    return render(request, "store/info.html", {"title": title, "text": text})


def _buy(request, product_id, optimistic=False):
    get_object_or_404(Product, pk=product_id)
    try:
        if optimistic:
            version = int(request.POST.get("version", request.GET.get("version", "")))
            if version < 0:
                raise ValueError
            order = services.buy_optimistic(product_id, delay=0, expected_version=version)
        else:
            order = services.buy_locked(product_id, delay=0)
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "version дұрыс емес"}, status=400)
    except services.OutOfStock:
        return JsonResponse({"ok": False, "error": "Тауар таусылды"}, status=409)
    except services.Conflict as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=409)
    p = Product.objects.get(pk=product_id)
    return JsonResponse({"ok": True, "order_id": order.pk, "stock": p.stock, "version": p.version})


@require_POST
@staff_member_required
def buy(request, product_id):
    return _buy(request, product_id)


@require_POST
@staff_member_required
def buy_opt(request, product_id):
    return _buy(request, product_id, optimistic=True)


@staff_member_required(login_url="login")
def lab(request):
    output = ""
    if request.method == "POST":
        try:
            threads = int(request.POST.get("threads", 4))
            stock = int(request.POST.get("stock", 100))
            if threads not in (4, 10, 20) or stock not in (10, 100):
                raise ValueError
            stream = StringIO()
            call_command("race", buyers=100, stock=stock, threads=threads, extended=True, stdout=stream)
            output = stream.getvalue()
        except ValueError:
            messages.error(request, "Ағын мен қалдықты тізімнен таңдаңыз.")
    return render(request, "store/lab.html", {"output": output})
