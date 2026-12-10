import ast
import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from store.models import Article, Product


class Command(BaseCommand):
    help = 'Бар дүкен ақпаратынан мақалалар және каталогқа сай 16+5 бағалау сұрағын дайындау'

    def handle(self, *args, **options):
        # Read the existing public policy texts verbatim; do not invent shop rules.
        module = ast.parse((settings.BASE_DIR / 'store/views.py').read_text(encoding='utf-8-sig'))
        info = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'info')
        content = ast.literal_eval(info.body[0].value)
        for title, text in content.values():
            Article.objects.get_or_create(title=title, defaults={'text': text})
        source = settings.BASE_DIR / 'data' / 'eval_names.json'
        questions = json.loads(source.read_text(encoding='utf-8'))
        rows = []
        for q, names in questions:
            ids = list(Product.objects.filter(active=True, name__in=names).order_by('pk').values_list('pk', flat=True))
            if len(ids) != len(names):
                raise CommandError(f'Каталогта эталон тауар табылмады: {q}')
            rows.append([q, ids])
        (settings.BASE_DIR / 'data/eval.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
        self.stdout.write(f'{len(content)} мақала; {len(rows)} сұрақ. Бар тауарлар өзгертілмеді.')
