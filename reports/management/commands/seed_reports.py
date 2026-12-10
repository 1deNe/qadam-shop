from datetime import date, datetime, time, timedelta
from decimal import Decimal
import random
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from reports.models import Customer, Product, Order, OrderItem, Dataset


class Command(BaseCommand):
    help = 'Create a reproducible, separate 50/30/500 educational reporting dataset without deleting shop data.'

    def add_arguments(self, parser):
        parser.add_argument('--as-of', default=timezone.localdate().isoformat())

    @transaction.atomic
    def handle(self, *args, **options):
        if Dataset.objects.filter(name='lab12').exists():
            self.stdout.write('Dataset already exists; no changes made.')
            return
        if any(model.objects.exists() for model in (Customer, Product, Order, OrderItem)):
            raise CommandError('Reporting tables contain data without dataset metadata; refusing to overwrite.')
        reference = date.fromisoformat(options['as_of'])
        rng = random.Random(42)
        cities = ['Алматы', 'Астана', 'Қызылорда', 'Шымкент', 'Қарағанды']
        customers = Customer.objects.bulk_create([
            Customer(name=f'Оқу клиенті {i+1:02}', city=cities[i % 5]) for i in range(50)])
        categories = ['Ноутбук', 'Аудио', 'Смартфон', 'Аксессуар', 'Монитор']
        products = Product.objects.bulk_create([
            Product(name=f'{categories[i%5]} {i+1:02}', category=categories[i%5],
                    price=Decimal(1500 + (i+1)*3700)) for i in range(30)])
        orders = []
        for i in range(500):
            day = reference - timedelta(days=rng.randrange(90))
            when = timezone.make_aware(datetime.combine(day, time(rng.randrange(24), rng.randrange(60))))
            orders.append(Order(customer=rng.choice(customers), created_at=when,
                                status=rng.choices(['paid','new','cancelled'], weights=[70,20,10])[0]))
        Order.objects.bulk_create(orders)
        items = []
        for order in orders:
            for product in rng.sample(products, rng.randint(1, 4)):
                # Historical prices differ from catalogue prices on purpose.
                price = (product.price * rng.choice([Decimal('0.9'), Decimal('1'), Decimal('1.1')])).quantize(Decimal('0.01'))
                items.append(OrderItem(order=order, product=product, quantity=rng.randint(1,5), price=price))
        OrderItem.objects.bulk_create(items)
        Dataset.objects.create(name='lab12', reference_date=reference, seed=42)
        self.stdout.write(f'Created 50 customers, 30 products, 500 orders, {len(items)} items. Reference date: {reference}')
