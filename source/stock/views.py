from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from .forms import CategoryForm, StockItemForm
from .models import Category, StockItem

def initial_setup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            user.is_staff = True
            user.is_superuser = True
            user.save(update_fields=["is_staff", "is_superuser"])
            login(request, user)
            return redirect("dashboard")
    else:
        form = UserCreationForm()
    return render(request, "stock/setup.html", {"form": form})

@login_required
def dashboard(request):
    tab = request.GET.get("tab", "categories")
    if request.method == "POST":
        action = request.POST.get("action")
        form = CategoryForm(request.POST) if action == "category" else StockItemForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Category added." if action == "category" else "Stock item added.")
            return redirect(f"/stock/?tab={'categories' if action == 'category' else 'items'}")
    else:
        form = CategoryForm() if request.GET.get("add") == "category" else StockItemForm()
    return render(request, "stock/dashboard.html", {
        "categories": Category.objects.filter(active=True),
        "items": StockItem.objects.filter(active=True).select_related("category"),
        "tab": tab,
        "category_form": form if request.GET.get("add") == "category" else CategoryForm(),
        "item_form": form if request.GET.get("add") == "item" else StockItemForm(),
    })
