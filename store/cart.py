from decimal import Decimal
from .models import Product


def cart_data(request):
    raw = request.session.get("cart", {})
    products = Product.objects.filter(pk__in=[int(k) for k in raw if k.isdigit()], active=True).select_related("category")
    rows = []
    for p in products:
        try:
            qty = min(99, max(1, int(raw[str(p.pk)])))
        except (ValueError, TypeError):
            continue
        rows.append({"product": p, "quantity": qty, "subtotal": p.price * qty})
    subtotal = sum((r["subtotal"] for r in rows), Decimal("0"))
    delivery = Decimal("0") if subtotal >= 100000 or not rows else Decimal("2000")
    return {"rows": rows, "subtotal": subtotal, "delivery": delivery,
            "total": subtotal + delivery, "count": sum(r["quantity"] for r in rows)}
