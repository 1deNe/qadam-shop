from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings

from store.models import Account
from .guard import run_readonly, validate_sql
from .llm import ask_sql, build_prompt
from .models import QueryLog


class LiveGuardTests(SimpleTestCase):
    def test_sources_and_sensitive_columns_are_separated(self):
        self.assertIn('LIMIT 100', validate_sql('SELECT username, balance FROM reports_live_customer', 'live'))
        for query, source in [
            ('SELECT password FROM auth_user','live'),
            ('SELECT password FROM reports_live_customer','live'),
            ('SELECT email FROM reports_live_customer','live'),
            ('SELECT balance FROM store_account','live'),
            ('SELECT name FROM reports_customer','live'),
            ('SELECT balance FROM reports_live_customer','training'),
        ]:
            with self.subTest(query=query, source=source), self.assertRaises(ValueError):
                validate_sql(query, source)

    def test_live_prompt_uses_real_date_and_wallet_semantics(self):
        from datetime import date
        prompt = build_prompt('improved', date(2026,11,19), source='live')
        self.assertIn('reports_live_customer', prompt)
        self.assertIn('CURRENT', prompt)
        self.assertIn('date_joined', prompt)
        self.assertIn('NULL balance', prompt)
        self.assertNotIn('reports_orderitem', prompt)


class LivePrivacyAndViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user('live_staff', is_staff=True)
        cls.customer = User.objects.create_user('nura')

    @patch('reports.llm.ask_llm', return_value="SELECT username, balance FROM reports_live_customer WHERE username='__person_1__'")
    def test_customer_login_is_masked_before_api_and_restored_locally(self, llm):
        query = ask_sql('nura деген адамның қолжетімді ақшасын көрсет', source='live')
        system, question = llm.call_args.args
        self.assertNotIn('nura', system)
        self.assertNotIn('nura', question)
        self.assertIn('__person_1__', question)
        self.assertIn("'nura'", query)
        self.assertNotIn('__person_1__', query)

    @patch('reports.views.run_readonly', return_value=(['username','balance'], [('nura',Decimal('12345.67'))]))
    @patch('reports.llm.ask_llm', return_value="SELECT username, balance FROM reports_live_customer WHERE username='__person_1__'")
    def test_staff_live_report_is_logged_with_real_source(self, llm, runner):
        self.client.force_login(self.staff)
        response = self.client.post('/report/', {'source':'live', 'variant':'improved', 'question':'nura балансын көрсет'})
        self.assertContains(response,'nura')
        self.assertTrue(response.context['executed'])
        self.assertEqual(response.context['source'],'live')
        self.assertEqual(response.context['counts']['customers'],1)
        self.assertEqual(QueryLog.objects.get().source,'live')
        self.assertEqual(runner.call_args.kwargs['source'],'live')

    @patch('reports.llm.ask_llm')
    def test_nonstaff_cannot_read_customer_balances(self, llm):
        self.client.force_login(self.customer)
        response = self.client.post('/report/', {'source':'live','variant':'improved','question':'Барлық клиенттердің балансы'})
        self.assertEqual(response.status_code,302)
        llm.assert_not_called()
        self.assertFalse(QueryLog.objects.exists())

    def test_live_source_is_selected_on_first_visit(self):
        self.client.force_login(self.staff)
        response = self.client.get('/report/')
        self.assertEqual(response.context['source'],'live')
        self.assertContains(response,'Нақты дүкен деректері')
        self.assertEqual(response.context['form']['source'].value(),'live')


@override_settings(REPORTS_TESTING=True)
class LiveDatabaseTests(TransactionTestCase):
    def test_wallet_view_reads_current_balance_without_copying_records(self):
        customer = User.objects.create_user('nura')
        User.objects.create_user('admin_hidden',is_staff=True)
        wallet = Account.objects.create(user=customer, owner='nura', balance=Decimal('12345.67'))
        sql = "SELECT username, balance FROM reports_live_customer WHERE username='nura'"
        self.assertEqual(run_readonly(sql,source='live')[1],[('nura',Decimal('12345.67'))])
        wallet.balance = Decimal('9876.54')
        wallet.save(update_fields=['balance'])
        self.assertEqual(run_readonly(sql,source='live')[1],[('nura',Decimal('9876.54'))])
        self.assertEqual(run_readonly('SELECT COUNT(*) FROM reports_live_customer',source='live')[1],[(1,)])

    def test_registration_date_and_missing_wallet_are_real(self):
        customer = User.objects.create_user('recent_customer')
        rows=run_readonly("SELECT date_joined, balance FROM reports_live_customer WHERE username='recent_customer'",source='live')[1]
        self.assertEqual(rows[0][0],customer.date_joined)
        self.assertIsNone(rows[0][1])
        sql="SELECT COUNT(*) FROM reports_live_customer WHERE date_joined >= CURRENT_TIMESTAMP - INTERVAL '1 month'"
        self.assertEqual(run_readonly(sql,source='live')[1],[(1,)])
