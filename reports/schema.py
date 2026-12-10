from .models import Customer, Product, Order, OrderItem

REPORT_MODELS = (Customer, Product, Order, OrderItem)

LIVE_SCHEMA = {
    'reports_live_customer': {'id':'BIGINT', 'username':'TEXT', 'date_joined':'TIMESTAMP', 'city':'TEXT', 'balance':'DECIMAL'},
    'reports_live_category': {'id':'BIGINT', 'name':'TEXT'},
    'reports_live_product': {'id':'BIGINT', 'name':'TEXT', 'category_id':'BIGINT', 'brand':'TEXT', 'price':'DECIMAL', 'stock':'BIGINT', 'active':'BOOLEAN'},
    'reports_live_purchase': {'id':'BIGINT', 'customer_id':'BIGINT', 'city':'TEXT', 'total':'DECIMAL', 'delivery_fee':'DECIMAL', 'payment':'TEXT', 'status':'TEXT', 'created_at':'TIMESTAMP'},
    'reports_live_item': {'id':'BIGINT', 'purchase_id':'BIGINT', 'product_id':'BIGINT', 'product_name':'TEXT', 'quantity':'BIGINT', 'unit_price':'DECIMAL'},
}


def allowed_schema(source='training'):
    if source == 'live':
        return LIVE_SCHEMA
    if source != 'training':
        raise ValueError('Деректер көзі жарамсыз.')
    return {model._meta.db_table: {
        field.column: ('DECIMAL' if field.get_internal_type() == 'DecimalField' else
                       'TIMESTAMP' if field.get_internal_type() == 'DateTimeField' else
                       'BIGINT' if field.is_relation or 'Integer' in field.get_internal_type() or 'AutoField' in field.get_internal_type() else 'TEXT')
        for field in model._meta.concrete_fields
    } for model in REPORT_MODELS}


def schema_text(source='training'):
    return '\n'.join(f'{table}({", ".join(f"{col} {kind}" for col, kind in cols.items())})'
                     for table, cols in allowed_schema(source).items())


BUSINESS_RULES = '''
Relationships: reports_order.customer_id = reports_customer.id;
reports_orderitem.order_id = reports_order.id;
reports_orderitem.product_id = reports_product.id.
Sales, revenue, sold products, average check: ONLY orders with status = 'paid'.
Other statuses: 'new' and 'cancelled', never include these in sales.
Revenue = SUM(reports_orderitem.quantity * reports_orderitem.price).
Use the historical item price, NOT reports_product.price.
Average order value = total paid item revenue / COUNT(DISTINCT paid order id).
Do not AVG individual item subtotals. A JOIN repeats order rows.
For counts of orders after joining items, use COUNT(DISTINCT o.id).
For previous month use [date_trunc('month', reference_date) - interval '1 month',
date_trunc('month', reference_date)), NOT the previous 30 days.
These are synthetic educational data, unrelated to customers of the main store.
'''

LIVE_RULES = '''
This source contains LIVE shop data, not the synthetic lab dataset.
reports_live_customer contains registered non-staff users; username is their login,
date_joined is their actual registration timestamp; balance is their CURRENT
available shop wallet balance in KZT. Never calculate balance from purchases.
NULL balance means the wallet does not exist; do not invent a balance.
Use username (not full name) for a named customer. Usernames in questions may be
replaced by privacy tokens such as __person_1__; copy tokens exactly as SQL string literals.
Only project columns requested by the question; do not add IDs unless requested.
Relationships: purchase.customer_id = customer.id; item.purchase_id = purchase.id;
item.product_id = product.id; product.category_id = category.id.
Purchase statuses: new, processing, shipped, delivered, cancelled.
There is NO 'paid' status here. payment='wallet' means payment from shop balance,
payment='cod' means cash on delivery. Actual COD collection is not recorded.
For known paid revenue use payment='wallet' AND status <> 'cancelled'.
For order amounts use total; for item revenue use SUM(quantity * unit_price),
never current product price. Exclude cancelled purchases from sales.
Last one month means date_joined >= CURRENT_TIMESTAMP - INTERVAL '1 month'.
Previous calendar month means [date_trunc('month', CURRENT_DATE)-interval '1 month',
date_trunc('month', CURRENT_DATE)). Use current date, not the lab reference date.
Never request passwords, email, phone, address or authentication data.
'''
