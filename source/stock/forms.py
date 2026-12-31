from django import forms
from .models import Category, StockItem

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"placeholder": "Category name"})}

class StockItemForm(forms.ModelForm):
    class Meta:
        model = StockItem
        fields = ["item_code", "category", "name", "image", "balance", "physical_count"]
        widgets = {
            "item_code": forms.TextInput(attrs={"placeholder": "e.g. ST-0001"}),
            "name": forms.TextInput(attrs={"placeholder": "Item name"}),
            "balance": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "physical_count": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }
