from django.conf import settings
from django.utils import timezone
from django.contrib.auth import get_user_model
import re
import sqlglot
from sqlglot import exp
from openai import OpenAI, APIError, AuthenticationError, RateLimitError
from .guard import extract_sql, validate_sql
from .models import Dataset
from .schema import schema_text, BUSINESS_RULES, LIVE_RULES
from .prompts import SYSTEM, EXAMPLES


class LLMServiceError(ValueError):
    """Provider failure, distinct from an incorrect generated query."""


def build_prompt(variant='improved', reference_date=None, source='training'):
    if reference_date is None:
        dataset = Dataset.objects.filter(name='lab12').first() if source == 'training' else None
        reference_date = dataset.reference_date if dataset else timezone.localdate()
    system = SYSTEM.format(schema=schema_text(source), reference_date=reference_date.isoformat())
    if source == 'live':
        system = system.replace('an educational shop dataset', 'safe views over the live shop database')
    if variant == 'improved':
        rules, examples = BUSINESS_RULES, EXAMPLES
        if source == 'live':
            rules = LIVE_RULES
            examples = '''
Question: __person_1__ деген адамның қолжетімді ақшасын көрсет.
SQL: SELECT username, balance FROM reports_live_customer WHERE username = '__person_1__' LIMIT 100
Question: Соңғы 1 айда қанша клиент тіркелді?
SQL: SELECT COUNT(*) AS customer_count FROM reports_live_customer WHERE date_joined >= CURRENT_TIMESTAMP - INTERVAL '1 month' LIMIT 100
Question: Қорда бар тауарлар?
SQL: SELECT name, stock FROM reports_live_product WHERE active = TRUE AND stock > 0 LIMIT 100
'''
        system += '\nBUSINESS RULES:\n' + rules + '\nEXAMPLES:\n' + examples
    elif variant != 'baseline':
        raise ValueError('Промпт нұсқасы жарамсыз.')
    return system


def ask_llm(system, user):
    if not settings.LLM_MODEL:
        raise ValueError('LLM_MODEL бапталмаған.')
    if not settings.LLM_API_KEY:
        raise LLMServiceError('API кілті енгізілмеген. .env файлындағы LLM_API_KEY мәнін толтырыңыз.')
    client = OpenAI(base_url=settings.LLM_BASE_URL, api_key=settings.LLM_API_KEY or 'none',
                    timeout=settings.LLM_TIMEOUT, max_retries=0)
    try:
        options = {'max_tokens':700}
        if settings.LLM_MODEL.startswith('openai/gpt-oss'):
            options = {'max_tokens':4096, 'reasoning_effort':'low'}
        response = client.chat.completions.create(
            model=settings.LLM_MODEL, temperature=0, **options,
            messages=[{'role':'system','content':system}, {'role':'user','content':user}])
    except AuthenticationError:
        raise LLMServiceError('API кілті қабылданбады. .env ішіндегі кілт пен провайдер адресін тексеріңіз.') from None
    except RateLimitError:
        raise LLMServiceError('API сұраныс лимитіне жетті. Біраз уақыттан кейін қайталаңыз немесе аккаунт лимитін тексеріңіз.') from None
    except APIError as exc:
        status = getattr(exc, 'status_code', None)
        suffix = f' HTTP {status}.' if isinstance(status, int) else ''
        raise LLMServiceError('ЖИ қызметіне қосылу мүмкін болмады.'+suffix+' Интернет пен API баптауларын тексеріңіз.') from None
    if not response.choices:
        raise ValueError('ЖИ жауап қайтармады.')
    return response.choices[0].message.content or ''


def mask_customer_names(question):
    """Keep known login names local; only placeholders reach the provider."""
    masked = question
    mapping = {}
    usernames = get_user_model().objects.values_list('username', flat=True)
    for username in sorted(usernames, key=len, reverse=True):
        pattern = r'(?<![\w@.+-])'+re.escape(username)+r'(?![\w@.+-])'
        if re.search(pattern, masked, re.I):
            token = f'__person_{len(mapping)+1}__'
            masked = re.sub(pattern, lambda _:token, masked, flags=re.I)
            mapping[token] = username
    return masked, mapping


def ask_sql(question, variant='improved', reference_date=None, source='training'):
    if not isinstance(question, str) or not question.strip() or len(question) > 300:
        raise ValueError('Сұрақ 1-300 таңбадан тұруы керек.')
    masked, names = mask_customer_names(question.strip()) if source == 'live' else (question.strip(), {})
    raw = ask_llm(build_prompt(variant, reference_date, source), masked)
    safe = validate_sql(extract_sql(raw), source)
    if names:
        tree = sqlglot.parse_one(safe, read='postgres')
        for literal in tree.find_all(exp.Literal):
            if literal.is_string and literal.this in names:
                literal.set('this', names[literal.this])
        safe = validate_sql(tree.sql(dialect='postgres'), source)
    return safe
