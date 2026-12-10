"""Exercise the real report view/provider/database with an existing staff account.

Writes a local HTML snapshot for screenshots and a small verification summary.
Never changes account passwords or sends database rows to the provider.
"""
import os
import sys
import re
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.test import Client
from django.test.utils import setup_test_environment
from reports.models import QueryLog

setup_test_environment()
user = User.objects.filter(is_active=True, is_staff=True).first()
if user is None:
    raise SystemExit('No existing active staff account.')
client = Client()
client.force_login(user)
response = client.post('/report/', {'question':'Клиенттер саны қанша?', 'variant':'improved'})
context = response.context
assert response.status_code == 200
assert not context.get('error'), context.get('error')
assert context['rows'] == [(50,)], 'Unexpected real report count'
entry = QueryLog.objects.filter(user=user).first()
assert entry and not entry.error and entry.row_count == 1
html = response.content.decode('utf-8')
def inline_css(match):
    path = finders.find(match.group(1))
    return '<style>'+Path(path).read_text(encoding='utf-8')+'</style>' if path else match.group(0)
html = re.sub(r'<link[^>]*href="/static/([^\"]+\.css)"[^>]*>', inline_css, html)
html = re.sub(r'<script[^>]*src="/static/[^\"]+"[^>]*></script>', '', html)
(ROOT/'tmp').mkdir(exist_ok=True)
(ROOT/'tmp/report_result.html').write_text(html, encoding='utf-8')
summary = {'mode':'real_provider_and_database', 'http_status':response.status_code,
           'question':'Клиенттер саны қанша?', 'sql':context['sql'], 'rows':context['rows'],
           'query_log_saved':True, 'staff_access_verified':True}
(ROOT/'results_lab12/ui_checks.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print('Real staff report POST: HTTP 200, count=50, SQL/result/log verified.')
