import json
from time import perf_counter
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from store.search import METHODS
from store.embeddings import embed
from store.evaluation import recall_at_k, mrr


class Command(BaseCommand):
    help = 'Төрт іздеу әдісінің Recall@5, MRR@5 және уақытын өлшеу'

    def add_arguments(self, parser):
        parser.add_argument('--data', default=str(settings.BASE_DIR / 'data/eval.json'))
        parser.add_argument('--output', default=str(settings.BASE_DIR / 'results_lab13/search.json'))

    def handle(self, *args, **options):
        questions = json.loads(Path(options['data']).read_text(encoding='utf-8'))
        if not questions:
            raise CommandError('Бағалау сұрақтары бос.')
        start = perf_counter()
        embed('Жылыту сұрағы', 'query')
        warmup_ms = (perf_counter()-start)*1000
        result = {'model': settings.EMBEDDING_MODEL, 'questions': len(questions),
                  'warmup_ms': warmup_ms, 'methods': {}}
        for name, method in METHODS.items():
            details = []
            for q, relevant in questions:
                start = perf_counter()
                found = [p.pk for p in method(q, 5)]
                details.append({'question': q, 'relevant': relevant, 'found': found,
                    'recall_at_5': recall_at_k(found, relevant), 'rr': mrr(found, relevant),
                    'ms': (perf_counter()-start)*1000})
            averages = {key: sum(r[key] for r in details)/len(details)
                        for key in ('recall_at_5', 'rr', 'ms')}
            result['methods'][name] = {**averages, 'details': details}
            self.stdout.write(f"{name:10} Recall@5={averages['recall_at_5']:.4f} MRR@5={averages['rr']:.4f} {averages['ms']:.1f} ms")
        dest = Path(options['output']); dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
