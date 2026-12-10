"""Compare pre-lab13 public table contents, ignoring only the new vector column."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.db import connection

before = json.loads((ROOT/'backups/before_lab13/data_snapshot.json').read_text())
checks = {}
with connection.cursor() as cursor:
    for table, expected in before.items():
        condition = ''
        if table == 'auth_permission':
            condition = " WHERE content_type_id NOT IN (SELECT id FROM django_content_type WHERE app_label='store' AND model IN ('article','chunk'))"
        cursor.execute('SELECT row_to_json(t)::text FROM '+connection.ops.quote_name(table)+' t'+condition+' ORDER BY 1')
        rows = [row[0] for row in cursor.fetchall()]
        if table == 'store_product':
            # row_to_json preserves original column order; the new column is appended.
            rows = [row.rsplit(',"embedding":', 1)[0]+'}' for row in rows]
            rows.sort()
        actual = {'count': len(rows), 'sha256': hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
        checks[table] = {'unchanged': actual == expected, 'count': len(rows)}
dest = ROOT/'results_lab13/data_preservation.json'
dest.write_text(json.dumps(checks, indent=2), encoding='utf-8')
print(json.dumps(checks, indent=2))
if not all(row['unchanged'] for row in checks.values()):
    raise SystemExit('Existing data changed; inspect the comparison.')
