import os
import secrets
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from dotenv import set_key
from psycopg import sql
from reports.schema import allowed_schema


class Command(BaseCommand):
    help = 'Grant SELECT on training tables and safe live shop views, never on raw auth tables.'

    def handle(self, *args, **options):
        name = settings.REPORT_DB_USER
        password = settings.REPORT_DB_PASSWORD
        with connection.cursor() as cursor:
            cursor.execute('SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=%s', [name])
            existing = cursor.fetchone()
            if existing:
                if not password:
                    raise CommandError('Reader role already exists but REPORT_DB_PASSWORD is absent. Supply its password; it will not be reset.')
                if not existing[0] or any(existing[1:]):
                    raise CommandError('Existing reader role is privileged or cannot log in. Use a different REPORT_DB_USER.')
            else:
                password = password or secrets.token_urlsafe(32)
                cursor.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT').format(sql.Identifier(name), sql.Literal(password)))
            cursor.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(sql.Identifier(name)))
            cursor.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '3s'").format(sql.Identifier(name)))
            cursor.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(connection.settings_dict['NAME']), sql.Identifier(name)))
            cursor.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(sql.Identifier(name)))
            for table in [*allowed_schema('training'), *allowed_schema('live')]:
                cursor.execute(sql.SQL('GRANT SELECT ON TABLE {} TO {}').format(sql.Identifier(table), sql.Identifier(name)))
        env_file = settings.BASE_DIR / '.env'
        env_file.touch(exist_ok=True)
        set_key(str(env_file), 'REPORT_DB_USER', name)
        set_key(str(env_file), 'REPORT_DB_PASSWORD', password)
        settings.REPORT_DB_PASSWORD = password
        self.stdout.write('Read-only report login ready. Password saved only in local .env (not printed).')
