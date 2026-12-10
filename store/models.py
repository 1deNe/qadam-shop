from django.db import models
from django.db.models import Q
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from pgvector.django import VectorField, HnswIndex


class Category(models.Model):
    name = models.CharField("Атауы", max_length=80)
    slug = models.SlugField(unique=True)
    icon = models.CharField(max_length=8, default="◻")

    class Meta:
        verbose_name = "Санат"
        verbose_name_plural = "Санаттар"

    def __str__(self):
        return self.name


class Account(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.CASCADE, related_name="wallet")
    owner = models.CharField(max_length=100)
    balance = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0),
                                              name="balance_non_negative")]

    def __str__(self):
        return f"{self.owner}: {self.balance} ₸"


class Product(models.Model):
    name = models.CharField(max_length=100)
    stock = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=0)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="products", verbose_name="Санат")
    brand = models.CharField("Бренд", max_length=60, blank=True)
    price = models.DecimalField("Бағасы", max_digits=12, decimal_places=2, default=0,
                                validators=[MinValueValidator(0)])
    old_price = models.DecimalField("Бұрынғы баға", max_digits=12, decimal_places=2,
                                    null=True, blank=True, validators=[MinValueValidator(0)])
    description = models.TextField("Сипаттама", blank=True)
    specs = models.TextField("Сипаттамалары (әр жолға біреу)", blank=True)
    image_url = models.CharField("Сурет URL немесе /static/ жолы", max_length=500, blank=True)
    featured = models.BooleanField("Таңдаулы ұсыныс", default=False)
    active = models.BooleanField("Каталогта көрсету", default=True)
    embedding = VectorField(dimensions=768, null=True, blank=True, editable=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(price__gte=0), name="product_price_non_negative")]
        indexes = [HnswIndex(name='product_emb_hnsw', fields=['embedding'],
                             m=16, ef_construction=64, opclasses=['vector_cosine_ops'])]
        verbose_name = "Тауар"
        verbose_name_plural = "Тауарлар"

    def __str__(self):
        return self.name

    @property
    def discount(self):
        if self.old_price and self.old_price > self.price:
            return round((1 - self.price / self.old_price) * 100)
        return 0

    def text_for_embedding(self):
        from .chunking import clean_text
        return clean_text(' '.join(filter(None, [self.name,
            self.category.name if self.category_id else '', self.brand, self.description, self.specs])))

    def save(self, *args, **kwargs):
        fields = {'name', 'category_id', 'brand', 'description', 'specs'}
        update_fields = kwargs.get('update_fields')
        written = fields if update_fields is None else fields & set(update_fields)
        if update_fields and 'category' in update_fields:
            written.add('category_id')
        if self.pk and written:
            old = type(self).objects.filter(pk=self.pk).values(*written).first()
            if old and any(old[f] != getattr(self, f) for f in written):
                self.embedding = None
                if update_fields is not None:
                    kwargs['update_fields'] = set(update_fields) | {'embedding'}
        super().save(*args, **kwargs)


class Article(models.Model):
    title = models.CharField(max_length=200, unique=True)
    text = models.TextField()

    def __str__(self):
        return self.title


class Chunk(models.Model):
    article = models.ForeignKey(Article, related_name='chunks', on_delete=models.CASCADE)
    text = models.TextField()
    embedding = VectorField(dimensions=768, null=True, blank=True, editable=False)

    class Meta:
        indexes = [HnswIndex(name='chunk_emb_hnsw', fields=['embedding'],
                            m=16, ef_construction=64, opclasses=['vector_cosine_ops'])]


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField("Телефон", max_length=30, blank=True)
    city = models.CharField("Қала", max_length=80, default="Шымкент")
    address = models.CharField("Мекенжай", max_length=250, blank=True)

    def __str__(self):
        return self.user.username


class Purchase(models.Model):
    checkout_token = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    STATUS = [("new", "Қабылданды"), ("processing", "Жиналып жатыр"),
              ("shipped", "Жолда"), ("delivered", "Жеткізілді"), ("cancelled", "Бас тартылды")]
    PAYMENT = [("cod", "Алған кезде төлеу"), ("wallet", "Оқу балансынан төлеу")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchases")
    full_name = models.CharField("Аты-жөні", max_length=150)
    email = models.EmailField()
    phone = models.CharField("Телефон", max_length=30)
    city = models.CharField("Қала", max_length=80)
    address = models.CharField("Мекенжай", max_length=250)
    note = models.TextField("Ескерту", blank=True)
    total = models.DecimalField("Жалпы сома", max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField("Жеткізу", max_digits=10, decimal_places=2, default=0)
    payment = models.CharField("Төлем", max_length=10, choices=PAYMENT, default="cod")
    status = models.CharField("Күйі", max_length=12, choices=STATUS, default="new")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Тапсырыс"
        verbose_name_plural = "Тапсырыстар"

    def __str__(self):
        return f"№{self.pk} — {self.full_name}"

    @property
    def can_cancel(self):
        return self.status in ("new", "processing")


class Order(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    purchase = models.ForeignKey(Purchase, null=True, blank=True, on_delete=models.CASCADE, related_name="items")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    product_name = models.CharField(max_length=100, blank=True)

    @property
    def subtotal(self):
        return self.unit_price * self.quantity


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="unique_favorite")]


class Review(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField("Баға", validators=[MinValueValidator(1), MaxValueValidator(5)])
    text = models.TextField("Пікір", max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="unique_review"),
                       models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="rating_1_to_5")]
        ordering = ["-created_at"]
        verbose_name = "Пікір"
        verbose_name_plural = "Пікірлер"

    def __str__(self):
        return f"{self.user} — {self.product} ({self.rating}/5)"


class WalletEntry(models.Model):
    topup_token = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    account = models.ForeignKey(Account, on_delete=models.CASCADE, related_name="entries")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
