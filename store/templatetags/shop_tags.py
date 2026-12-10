from django import template
register = template.Library()

@register.filter
def money(value):
    try:
        return f"{float(value):,.0f}".replace(",", " ") + " ₸"
    except (TypeError, ValueError):
        return "0 ₸"

@register.simple_tag(takes_context=True)
def query_replace(context, **kwargs):
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()
