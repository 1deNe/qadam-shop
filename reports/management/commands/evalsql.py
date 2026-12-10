import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from reports.evaluation import result_signature, classify_error
from reports.guard import run_readonly
from reports.llm import ask_sql, LLMServiceError
from reports.models import Dataset


class Command(BaseCommand):
    help = 'Measure real LLM execution accuracy on ten held-out questions for two prompt variants.'

    def add_arguments(self, parser):
        parser.add_argument('--variant', choices=['baseline','improved','both'], default='both')
        parser.add_argument('--output', default='results_lab12/evaluation.json')
        parser.add_argument('--delay', type=float, default=15, help='Seconds between calls for free-tier limits.')
        parser.add_argument('--resume', action='store_true', help='Continue saved results without repeating completed requests.')

    def handle(self, *args, **options):
        dataset = Dataset.objects.filter(name='lab12').first()
        if not dataset:
            raise CommandError('Run seed_reports first.')
        golden = json.loads((Path(__file__).resolve().parents[2]/'golden.json').read_text(encoding='utf-8'))
        variants = ['baseline','improved'] if options['variant']=='both' else [options['variant']]
        out = settings.BASE_DIR / options['output']
        out.parent.mkdir(parents=True, exist_ok=True)
        result = {'mode':'real_llm', 'model':settings.LLM_MODEL, 'reference_date':str(dataset.reference_date),
                  'evaluated_at':datetime.now(timezone.utc).isoformat(), 'variants':{}}
        if options['resume'] and out.exists():
            result = json.loads(out.read_text(encoding='utf-8'))
            if result['model'] != settings.LLM_MODEL or result['reference_date'] != str(dataset.reference_date):
                raise CommandError('Saved model/date differ. Use a separate output file.')
        for variant in variants:
            result['variants'].setdefault(variant, {'checks':[],'correct':0,'total':len(golden),'accuracy':0})
            checks = result['variants'][variant]['checks']
            completed = {c['id'] for c in checks}
            for case in golden:
                if case['id'] in completed:
                    continue
                expected_sql = case['sql'].replace('{reference_date}', str(dataset.reference_date))
                _, expected_rows = run_readonly(expected_sql)
                predicted_sql = ''; error = ''; actual_rows = []
                try:
                    predicted_sql = ask_sql(case['q'], variant, dataset.reference_date)
                    _, actual_rows = run_readonly(predicted_sql)
                    correct = result_signature(actual_rows) == result_signature(expected_rows)
                except LLMServiceError as exc:
                    raise CommandError(str(exc)+' Provider failure: evaluation stopped; remaining questions are unmeasured.') from None
                except ValueError as exc:
                    correct = False; error = str(exc)
                checks.append({**case, 'expected_sql':expected_sql, 'generated_sql':predicted_sql,
                               'expected_rows':expected_rows, 'actual_rows':actual_rows,
                               'correct':correct, 'error':error, 'error_type':classify_error(error,correct)})
                summary = result['variants'][variant]
                summary['correct'] = sum(item['correct'] for item in checks)
                summary['accuracy'] = round(summary['correct']/len(golden)*100,1)
                # Save after each question, so a long local run can be resumed/audited.
                out.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
                self.stdout.write(f'{variant} {case["id"]}/10: {"OK" if correct else "FAIL"} {case["q"]}')
                if error: self.stdout.write('  '+error)
                time.sleep(max(0, options['delay']))
            summary = result['variants'][variant]
            self.stdout.write(f'{variant}: {summary["correct"]}/{len(golden)} = {summary["accuracy"]}%')
        with out.with_suffix('.csv').open('w',newline='',encoding='utf-8-sig') as handle:
            writer = csv.writer(handle)
            writer.writerow(['variant','id','question','correct','error_type','generated_sql'])
            for variant, summary in result['variants'].items():
                for check in summary['checks']:
                    writer.writerow([variant,check['id'],check['q'],check['correct'],check['error_type'],check['generated_sql']])
        self.stdout.write(f'Saved: {out}')
