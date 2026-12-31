from django.contrib import admin
from .models import Category, StockItem, StockTransaction, StockRequest, StockRequestLine, AuditLog

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin): list_display = ("name", "active"); search_fields = ("name",)

@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin): list_display = ("name", "category", "unit", "active"); list_filter = ("category", "active"); search_fields = ("name",)

@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin): list_display = ("item", "kind", "quantity", "po_number", "created_at"); list_filter = ("kind",); search_fields = ("po_number", "reference", "item__name"); readonly_fields = ("created_at",)

class LineInline(admin.TabularInline): model = StockRequestLine; extra = 0

@admin.register(StockRequest)
class StockRequestAdmin(admin.ModelAdmin): list_display = ("id", "requester", "status", "created_at"); list_filter = ("status",); inlines = (LineInline,)

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin): list_display = ("action", "actor", "object_type", "created_at"); readonly_fields = ("created_at",)
