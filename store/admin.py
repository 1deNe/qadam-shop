from django.contrib import admin, messages
from .models import Account, Category, Favorite, Order, Product, Profile, Purchase, Review, WalletEntry
from .services import cancel_purchase
from .models import Article


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ['title']
    search_fields = ['title', 'text']

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and {'title', 'text'} & set(form.changed_data):
            obj.chunks.all().delete()
        self.message_user(request, 'Мақала сақталды. Бөліктерді жаңарту: manage.py embed_all', messages.INFO)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "brand", "price", "stock", "featured", "active"]
    list_filter = ["category", "brand", "active", "featured"]
    search_fields = ["name", "description", "brand"]
    list_editable = ["price", "stock", "featured", "active"]
    readonly_fields = ["version"]
    list_per_page = 20

    def save_model(self, request, obj, form, change):
        if change:
            current = Product.objects.select_for_update().get(pk=obj.pk)
            obj.version = current.version + 1
        super().save_model(request, obj, form, change)


class OrderInline(admin.TabularInline):
    model = Order
    fields = ["product", "product_name", "quantity", "unit_price", "email"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ["id", "full_name", "user", "total", "payment", "status", "created_at"]
    list_filter = ["status", "payment", "created_at"]
    search_fields = ["full_name", "email", "phone", "user__username"]
    readonly_fields = [f.name for f in Purchase._meta.fields]
    inlines = [OrderInline]
    actions = ["start_processing", "ship", "deliver", "cancel_selected"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Қабылданған тапсырыстарды жинауға жіберу")
    def start_processing(self, request, queryset):
        self.message_user(request, f"Жаңартылды: {queryset.filter(status='new').update(status='processing')}")

    @admin.action(description="Жиналған тапсырыстарды жеткізуге жіберу")
    def ship(self, request, queryset):
        self.message_user(request, f"Жаңартылды: {queryset.filter(status='processing').update(status='shipped')}")

    @admin.action(description="Жолдағы тапсырыстарды жеткізілді деп белгілеу")
    def deliver(self, request, queryset):
        self.message_user(request, f"Жаңартылды: {queryset.filter(status='shipped').update(status='delivered')}")

    @admin.action(description="Бас тарту және қалдық/балансты қайтару")
    def cancel_selected(self, request, queryset):
        count = 0
        for pk in queryset.values_list("pk", flat=True):
            try:
                cancel_purchase(pk)
                count += 1
            except ValueError:
                continue
        self.message_user(request, f"Бас тартылды: {count}", messages.SUCCESS)


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ["owner", "user", "balance"]
    search_fields = ["owner", "user__username"]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["product", "user", "rating", "created_at"]
    list_filter = ["rating", "created_at"]
    search_fields = ["text", "product__name"]


@admin.register(WalletEntry)
class WalletEntryAdmin(admin.ModelAdmin):
    list_display = ["account", "amount", "description", "created_at"]
    readonly_fields = ["account", "amount", "description", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Profile)
admin.site.register(Favorite)
