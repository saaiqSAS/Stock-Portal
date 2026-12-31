from django.conf import settings
from django.db import models
from django.contrib.auth import get_user_model

class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=5, unique=True, default="")
    active = models.BooleanField(default=True)
    def __str__(self): return self.name

class UserProfile(models.Model):
    class Role(models.TextChoices):
        MANAGER = "manager", "Stock Manager"
        CUSTOMER = "customer", "Customer"
    user = models.OneToOneField(get_user_model(), on_delete=models.CASCADE, related_name="stock_profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    external_issuer = models.CharField(max_length=120, blank=True)
    external_subject = models.CharField(max_length=180, blank=True)
    last_sso_login = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["external_issuer", "external_subject"], condition=models.Q(external_issuer__gt="", external_subject__gt=""), name="unique_external_identity")]
    def __str__(self): return f"{self.user.username} · {self.get_role_display()}"

class SSOReplay(models.Model):
    jti = models.CharField(max_length=120, unique=True)
    issuer = models.CharField(max_length=120)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(auto_now_add=True)

class StockItem(models.Model):
    item_code = models.CharField(max_length=60, unique=True, default="")
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name="items")
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    unit = models.CharField(max_length=40, default="Each")
    image = models.ImageField(upload_to="stock/items/", blank=True)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    physical_count = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.name
    @property
    def available_quantity(self):
        return self.transactions.aggregate(total=models.Sum("quantity"))["total"] or 0

class StockTransaction(models.Model):
    class Kind(models.TextChoices):
        RECEIPT = "receipt", "Receipt"
        ISSUE = "issue", "Issue"
        ADJUSTMENT = "adjustment", "Adjustment"
        RETURN = "return", "Return"
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT, related_name="transactions")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    po_number = models.CharField(max_length=80, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at"]

class StockRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        ISSUED = "issued", "Issued"
        PARTIAL = "partial", "Partially issued"
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_requests")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reason = models.TextField(blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_stock_requests")
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class StockRequestLine(models.Model):
    request = models.ForeignKey(StockRequest, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT)
    requested_quantity = models.DecimalField(max_digits=12, decimal_places=2)
    approved_quantity = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    issued_quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)

class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=120)
    object_type = models.CharField(max_length=80, blank=True)
    object_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-created_at"]
