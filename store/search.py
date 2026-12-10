import re
from collections import defaultdict
from django.db.models import Q
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from pgvector.django import CosineDistance
from .models import Product
from .embeddings import embed


def keyword_search(q, k=5):
    terms = [t for t in re.findall(r'\w+', q) if len(t) > 2]
    if not terms:
        return []
    condition = Q()
    for term in terms:
        condition |= Q(name__icontains=term) | Q(description__icontains=term)
    return list(Product.objects.filter(active=True).filter(condition).order_by('pk')[:k])


def fulltext_search(q, k=5):
    terms = re.findall(r'\w+', q)
    if not terms:
        return []
    query = SearchQuery(' OR '.join(terms), search_type='websearch', config='simple')
    vector = SearchVector('name', 'description', config='simple')
    return list(Product.objects.filter(active=True).annotate(rank=SearchRank(vector, query))
                .filter(rank__gt=0).order_by('-rank', 'pk')[:k])


def vector_search(q, k=5):
    return list(Product.objects.filter(active=True, embedding__isnull=False)
                .annotate(dist=CosineDistance('embedding', embed(q, 'query'))).order_by('dist')[:k])


def hybrid_search(q, k=5, c=60):
    scores, objects = defaultdict(float), {}
    for results in (fulltext_search(q, 20), vector_search(q, 20)):
        for rank, obj in enumerate(results, 1):
            scores[obj.pk] += 1 / (c + rank)
            objects[obj.pk] = obj
    result = []
    for pk in sorted(scores, key=lambda pk: (-scores[pk], pk))[:k]:
        objects[pk].rrf = scores[pk]
        result.append(objects[pk])
    return result


METHODS = {'icontains': keyword_search, 'fulltext': fulltext_search,
           'vector': vector_search, 'hybrid': hybrid_search}
