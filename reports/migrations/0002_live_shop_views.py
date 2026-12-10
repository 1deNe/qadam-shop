from django.conf import settings
from django.db import migrations, models


VIEWS = {
    'reports_live_customer': '''SELECT u.id, u.username, u.date_joined, p.city, a.balance
        FROM auth_user u LEFT JOIN store_profile p ON p.user_id=u.id
        LEFT JOIN store_account a ON a.user_id=u.id WHERE NOT u.is_staff''',
    'reports_live_category': 'SELECT id, name FROM store_category',
    'reports_live_product': 'SELECT id, name, category_id, brand, price, stock, active FROM store_product',
    'reports_live_purchase': '''SELECT id, user_id AS customer_id, city, total,
        delivery_fee, payment, status, created_at FROM store_purchase''',
    'reports_live_item': '''SELECT id, purchase_id, product_id, product_name, quantity,
        unit_price FROM store_order WHERE purchase_id IS NOT NULL''',
}


def create_views(apps, schema_editor):
    # No copied data: every query reads the current shop records.
    for name, query in VIEWS.items():
        schema_editor.execute('CREATE VIEW '+name+' AS '+query)


def drop_views(apps, schema_editor):
    for name in reversed(VIEWS):
        schema_editor.execute('DROP VIEW IF EXISTS '+name)


class Migration(migrations.Migration):
    dependencies = [
        ('reports', '0001_lab12_reports'),
        ('store', '0002_category_favorite_profile_purchase_review_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.RunPython(create_views, drop_views),
        migrations.AddField(model_name='querylog', name='source',
                            field=models.CharField(max_length=10, default='training')),
    ]
