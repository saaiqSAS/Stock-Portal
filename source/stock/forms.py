from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from .models import Category, StockItem, UserProfile

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "code"]
        widgets = {"name": forms.TextInput(attrs={"placeholder": "Category name"}), "code": forms.TextInput(attrs={"placeholder": "Auto-generated", "maxlength": 5, "pattern": "[A-Za-z0-9]{5}"})}

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip().upper()
        if code and (len(code) != 5 or not code.isalnum()):
            raise forms.ValidationError("Category code must contain exactly 5 letters or numbers.")
        return code

class CategoryEditForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"placeholder": "Category name"})}

class StockItemForm(forms.ModelForm):
    class Meta:
        model = StockItem
        fields = ["item_code", "category", "name", "image", "balance", "physical_count"]
        widgets = {
            "item_code": forms.TextInput(attrs={"readonly": "readonly", "placeholder": "Select a category"}),
            "name": forms.TextInput(attrs={"placeholder": "Item name"}),
            "balance": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "physical_count": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

class PortalUserCreationForm(UserCreationForm):
    role = forms.ChoiceField(choices=UserProfile.Role.choices, label="User type")
    class Meta:
        model = get_user_model()
        fields = ["username", "first_name", "last_name", "email", "role", "password1", "password2"]
        widgets = {"username": forms.TextInput(attrs={"placeholder": "Username"}), "first_name": forms.TextInput(attrs={"placeholder": "First name"}), "last_name": forms.TextInput(attrs={"placeholder": "Last name"}), "email": forms.EmailInput(attrs={"placeholder": "Email address"})}
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            UserProfile.objects.update_or_create(user=user, defaults={"role": self.cleaned_data["role"]})
        return user

class PortalUserEditForm(forms.ModelForm):
    role = forms.ChoiceField(choices=UserProfile.Role.choices, label="User type")
    class Meta:
        model = get_user_model()
        fields = ["username", "first_name", "last_name", "email", "role", "is_active"]
        widgets = {"username": forms.TextInput(attrs={"readonly": "readonly"}), "first_name": forms.TextInput(), "last_name": forms.TextInput(), "email": forms.EmailInput()}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].initial = getattr(getattr(self.instance, "stock_profile", None), "role", UserProfile.Role.CUSTOMER)
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            UserProfile.objects.update_or_create(user=user, defaults={"role": self.cleaned_data["role"]})
        return user
