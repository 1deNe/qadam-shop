from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient
from .chunking import split_text
from .evaluation import recall_at_k, mrr
from .models import Article, Chunk, Product
from .rag import answer
from .search import keyword_search, fulltext_search, vector_search, hybrid_search


class AlgorithmTests(SimpleTestCase):
    def test_paragraph_limits(self):
        text = 'a'*118 + '\n\n' + 'b'*80 + '\n\n' + 'c'*149
        self.assertEqual([len(c) for c in split_text(text, 150)], [118, 80, 149])
        self.assertEqual([len(c) for c in split_text(text, 200)], [199, 149])
        self.assertEqual([len(c) for c in split_text(text, 400)], [349])
        self.assertTrue(all(len(c) <= 20 for c in split_text('a'*120, 20)))
        self.assertEqual(split_text('  <p>Hello &amp; world</p>  '), ['Hello & world'])

    def test_metrics(self):
        self.assertEqual(recall_at_k([2, 1, 4, 3, 5], [1, 3]), 1)
        self.assertEqual(mrr([2, 1, 4, 3, 5], [1, 3]), .5)
        self.assertEqual(mrr([1], [2]), 0)
        self.assertEqual(recall_at_k([1, 1], [1, 2]), .5)

    @patch('store.rag.ask_llm')
    @patch('store.rag.retrieve_chunks', return_value=[])
    def test_no_context_no_llm(self, retrieve, llm):
        result = answer('Жауап жоқ сұрақ')
        self.assertTrue(result['grounded'])
        self.assertFalse(result['llm_called'])
        llm.assert_not_called()

    @override_settings(RAG_MAX_DIST=.2)
    @patch('store.rag.ask_llm')
    @patch('store.rag.retrieve_chunks')
    def test_threshold_and_citations(self, retrieve, llm):
        retrieve.return_value = [SimpleNamespace(dist=.1, article_id=1,
            article=SimpleNamespace(title='Шарттар'), text='Жеткізу 2000 теңге.')]
        for text, expected in [('2000 теңге [1]', True), ('2000 теңге [9]', False),
                                ('2000 теңге', False), ('Білмеймін', True),
                                ('Білмеймін, бірақ 100 күн [9]', False)]:
            llm.return_value = text, {'total_tokens': 10}
            self.assertEqual(answer('Жеткізу?')['grounded'], expected)
        retrieve.return_value[0].dist = .21
        llm.reset_mock()
        self.assertFalse(answer('Жеткізу?')['llm_called'])
        llm.assert_not_called()


class SearchDatabaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Product.objects.create(name='Alpha headphones', description='wireless sound', stock=1,
                                       embedding=[1.0]+[0.0]*767)
        cls.b = Product.objects.create(name='Beta keyboard', description='mechanical keyboard', stock=1,
                                       embedding=[0.0, 1.0]+[0.0]*766)
        Product.objects.create(name='Hidden headphones', stock=1, active=False,
                               embedding=[1.0]+[0.0]*767)

    def test_lexical_search(self):
        self.assertEqual([p.pk for p in keyword_search('headphones')], [self.a.pk])
        self.assertEqual([p.pk for p in fulltext_search('keyboard')], [self.b.pk])
        self.assertEqual(keyword_search('a !'), [])

    @patch('store.search.embed', return_value=[1.0]+[0.0]*767)
    def test_cosine_and_rrf(self, embed):
        found = vector_search('sound')
        self.assertEqual([p.pk for p in found], [self.a.pk, self.b.pk])
        self.assertAlmostEqual(found[0].dist, 0)
        self.assertAlmostEqual(found[1].dist, 1)
        fused = hybrid_search('keyboard')
        self.assertEqual(fused[0].pk, self.b.pk)
        self.assertAlmostEqual(fused[0].rrf, 1/61+1/62)

    def test_changed_text_invalidates_embedding(self):
        self.a.description = 'changed'
        self.a.save(update_fields=['description'])
        self.a.refresh_from_db()
        self.assertIsNone(self.a.embedding)

    @patch('store.embeddings.embed')
    def test_embedding_command_preserves_data_and_is_atomic(self, unused):
        article = Article.objects.create(title='Test', text='First paragraph.')
        old = Chunk.objects.create(article=article, text='old', embedding=[1.0]+[0.0]*767)
        with patch('store.management.commands.embed_all.embed', side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError):
                call_command('embed_all', stdout=StringIO())
        self.assertTrue(Chunk.objects.filter(pk=old.pk).exists())
        with patch('store.management.commands.embed_all.embed', return_value=[[1.0]+[0.0]*767]) as mocked:
            call_command('embed_all', stdout=StringIO())
            self.assertEqual(len(mocked.call_args.args[0]), 1)
        self.assertEqual(Product.objects.count(), 3)
        self.assertEqual(Chunk.objects.count(), 1)

    def test_page_and_api_validation(self):
        client = APIClient()
        self.assertEqual(client.get('/search/').status_code, 200)
        self.assertEqual(client.get('/ask/').status_code, 200)
        self.assertEqual(client.get('/api/search/?q=headphones&method=icontains').status_code, 200)
        for url in ['/api/search/', '/api/search/?q=x&method=bad', '/api/search/?q=x&k=21',
                    '/api/search/?q=x&k=0', '/api/search/?q=x&k=bad']:
            self.assertEqual(client.get(url).status_code, 400)
        cache.clear()
        for data in [{'question': ''}, {'question': 'x'*501}, {'question': 123}, ['bad']]:
            self.assertEqual(client.post('/api/ask/', data, format='json').status_code, 400)

    @patch('store.search_views.answer', return_value={'answer':'Білмеймін', 'grounded':True, 'sources':[], 'usage':{}})
    def test_throttle_anonymous_and_authenticated(self, mocked):
        for authenticated in (False, True):
            cache.clear()
            client = APIClient()
            if authenticated:
                client.force_authenticate(User.objects.create_user('ask-user'))
            for _ in range(10):
                self.assertEqual(client.post('/api/ask/', {'question':'test'}, format='json').status_code, 200)
            self.assertEqual(client.post('/api/ask/', {'question':'test'}, format='json').status_code, 429)
