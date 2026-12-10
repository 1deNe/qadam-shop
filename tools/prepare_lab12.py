"""Private local backup and environment preparation. Never prints credentials."""
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import subprocess
from dotenv import dotenv_values, set_key

root = Path(__file__).resolve().parents[1]
env_file = root / '.env'
if not env_file.exists():
    # Reuse only the already-configured local PostgreSQL connection credentials.
    # No API keys or application secrets are copied from another project.
    local_db = dotenv_values(root.parent / 'diplom_django' / '.env')
    env_file.touch()
    values = {'DJANGO_SECRET_KEY':secrets.token_urlsafe(48), 'DB_NAME':'lab9_shop',
              'DB_USER':local_db.get('DB_USER','postgres'),
              'DB_PASSWORD':os.environ.get('DB_PASSWORD') or local_db.get('DB_PASSWORD',''),
              'DB_HOST':local_db.get('DB_HOST','127.0.0.1'),'DB_PORT':local_db.get('DB_PORT','5432'),
              'LLM_BASE_URL':'http://127.0.0.1:11434/v1', 'LLM_API_KEY':'ollama',
              'LLM_MODEL':'qwen2.5-coder:1.5b','LLM_TIMEOUT':'120'}
    for key, value in values.items():
        set_key(str(env_file), key, value)
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import sys
sys.path.insert(0,str(root))
import django
django.setup()
from django.conf import settings
from django.db import connection
out = root/'backups'/('database_before_lab12_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
out.mkdir(parents=True)
db = settings.DATABASES['default']
env = os.environ.copy(); env['PGPASSWORD'] = db['PASSWORD']
subprocess.run([r'C:\Program Files\PostgreSQL\18\bin\pg_dump.exe','-h',db['HOST'],'-p',str(db['PORT']),
                '-U',db['USER'],'-d',db['NAME'],'-Fc','-f',str(out/'database.dump')],env=env,check=True)
counts={}
with connection.cursor() as cursor:
    for table in ['auth_user','store_product','store_purchase','store_order','store_account','store_profile']:
        cursor.execute('SELECT count(*) FROM '+table)
        counts[table]=cursor.fetchone()[0]
(out/'counts.json').write_text(json.dumps(counts,indent=2),encoding='utf-8')
print('Database backup:',out)
print('Original row counts:',counts)
