from django.conf import settings
from django.db import models


class Customer(models.Model):
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=50)

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return self.name


class Order(models.Model):
    customer = models.ForeignKey(Customer, models.PROTECT, related_name='orders')
    created_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=[('new', 'Жаңа'), ('paid', 'Төленген'), ('cancelled', 'Бас тартылған')])


class OrderItem(models.Model):
    order = models.ForeignKey(Order, models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, models.PROTECT)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)


class Dataset(models.Model):
    name = models.CharField(max_length=50, unique=True, default='lab12')
    reference_date = models.DateField()
    seed = models.IntegerField(default=42)


class QueryLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True)
    question = models.TextField()
    sql = models.TextField(blank=True)
    error = models.TextField(blank=True)
    row_count = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    variant = models.CharField(max_length=10, default='improved')
    source = models.CharField(max_length=10, default='training')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'ЖИ есеп сұранысы'
        verbose_name_plural = 'ЖИ есеп сұраныстары'
