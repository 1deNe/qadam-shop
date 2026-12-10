from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core import signing
from django.test import TestCase, Client
from .models import Account, WalletEntry
from .services import top_up


class TopUpTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('topup-user')
        self.wallet = Account.objects.create(user=self.user, owner='Test', balance=100)
        self.client.force_login(self.user)

    def token(self, user=None):
        return signing.dumps({'user': (user or self.user).pk, 'nonce': str(uuid4())}, salt='wallet-topup')

    def test_credit_logged_once_and_get_does_not_credit(self):
        self.assertEqual(self.client.get('/account/topup/').status_code, 200)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 100)
        data = {'amount': '15000.25', 'token': self.token()}
        for _ in range(2):
            self.assertRedirects(self.client.post('/account/topup/', data), '/account/')
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('15100.25'))
        self.assertEqual(WalletEntry.objects.filter(account=self.wallet).count(), 1)

    def test_invalid_amounts_and_token(self):
        for amount in ('0', '-1', '1000001', 'NaN', '1.001', ''):
            self.client.post('/account/topup/', {'amount': amount, 'token': self.token()})
        self.client.post('/account/topup/', {'amount': '500', 'token': 'forged'})
        other = User.objects.create_user('other-topup')
        self.client.post('/account/topup/', {'amount': '500', 'token': self.token(other)})
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 100)
        self.assertFalse(WalletEntry.objects.exists())

    def test_login_and_csrf_required(self):
        self.assertEqual(Client().post('/account/topup/', {'amount':'100'}).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post('/account/topup/', {'amount':'100', 'token':self.token()}).status_code, 403)

    def test_ledger_failure_rolls_back_balance(self):
        with patch('store.services.WalletEntry.objects.create', side_effect=RuntimeError('failed')):
            with self.assertRaises(RuntimeError):
                top_up(self.wallet.pk, 500, uuid4())
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 100)

    def test_balance_capacity(self):
        self.wallet.balance = Decimal('9999999999.99')
        self.wallet.save()
        with self.assertRaises(ValueError):
            top_up(self.wallet.pk, 1, uuid4())
        self.assertFalse(WalletEntry.objects.exists())
