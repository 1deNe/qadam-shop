import time
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from django.contrib.auth import get_user_model
from store.models import Product as ShopProduct, Purchase
from .forms import AskForm
from .llm import ask_sql
from .guard import run_readonly
from .models import QueryLog, Dataset, Customer, Product, Order


@staff_member_required(login_url='login')
@require_http_methods(['GET', 'POST'])
@never_cache
def report(request):
    source = (request.POST.get('source') or 'training') if request.method == 'POST' else request.GET.get('source','live')
    if source not in ('live','training'): source = 'live'
    form = AskForm(request.POST if request.method == 'POST' else None, initial={'source':source})
    context = {'form':form, 'source':source, 'dataset':Dataset.objects.filter(name='lab12').first()}
    if source == 'live':
        context['counts'] = {'customers':get_user_model().objects.filter(is_staff=False).count(),
                             'products':ShopProduct.objects.count(), 'orders':Purchase.objects.count()}
    else:
        context['counts'] = {'customers':Customer.objects.count(), 'products':Product.objects.count(), 'orders':Order.objects.count()}
    if request.method == 'POST' and form.is_valid():
        started = time.monotonic()
        question = form.cleaned_data['question']
        variant = form.cleaned_data['variant']
        source = form.cleaned_data['source']
        try:
            context['sql'] = ask_sql(question, variant, source=source)
            context['cols'], context['rows'] = run_readonly(context['sql'], source=source)
            context['executed'] = True
        except ValueError as exc:
            context['error'] = str(exc)
        QueryLog.objects.create(user=request.user, question=question, variant=variant, source=source,
            sql=context.get('sql',''), error=context.get('error',''),
            row_count=len(context.get('rows',[])), duration_ms=int((time.monotonic()-started)*1000))
    context['recent'] = QueryLog.objects.filter(user=request.user)[:5]
    return render(request, 'reports/report.html', context)
