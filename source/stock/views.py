from django.contrib import messages
from django.contrib.auth import login, get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required, user_passes_test
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.core.files.base import ContentFile
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import mimetypes
import uuid
import re
import base64
import hashlib
import hmac
import json
import time
import secrets
from datetime import datetime, timezone as dt_timezone
from .forms import CategoryEditForm, CategoryForm, PortalUserCreationForm, PortalUserEditForm, StockItemForm
from .models import Category, StockItem, UserProfile

def _can_manage_users(user):
    return user.is_superuser or getattr(getattr(user, "stock_profile", None), "role", None) == UserProfile.Role.MANAGER

def _manager_required(view):
    return user_passes_test(_can_manage_users, login_url="login")(view)

def _b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

def _unb64(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def _sso_secrets():
    raw = getattr(settings, "PORTAL_SSO_ISSUERS", "{}")
    try:
        issuers = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        issuers = {}
    if not issuers and getattr(settings, "PORTAL_SSO_SECRET", ""):
        issuers = {"default": settings.PORTAL_SSO_SECRET}
    file_path = settings.DATA_DIR / "sso_settings.json"
    try:
        file_settings = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(file_settings.get("issuers"), dict):
            issuers.update(file_settings["issuers"])
        if not issuers and file_settings.get("secret"):
            issuers["default"] = file_settings["secret"]
    except (OSError, ValueError, TypeError):
        pass
    return {str(key): str(value) for key, value in issuers.items() if value}

def _read_sso_file():
    path = settings.DATA_DIR / "sso_settings.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}

def _write_sso_file(value):
    path = settings.DATA_DIR / "sso_settings.json"
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temp.replace(path)

def _verify_sso_token(token):
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        raise ValueError("Invalid SSO token format.")
    payload_part, signature_part = parts[1], parts[2]
    payload = json.loads(_unb64(payload_part).decode("utf-8"))
    issuer = str(payload.get("iss", ""))
    secret = _sso_secrets().get(issuer)
    if not secret:
        raise ValueError("This SSO issuer is not configured.")
    expected = _b64(hmac.new(secret.encode("utf-8"), f"v1.{payload_part}".encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, signature_part):
        raise ValueError("Invalid SSO signature.")
    now = int(time.time())
    if not payload.get("sub") or not payload.get("jti") or int(payload.get("exp", 0)) < now or int(payload.get("iat", now)) > now + 30:
        raise ValueError("SSO token is expired or not yet valid.")
    if payload.get("aud") != "stock-portal":
        raise ValueError("SSO token audience is invalid.")
    return payload

def _create_sso_token(payload, secret):
    payload_part = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _b64(hmac.new(secret.encode("utf-8"), f"v1.{payload_part}".encode("ascii"), hashlib.sha256).digest())
    return f"v1.{payload_part}.{signature}"

def _download_image(url):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("The image link must start with http:// or https://.")
    request = Request(url, headers={"User-Agent": "StockPortal/1.0"})
    with urlopen(request, timeout=12) as response:
        content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].lower()
        if not content_type.startswith("image/"):
            raise ValueError("That link does not point to an image.")
        data = response.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise ValueError("The image is larger than the 5 MB limit.")
    extension = mimetypes.guess_extension(content_type) or ".jpg"
    return ContentFile(data, name=f"{uuid.uuid4().hex}{extension}")

def _category_code(name):
    letters = re.sub(r"[^A-Za-z0-9]", "", name).upper()
    return (letters + "XXXXX")[:5]

def _next_item_code(category):
    prefix = category.code.upper()
    used = set(StockItem.objects.filter(category=category, item_code__startswith=f"{prefix}-").values_list("item_code", flat=True))
    number = 1
    while f"{prefix}-{number:04d}" in used:
        number += 1
    return f"{prefix}-{number:04d}"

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
            if action == "category":
                if not form.cleaned_data.get("code"):
                    base = _category_code(form.cleaned_data["name"])
                    code = base
                    suffix = 1
                    while Category.objects.filter(code=code).exists():
                        code = f"{base[:4]}{suffix % 10}"
                        suffix += 1
                    form.instance.code = code
                category = form.save()
            else:
                item = form.save(commit=False)
                item.item_code = _next_item_code(item.category)
                image_url = request.POST.get("image_url", "").strip()
                if image_url and not item.image:
                    try:
                        image_file = _download_image(image_url)
                        item.image.save(image_file.name, image_file, save=False)
                    except Exception as exc:
                        form.add_error("image", f"Could not download image: {exc}")
                        return render(request, "stock/dashboard.html", {"categories": Category.objects.filter(active=True), "items": StockItem.objects.filter(active=True).select_related("category"), "tab": "items", "category_form": CategoryForm(), "item_form": form})
                item.save()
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
        "unassigned_items": StockItem.objects.filter(category__isnull=True).order_by("item_code"),
    })

@login_required
def next_item_code(request):
    category_id = request.GET.get("category")
    try:
        category = Category.objects.get(pk=category_id, active=True)
    except (Category.DoesNotExist, TypeError, ValueError):
        return JsonResponse({"code": ""}, status=404)
    return JsonResponse({"code": _next_item_code(category)})

def sso_login(request):
    token = request.POST.get("token", "") if request.method == "POST" else request.GET.get("token", "")
    try:
        payload = _verify_sso_token(token)
        issuer, subject = str(payload["iss"]), str(payload["sub"])
        with transaction.atomic():
            from .models import SSOReplay
            SSOReplay.objects.create(jti=str(payload["jti"]), issuer=issuer, expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=dt_timezone.utc))
            profile = UserProfile.objects.select_related("user").filter(external_issuer=issuer, external_subject=subject).first()
            role = payload.get("role", UserProfile.Role.CUSTOMER)
            if role not in {UserProfile.Role.MANAGER, UserProfile.Role.CUSTOMER}:
                role = UserProfile.Role.CUSTOMER
            if profile is None:
                username_base = re.sub(r"[^a-zA-Z0-9_.-]", "_", f"{issuer}_{subject}")[:140] or "sso_user"
                username, suffix = username_base, 1
                while get_user_model().objects.filter(username=username).exists():
                    username = f"{username_base[:130]}_{suffix}"
                    suffix += 1
                user = get_user_model().objects.create(username=username, first_name=str(payload.get("name", ""))[:150], email=str(payload.get("email", ""))[:254])
                user.set_unusable_password()
                user.save(update_fields=["password"])
                profile = UserProfile.objects.create(user=user, role=role, external_issuer=issuer, external_subject=subject)
            else:
                user = profile.user
                profile.role = role
            profile.last_sso_login = timezone.now()
            profile.save(update_fields=["role", "last_sso_login"])
        login(request, user)
        destination = request.GET.get("next", "/")
        if not destination.startswith("/") or destination.startswith("//"):
            destination = "/"
        return redirect(destination)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, IntegrityError):
        messages.error(request, "The sign-in link is invalid, expired, or has already been used.")
        return redirect("login")

@csrf_exempt
def sso_issue(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    issuer = request.POST.get("issuer", "").strip()
    caller_secret = request.headers.get("X-Stock-Portal-Secret", "") or request.POST.get("secret", "")
    secret = _sso_secrets().get(issuer)
    if not secret or not hmac.compare_digest(secret, caller_secret):
        return JsonResponse({"error": "Invalid issuer credentials"}, status=401)
    now = int(time.time())
    role = request.POST.get("role", UserProfile.Role.CUSTOMER)
    if role not in {UserProfile.Role.MANAGER, UserProfile.Role.CUSTOMER}:
        role = UserProfile.Role.CUSTOMER
    payload = {"iss": issuer, "aud": "stock-portal", "sub": request.POST.get("sub", "").strip(), "name": request.POST.get("name", "").strip(), "email": request.POST.get("email", "").strip(), "role": role, "iat": now, "exp": now + 60, "jti": secrets.token_urlsafe(32)}
    if not payload["sub"]:
        return JsonResponse({"error": "sub is required"}, status=400)
    return JsonResponse({"token": _create_sso_token(payload, secret)})

@_manager_required
def user_list(request):
    users = get_user_model().objects.all().order_by("first_name", "last_name", "username")
    profiles = {profile.user_id: profile for profile in UserProfile.objects.select_related("user")}
    return render(request, "stock/user_list.html", {"users": users, "profiles": profiles, "tab": "users", "show_create": request.GET.get("add") == "user", "user_form": PortalUserCreationForm()})

@_manager_required
def user_create(request):
    if request.method != "POST":
        return redirect("user_list")
    form = PortalUserCreationForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "User created successfully.")
        return redirect("user_list")
    users = get_user_model().objects.all().order_by("first_name", "last_name", "username")
    profiles = {profile.user_id: profile for profile in UserProfile.objects.select_related("user")}
    return render(request, "stock/user_list.html", {"users": users, "profiles": profiles, "tab": "users", "show_create": True, "user_form": form})

@_manager_required
def user_edit(request, pk):
    account = get_object_or_404(get_user_model(), pk=pk)
    form = PortalUserEditForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "User details updated.")
        return redirect("user_list")
    return render(request, "stock/user_edit.html", {"form": form, "account": account, "tab": "users"})

@_manager_required
def sso_settings(request):
    config = _read_sso_file()
    issuers = config.get("issuers", {}) if isinstance(config.get("issuers", {}), dict) else {}
    generated_secret = ""
    error = ""
    if request.method == "POST":
        issuer = request.POST.get("issuer", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,120}", issuer):
            error = "Issuer must be 2–120 characters using letters, numbers, dots, dashes, or underscores."
        else:
            generated_secret = secrets.token_urlsafe(48)
            issuers[issuer] = generated_secret
            config["issuers"] = issuers
            _write_sso_file(config)
            messages.success(request, f"Secret generated for {issuer}. Copy it now and store it on that website's server.")
    return render(request, "stock/sso_settings.html", {"tab": "sso", "issuers": sorted(issuers), "generated_secret": generated_secret, "error": error})

@login_required
def category_edit(request, pk):
    category = Category.objects.get(pk=pk)
    form = CategoryEditForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category name updated.")
        return redirect("stock_management")
    return render(request, "stock/category_edit.html", {"form": form, "category": category})

@login_required
def category_delete(request, pk):
    category = Category.objects.get(pk=pk)
    expected = f"DELETE {category.code}"
    confirmation = request.POST.get("confirmation", "").strip().upper()
    compact_confirmation = re.sub(r"[^A-Z0-9]", "", confirmation)
    compact_expected = re.sub(r"[^A-Z0-9]", "", expected.upper())
    compact_code = re.sub(r"[^A-Z0-9]", "", category.code.upper())
    if request.method == "POST" and (compact_confirmation == compact_expected or compact_confirmation == compact_code):
        category.delete()
        messages.success(request, "Category deleted.")
        return redirect("stock_management")
    messages.error(request, "The deletion confirmation did not match. The category was not deleted.")
    return redirect("stock_management")
