from collections import Counter
from decimal import Decimal
from io import StringIO
from unittest.mock import patch
import json
from pathlib import Path
import psycopg
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, TransactionTestCase, Client, override_settings
from .guard import validate_sql, extract_sql, run_readonly, readonly_connection
from .evaluation import result_signature
from .llm import ask_sql, build_prompt, ask_llm, LLMServiceError
from .models import Customer, Product, Order, OrderItem, Dataset, QueryLog


class GuardTests(SimpleTestCase):
    def test_adds_and_caps_limit(self):
        self.assertTrue(validate_sql('SELECT * FROM reports_product').endswith('LIMIT 100'))
        self.assertTrue(validate_sql('SELECT name FROM reports_product LIMIT 5000').endswith('LIMIT 100'))
        self.assertTrue(validate_sql('SELECT name FROM reports_product LIMIT 5').endswith('LIMIT 5'))

    def test_blocks_mutations_multiple_statements_and_catalogs(self):
        queries = [
            'DELETE FROM reports_order', 'DROP TABLE reports_order',
            'SELECT 1; DROP TABLE reports_order', 'SELECT 1; SELECT 2',
            'SELECT * FROM auth_user', 'SELECT * FROM pg_catalog.pg_authid',
            'SELECT * FROM public.auth_user', 'SELECT * FROM evil.reports_product',
            'SELECT * INTO temporary_result FROM reports_product',
            'WITH x AS (DELETE FROM reports_order RETURNING *) SELECT * FROM x',
            'SELECT * FROM reports_order FOR UPDATE',
            "SELECT pg_read_file('/etc/passwd')", 'SELECT pg_sleep(10)',
            "SELECT set_config('statement_timeout','0',false)",
            'SELECT * FROM reports_product LIMIT ALL',
            'SELECT * FROM reports_product LIMIT -1',
            'SELECT * FROM reports_product LIMIT 100 OFFSET 100000',
            'WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT * FROM x',
            'SELECT * FROM reports_customer; -- hidden extra query\nDELETE FROM reports_customer',
        ]
        for query in queries:
            with self.subTest(query=query), self.assertRaises(ValueError):
                validate_sql(query)

    def test_blocks_unknown_columns(self):
        with self.assertRaises(ValueError):
            validate_sql('SELECT secret_password FROM reports_customer')

    def test_cte_and_joins_are_supported(self):
        query = "WITH paid AS (SELECT id FROM reports_order WHERE status='paid') SELECT COUNT(*) FROM paid"
        self.assertIn('LIMIT 100', validate_sql(query))
        query = 'SELECT c.city, SUM(i.quantity*i.price) FROM reports_customer c JOIN reports_order o ON o.customer_id=c.id JOIN reports_orderitem i ON i.order_id=o.id GROUP BY c.city'
        self.assertIn('SUM', validate_sql(query))

    def test_comments_and_strings_are_not_sql_commands(self):
        query = "SELECT 'DELETE; DROP' AS label FROM reports_product /* not an operation */"
        self.assertIn("'DELETE; DROP'", validate_sql(query))

    def test_fences_and_no_answer(self):
        self.assertEqual(extract_sql('```sql\nSELECT 1\n```'), 'SELECT 1')
        with self.assertRaisesRegex(ValueError,'NO_ANSWER'):
            extract_sql('NO_ANSWER')

    def test_comparison_is_orderless_preserves_duplicates_and_normalizes_numbers(self):
        self.assertEqual(result_signature([(1,Decimal('2.00')),(3,4)]), result_signature([(3,4),(1,2.0)]))
        self.assertNotEqual(result_signature([(1,),(1,)]),result_signature([(1,)]))

    def test_golden_has_ten_held_out_questions_and_valid_sql(self):
        golden = json.loads((Path(__file__).parent/'golden.json').read_text(encoding='utf-8'))
        self.assertEqual(len(golden),10)
        self.assertEqual(Counter(c['level'] for c in golden),{'easy':3,'medium':4,'hard':3})
        from .prompts import EXAMPLES
        for case in golden:
            self.assertNotIn(case['q'],EXAMPLES)
            validate_sql(case['sql'].replace('{reference_date}','2026-11-19'))


class ProviderTests(SimpleTestCase):
    @override_settings(LLM_API_KEY='')
    @patch('reports.llm.OpenAI')
    def test_missing_key_never_sends_request(self, client):
        with self.assertRaises(LLMServiceError):
            ask_llm('schema', 'question')
        client.assert_not_called()

    @override_settings(LLM_API_KEY='test-key', LLM_MODEL='openai/gpt-oss-120b')
    @patch('reports.llm.OpenAI')
    def test_reasoning_model_receives_room_for_sql(self, client):
        from types import SimpleNamespace
        create = client.return_value.chat.completions.create
        create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='SELECT 1'))])
        self.assertEqual(ask_llm('schema', 'question'), 'SELECT 1')
        self.assertEqual(create.call_args.kwargs['reasoning_effort'], 'low')
        self.assertEqual(create.call_args.kwargs['temperature'], 0)

    @override_settings(LLM_API_KEY='test-key', LLM_MODEL='test-model')
    @patch('reports.llm.OpenAI')
    def test_auth_failure_is_safe_and_distinct_from_sql_error(self, client):
        from types import SimpleNamespace
        from openai import AuthenticationError
        response = SimpleNamespace(status_code=401, request=object(), headers={})
        client.return_value.chat.completions.create.side_effect = AuthenticationError('SECRET_PROVIDER_BODY', response=response, body=None)
        with self.assertRaises(LLMServiceError) as caught:
            ask_llm('schema','question')
        self.assertNotIn('SECRET_PROVIDER_BODY', str(caught.exception))


class ReportViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user('reports_staff', password='Strong!Report123', is_staff=True)
        cls.customer = User.objects.create_user('reports_customer', password='Strong!Report123')

    def setUp(self):
        self.client.force_login(self.staff)

    def test_access_is_staff_only(self):
        self.client.logout()
        self.assertEqual(self.client.get('/report/').status_code,302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get('/report/').status_code,302)

    @patch('reports.llm.ask_llm')
    def test_get_and_invalid_input_never_call_llm(self,mock):
        self.assertEqual(self.client.get('/report/').status_code,200)
        self.client.post('/report/',{'question':''})
        self.client.post('/report/',{'question':'x'*301,'variant':'improved'})
        mock.assert_not_called()
        self.assertEqual(QueryLog.objects.count(),0)

    @patch('reports.views.run_readonly',return_value=(['count'],[(50,)]))
    @patch('reports.llm.ask_llm',return_value='SELECT COUNT(*) AS count FROM reports_customer')
    def test_valid_question_renders_result_and_logs(self,llm,runner):
        response=self.client.post('/report/',{'question':'Клиенттер саны?','variant':'improved'})
        self.assertContains(response,'50')
        self.assertTrue(response.context['executed'])
        log=QueryLog.objects.get()
        self.assertEqual(log.user,self.staff)
        self.assertEqual(log.row_count,1)
        self.assertFalse(log.error)

    @patch('reports.views.run_readonly')
    @patch('reports.llm.ask_llm',return_value='DROP TABLE reports_order')
    def test_unsafe_llm_output_is_blocked_and_logged(self,llm,runner):
        response=self.client.post('/report/',{'question':'Кестені өшір','variant':'improved'})
        self.assertContains(response,'Тек SELECT рұқсат')
        runner.assert_not_called()
        self.assertTrue(QueryLog.objects.get().error)

    @patch('reports.views.run_readonly',return_value=(['name'],[]))
    @patch('reports.llm.ask_llm',return_value='SELECT name FROM reports_product')
    def test_empty_result_shows_message(self,llm,runner):
        response=self.client.post('/report/',{'question':'Тауарлар?','variant':'improved'})
        self.assertContains(response,'Деректер табылмады')

    @patch('reports.views.run_readonly',return_value=(['name'],[('<script>alert(1)</script>',)]))
    @patch('reports.llm.ask_llm',return_value='SELECT name FROM reports_product')
    def test_question_and_result_are_html_escaped(self,llm,runner):
        response=self.client.post('/report/',{'question':'<script>alert(1)</script>','variant':'improved'})
        self.assertContains(response,'&lt;script&gt;')
        self.assertNotContains(response,'<script>alert(1)</script>')

    def test_post_requires_csrf(self):
        client=Client(enforce_csrf_checks=True);client.force_login(self.staff)
        self.assertEqual(client.post('/report/',{'question':'Клиенттер?','variant':'improved'}).status_code,403)

    def test_prompt_variants_are_distinct(self):
        from datetime import date
        baseline=build_prompt('baseline',date(2026,11,19))
        improved=build_prompt('improved',date(2026,11,19))
        self.assertNotIn('BUSINESS RULES:',baseline)
        self.assertIn('BUSINESS RULES:',improved)
        self.assertIn('EXAMPLES:',improved)

    @patch('reports.llm.ask_llm',return_value='NO_ANSWER')
    def test_no_answer_is_visible(self,llm):
        response=self.client.post('/report/',{'question':'Ертең ауа райы?','variant':'improved'})
        self.assertContains(response,'NO_ANSWER')


@override_settings(REPORTS_TESTING=True)
class ReadonlyDatabaseTests(TransactionTestCase):
    def test_readonly_connection_independently_blocks_delete(self):
        customer=Customer.objects.create(name='Keep me',city='Алматы')
        with readonly_connection() as conn:
            with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
                conn.execute('DELETE FROM reports_customer')
            conn.rollback()
        self.assertTrue(Customer.objects.filter(pk=customer.pk).exists())

    def test_readonly_runner_executes_valid_sql(self):
        Customer.objects.create(name='First',city='Алматы')
        columns,rows=run_readonly('SELECT COUNT(*) AS count FROM reports_customer')
        self.assertEqual(columns,['count'])
        self.assertEqual(rows,[(1,)])

    def test_seed_is_idempotent_and_golden_queries_execute(self):
        call_command('seed_reports',as_of='2026-11-19',stdout=StringIO())
        self.assertEqual(Customer.objects.count(),50)
        self.assertEqual(Product.objects.count(),30)
        self.assertEqual(Order.objects.count(),500)
        first=OrderItem.objects.count()
        call_command('seed_reports',as_of='2026-11-19',stdout=StringIO())
        self.assertEqual(OrderItem.objects.count(),first)
        self.assertEqual(set(Order.objects.values_list('status',flat=True)),{'new','paid','cancelled'})
        golden=json.loads((Path(__file__).parent/'golden.json').read_text(encoding='utf-8'))
        for case in golden:
            with self.subTest(case=case['id']):
                _,rows=run_readonly(case['sql'].replace('{reference_date}','2026-11-19'))
                self.assertTrue(rows)
