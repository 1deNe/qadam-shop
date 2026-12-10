import logging
from time import perf_counter
from django import forms
from django.shortcuts import render
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from .search import METHODS
from .rag import answer

logger = logging.getLogger(__name__)


class AskThrottle(SimpleRateThrottle):
    rate = '10/min'
    scope = 'lab13_ask'

    def get_cache_key(self, request, view):
        ident = f'user:{request.user.pk}' if request.user.is_authenticated else self.get_ident(request)
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class QuestionForm(forms.Form):
    question = forms.CharField(label='Сұрағыңыз', max_length=500, strip=True,
                               widget=forms.Textarea(attrs={'rows': 3, 'maxlength': 500}))


def search_page(request):
    q = request.GET.get('q', '').strip()
    columns, error = [], ''
    if len(q) > 500:
        error = 'Іздеу мәтіні 500 таңбадан аспауы керек.'
    elif q:
        for name, method in METHODS.items():
            started = perf_counter()
            try:
                products = method(q)
                columns.append({'name': name, 'products': products,
                                'ms': (perf_counter() - started) * 1000})
            except Exception:
                logger.exception('Search method unavailable: %s', name)
                columns.append({'name': name, 'error': 'Іздеу қызметі дайын емес. Кейінірек қайталаңыз.'})
    return render(request, 'store/search.html', {'q': q, 'columns': columns, 'error': error})


def ask_page(request):
    form = QuestionForm(request.POST if request.method == 'POST' else None)
    result, error, status = None, '', 200
    if request.method == 'POST' and form.is_valid():
        if not AskThrottle().allow_request(request, None):
            error, status = 'Минутына 10 сұраққа дейін. Біраз күтіңіз.', 429
        else:
            try:
                result = answer(form.cleaned_data['question'])
            except Exception:
                logger.exception('RAG service unavailable')
                error, status = 'Жауап қызметі уақытша қолжетімсіз. Кейінірек қайталаңыз.', 503
    return render(request, 'store/ask.html', {'form': form, 'result': result, 'error': error}, status=status)


@api_view(['GET'])
def api_search(request):
    q = request.query_params.get('q', '').strip()
    method = request.query_params.get('method', 'vector')
    try:
        k = int(request.query_params.get('k', '5'))
    except (ValueError, TypeError):
        return Response({'error': 'k бүтін сан болуы керек.'}, status=400)
    if not 1 <= len(q) <= 500 or method not in METHODS or not 1 <= k <= 20:
        return Response({'error': 'q: 1–500 таңба; method: icontains/fulltext/vector/hybrid; k: 1–20.'}, status=400)
    started = perf_counter()
    try:
        rows = METHODS[method](q, k)
        return Response({'method': method, 'ms': (perf_counter()-started)*1000,
            'results': [{'id': p.pk, 'name': p.name, 'price': str(p.price),
                         'dist': getattr(p, 'dist', None), 'rrf': getattr(p, 'rrf', None)} for p in rows]})
    except Exception:
        logger.exception('Search API unavailable')
        return Response({'error': 'Іздеу қызметі уақытша қолжетімсіз.'}, status=503)


@api_view(['POST'])
@throttle_classes([AskThrottle])
def api_ask(request):
    q = request.data.get('question') if isinstance(request.data, dict) else None
    if not isinstance(q, str) or not 1 <= len(q.strip()) <= 500:
        return Response({'error': 'question: 1–500 таңба.'}, status=400)
    try:
        return Response(answer(q.strip()))
    except Exception:
        logger.exception('RAG API unavailable')
        return Response({'error': 'Жауап қызметі уақытша қолжетімсіз.'}, status=503)
