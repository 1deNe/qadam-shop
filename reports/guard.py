"""Parse and restrict SQL, then execute through a separate read-only connection."""
from contextlib import contextmanager
import re
import psycopg
import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope
from sqlglot.optimizer.qualify import qualify
from django.conf import settings
from django.db import connection
from .schema import allowed_schema

MAX_ROWS = 100
SAFE_FUNCTIONS = {
    'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'ROUND', 'ABS', 'COALESCE', 'NULLIF',
    'LOWER', 'UPPER', 'LENGTH', 'CHAR_LENGTH', 'CAST', 'TRY_CAST', 'EXTRACT',
    'DATE_TRUNC', 'TIMESTAMP_TRUNC', 'CURRENT_DATE', 'CURRENT_TIMESTAMP',
    'TO_CHAR', 'TIME_TO_STR', 'DATE', 'GREATEST', 'LEAST',
    'CASE', 'IF', 'AND', 'OR', 'NOT', 'CONCAT', 'CONCAT_WS', 'ROW_NUMBER', 'RANK', 'DENSE_RANK',
}


def extract_sql(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('ЖИ бос жауап берді.')
    if text.strip() == 'NO_ANSWER':
        raise ValueError('Бұл сұраққа қолжетімді деректерден жауап табылмады (NO_ANSWER).')
    fenced = re.fullmatch(r'\s*```(?:sql|postgresql)?\s*([\s\S]*?)```\s*', text, re.I)
    return (fenced.group(1) if fenced else text).strip()


def validate_sql(sql, source='training'):
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 15000:
        raise ValueError('SQL бос немесе тым ұзын.')
    try:
        statements = sqlglot.parse(sql, read='postgres')
    except sqlglot.errors.ParseError:
        raise ValueError('SQL синтаксисі жарамсыз.') from None
    if len(statements) != 1 or statements[0] is None:
        raise ValueError('Тек бір сұраныс рұқсат.')
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise ValueError('Тек SELECT рұқсат.')
    forbidden = (exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock, exp.Parameter, exp.Placeholder)
    if any(isinstance(node, forbidden) for node in tree.walk()):
        raise ValueError('Тыйым салынған операция немесе параметр.')
    if any(node.args.get('recursive') for node in tree.find_all(exp.With)):
        raise ValueError('Рекурсивті сұраныс рұқсат етілмейді.')
    schema = allowed_schema(source)
    for scope in traverse_scope(tree):
        for _, source in scope.selected_sources.values():
            if isinstance(source, exp.Table):
                if source.name not in schema or source.catalog or source.db not in ('', 'public'):
                    raise ValueError('Рұқсатсыз кесте. Таңдалған есеп көзінің кестелерін ғана қолданыңыз.')
    for fn in tree.find_all(exp.Func):
        name = fn.name.upper() if isinstance(fn, exp.Anonymous) else fn.sql_name()
        if name not in SAFE_FUNCTIONS:
            raise ValueError(f'Рұқсатсыз SQL функциясы: {name}.')
    try:
        qualify(tree.copy(), dialect='postgres', schema=schema, validate_qualify_columns=True)
    except (sqlglot.errors.OptimizeError, sqlglot.errors.SchemaError):
        raise ValueError('Кесте, баған немесе байланыс схемаға сәйкес емес.') from None
    limit = tree.args.get('limit')
    if limit is None:
        tree = tree.limit(MAX_ROWS)
    else:
        value = limit.expression
        if not isinstance(value, exp.Literal) or not value.is_int or int(value.this) < 1:
            raise ValueError('LIMIT оң бүтін сан болуы керек.')
        if int(value.this) > MAX_ROWS:
            tree = tree.limit(MAX_ROWS)
    offset = tree.args.get('offset')
    if offset and (not isinstance(offset.expression, exp.Literal) or not offset.expression.is_int or int(offset.expression.this) > 10000):
        raise ValueError('OFFSET тым үлкен немесе жарамсыз.')
    return tree.sql(dialect='postgres', comments=False)


@contextmanager
def readonly_connection():
    db = connection.settings_dict
    testing = settings.REPORTS_TESTING and str(db['NAME']).startswith('test_')
    user = db['USER'] if testing else settings.REPORT_DB_USER
    password = db['PASSWORD'] if testing else settings.REPORT_DB_PASSWORD
    if not password:
        raise ValueError('Есепке арналған read-only қосылым дайын емес. setup_report_reader командасын орындаңыз.')
    with psycopg.connect(dbname=str(db['NAME']), user=user, password=password,
                         host=db['HOST'], port=db['PORT'], connect_timeout=5,
                         application_name='qadam_reports_readonly') as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('statement_timeout', '3000', true)")
            cur.execute("SELECT set_config('lock_timeout', '1000', true)")
            cur.execute("SELECT set_config('search_path', 'pg_catalog,public', true)")
        yield conn


def run_readonly(sql, source='training'):
    # Validation is repeated here so callers cannot accidentally skip it.
    safe = validate_sql(sql, source)
    try:
        with readonly_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(safe)
                return [column.name for column in cur.description], cur.fetchmany(MAX_ROWS)
    except psycopg.errors.QueryCanceled:
        raise ValueError('Сұраныс 3 секундтан асты және тоқтатылды.') from None
    except psycopg.Error:
        raise ValueError('SQL-ді орындау мүмкін болмады. Бағандарды және PostgreSQL синтаксисін тексеріңіз.') from None
