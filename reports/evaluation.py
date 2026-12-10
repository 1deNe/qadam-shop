from collections import Counter
from decimal import Decimal
from numbers import Number


def result_signature(rows):
    def normal(value):
        if isinstance(value, Number) and not isinstance(value, bool):
            return ('number', Decimal(str(value)).quantize(Decimal('0.000001')))
        return ('value', value)
    return Counter(tuple(normal(value) for value in row) for row in rows)


def classify_error(error, correct):
    if correct: return ''
    if not error: return 'Нәтиже сәйкес емес: бизнес-ереже / JOIN / күн / баған реті'
    if 'NO_ANSWER' in error: return 'NO_ANSWER'
    if 'қызметіне' in error: return 'LLM қосылымы'
    if 'баған' in error or 'схема' in error: return 'Схема немесе диалект'
    return 'SQL тексеру / орындау'
