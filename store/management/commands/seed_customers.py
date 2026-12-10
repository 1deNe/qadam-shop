import json
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from store.models import Account, Profile


class Command(BaseCommand):
    help = '100 ойдан құрастырылған клиентті қосу; бар клиенттер өзгермейді.'

    @transaction.atomic
    def handle(self, *args, **options):
        rows = json.loads((settings.BASE_DIR / 'data/demo_customers.json').read_text(encoding='utf-8'))
        User = get_user_model()
        created = skipped = 0
        for row in rows:
            existing = User.objects.filter(username=row['username']).first()
            if existing:
                if existing.email != row['email']:
                    raise CommandError(f"Логин басқа пайдаланушыға тиесілі: {row['username']}")
                skipped += 1
                continue
            if User.objects.filter(email=row['email']).exists():
                raise CommandError(f"Email бұрыннан бар: {row['email']}")
            user = User(username=row['username'], first_name=row['first_name'],
                        last_name=row['last_name'], email=row['email'],
                        is_staff=False, is_superuser=False)
            # Synthetic profiles have no shared or guessable login password.
            user.set_unusable_password()
            user.save()
            Profile.objects.create(user=user, city=row['city'], phone=row['phone'], address=row['address'])
            Account.objects.create(user=user, owner=user.get_full_name(), balance=Decimal(row['balance']))
            created += 1
        self.stdout.write(f'Қосылды: {created}. Бұрыннан бар: {skipped}.')
        self.stdout.write('Деректер ойдан құрастырылған. +7 000 телефондары және example.com email-дері сынаққа арналған.')
