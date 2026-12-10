from time import perf_counter
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from store.models import Product, Article, Chunk
from store.embeddings import embed
from store.chunking import split_text


class Command(BaseCommand):
    help = '11-нұсқа: тауарларды және мақала бөліктерін векторлау'

    def add_arguments(self, parser):
        parser.add_argument('--all', action='store_true')

    def handle(self, *args, **options):
        started = perf_counter()
        products = Product.objects.select_related('category').order_by('pk')
        if not options['all']:
            products = products.filter(embedding__isnull=True)
        products = list(products)
        articles = list(Article.objects.order_by('pk'))
        chunks = [Chunk(article=a, text=t) for a in articles
                  for t in split_text(a.text, settings.CHUNK_MAX_CHARS)]
        texts = [p.text_for_embedding() for p in products]
        texts += [f'{c.article.title}: {c.text}' for c in chunks]
        vectors = embed(texts)
        for obj, vector in zip(products + chunks, vectors, strict=True):
            obj.embedding = vector
        # Generate first: an inference failure leaves old vectors/chunks intact.
        with transaction.atomic():
            Product.objects.bulk_update(products, ['embedding'], batch_size=100)
            Chunk.objects.filter(article__in=articles).delete()
            Chunk.objects.bulk_create(chunks, batch_size=100)
        self.stdout.write(f'{len(products)} тауар, {len(chunks)} бөлік, {perf_counter()-started:.1f} с')
