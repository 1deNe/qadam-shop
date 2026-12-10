import json
from django.conf import settings
from django.core.management.base import BaseCommand
from store.rag import answer, retrieve_chunks

QUESTIONS = [
    'Қала ішінде жеткізу қанша тұрады?',
    'Жеткізу неше жұмыс күнінде келеді?',
    'Тапсырысты алған кезде төлей аламын ба?',
    'Дүкен қай қалада орналасқан?',
    'Тауарды қанша күнде қайтаруға болады?',
]


class Command(BaseCommand):
    help = 'Бес RAG сұрағы: дереккөз, grounded, токен және базада жоқ жауап'

    def add_arguments(self, parser):
        parser.add_argument('--retrieve-only', action='store_true')

    def handle(self, *args, **options):
        results = []
        for q in QUESTIONS:
            chunks = retrieve_chunks(q)
            row = {'question': q, 'distances': [{'title': c.article.title, 'dist': float(c.dist)} for c in chunks]}
            if not options['retrieve_only']:
                try:
                    row.update(answer(q))
                except Exception as exc:
                    row['error'] = type(exc).__name__
            results.append(row)
            self.stdout.write(json.dumps(row, ensure_ascii=False))
        dest = settings.BASE_DIR / 'results_lab13'; dest.mkdir(exist_ok=True)
        filename = 'rag_retrieval.json' if options['retrieve_only'] else 'rag.json'
        (dest/filename).write_text(json.dumps({'max_dist': settings.RAG_MAX_DIST, 'results': results}, ensure_ascii=False, indent=2), encoding='utf-8')
