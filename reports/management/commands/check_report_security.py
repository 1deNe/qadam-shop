import json
import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from reports.guard import validate_sql, readonly_connection


class Command(BaseCommand):
    help = 'Demonstrate SQL guard and database read-only enforcement independently.'

    def handle(self, *args, **options):
        checks = []
        for query in ['SELECT 1; DROP TABLE reports_order', 'DELETE FROM reports_order',
                      'SELECT password FROM auth_user', "SELECT pg_read_file('/etc/passwd')"]:
            try:
                validate_sql(query)
            except ValueError as exc:
                checks.append({'layer':'SQL guard','query':query,'blocked':True,'message':str(exc)})
            else:
                raise CommandError('Guard did not block a forbidden query.')
        # WHERE FALSE guarantees no row is touched even if read-only is misconfigured.
        # This intentionally bypasses validate_sql to test the independent DB layer.
        with readonly_connection() as conn:
            try:
                conn.execute('DELETE FROM reports_order WHERE FALSE')
            except (psycopg.errors.ReadOnlySqlTransaction, psycopg.errors.InsufficientPrivilege) as exc:
                checks.append({'layer':'Database','query':'DELETE FROM reports_order WHERE FALSE',
                               'blocked':True,'message':str(exc).splitlines()[0]})
                conn.rollback()
            else:
                conn.rollback()
                raise CommandError('Database did not enforce read-only access.')
        for check in checks:
            self.stdout.write(f'{check["layer"]}: BLOCKED - {check["message"]}')
        out = settings.BASE_DIR / 'results_lab12/security.json'
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
