from django.contrib import admin
from .models import QueryLog


@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = ['created_at','user','question','source','variant','row_count','duration_ms','has_error']
    list_filter = ['source','variant','created_at']
    search_fields = ['question','sql','error']
    readonly_fields = ['user','question','source','variant','sql','error','row_count','duration_ms','created_at']

    @admin.display(boolean=True, description='Қате')
    def has_error(self, obj):
        return bool(obj.error)

    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
