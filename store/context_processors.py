from .models import Category, Favorite

def shop(request):
    cart = request.session.get("cart", {})
    count = sum(int(v) for v in cart.values() if str(v).isdigit())
    return {"nav_categories": Category.objects.all(), "cart_count": count,
            "favorite_ids": set(Favorite.objects.filter(user=request.user).values_list("product_id", flat=True))
            if request.user.is_authenticated else set()}
