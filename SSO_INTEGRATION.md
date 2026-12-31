# Stock Portal generic SSO integration

Stock Portal supports passwordless launch from Frappe or any other trusted website. The external website authenticates the user, creates a short-lived signed handoff token, and submits it to:

`https://stock-portal.example/sso/login/`

Stock Portal verifies the signature and creates its own normal Django session. The user then uses the portal normally, including its session cookie and access checks.

## Security model

- The external website and Stock Portal share a different secret for each issuer.
- The secret is used only on the external website's server-side code. Never put it in browser JavaScript.
- Tokens expire quickly, should normally be valid for 60 seconds, and include a random one-time `jti` value.
- Stock Portal rejects a token after its `jti` has been used once.
- Use HTTPS for both websites. Do not send passwords to Stock Portal.
- Use the POST form method below so the token is not placed in browser history, the Referer header, or ordinary URL logs.

## Configure Stock Portal

Create this file beside the local database:

`D:\Code\Stock-Portal\data\sso_settings.json`

Put the issuer secrets in it:

```json
{
  "issuers": {
    "frappe": "A_LONG_RANDOM_SECRET_FOR_FRAPPE",
    "school-hr": "A_DIFFERENT_LONG_RANDOM_SECRET"
  }
}
```

Each issuer must have a unique secret. Generate a secret with a password manager or a command such as `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Restart the Stock Portal service after changing the setting.

This file is local runtime data and should never be committed to Git. The service reads it automatically at startup.

For a single integration, this simpler file also works:

```json
{
  "secret": "A_LONG_RANDOM_SECRET"
}
```

In that mode the issuer must be `default`.

## Token payload

The signed JSON payload must contain:

```json
{
  "iss": "frappe",
  "aud": "stock-portal",
  "sub": "frappe-user-id-123",
  "name": "Aisha Example",
  "email": "aisha@example.edu",
  "role": "customer",
  "iat": 1760000000,
  "exp": 1760000060,
  "jti": "random-unique-value"
}
```

`role` must be `customer` or `manager`. Only send `manager` from a server-side permission check for a genuinely trusted stock manager. `sub` is the stable user ID from the external system; do not use a display name.

## Signing algorithm

Create the token as:

```text
v1.<base64url(json-payload)>.<base64url(HMAC-SHA256(secret, "v1." + payload-part))>
```

The JSON should be compactly encoded with UTF-8. Base64url must omit trailing `=` characters. The exact signing input includes the literal `v1.` prefix.

## Frappe implementation

### Option A: Frappe Server Script API (no custom Frappe app)

If Server Scripts are enabled, create a new Server Script from the Frappe web interface with **Script Type = API** and API Method `stock_portal_issue_token`. Frappe API Server Scripts are exposed below `/api/method`; on newer Frappe installations Server Scripts may need to be enabled by an administrator first. See the official [Frappe Server Script documentation](https://docs.frappe.io/framework/user/en/desk/scripting/server-script).

The Server Script calls Stock Portal's protected token-issuing endpoint. This avoids asking RestrictedPython to run HMAC code:

```python
user = frappe.session.user
account = frappe.get_doc("User", user)
roles = frappe.get_roles(user)
role = "manager" if "Stock Manager" in roles else "customer"

response = frappe.make_post_request(
    "https://stock-portal.example/sso/issue/",
    headers={"X-Stock-Portal-Secret": "PASTE_THE_SECRET_GENERATED_BY_STOCK_PORTAL_HERE"},
    data={
        "issuer": "frappe",
        "sub": user,
        "name": account.full_name or user,
        "email": account.email or "",
        "role": role,
    },
)
frappe.response["message"] = response["token"]
```

The secret is stored in the Server Script on the Frappe server. Do not put it in an HTML block or Client Script. The `frappe.make_post_request` call is server-to-server; it gets a one-time 60-second token from Stock Portal.

The Frappe HTML block can then launch the portal:

```javascript
frappe.call("stock_portal_issue_token").then((response) => {
  const form = document.createElement("form");
  form.method = "POST";
  form.action = "https://stock-portal.example/sso/login/";
  const token = document.createElement("input");
  token.type = "hidden";
  token.name = "token";
  token.value = response.message;
  form.appendChild(token);
  document.body.appendChild(form);
  form.submit();
});
```

The HTML block never sees the shared secret. For a production deployment, use a Frappe Server Script permission check or a dedicated Frappe role before issuing the token.

### Option B: custom Frappe app

If you have a custom Frappe app, it can sign the token itself using the algorithm below. The Frappe button JavaScript should still ask a Frappe server method for a launch token; it should not sign the token itself.

Example Frappe server-side Python method:

```python
import base64, hashlib, hmac, json, secrets, time
import frappe

STOCK_PORTAL_URL = "https://stock-portal.example"
ISSUER = "frappe"
SECRET = frappe.conf.stock_portal_sso_secret  # Store this in site_config/common_site_config, not JS

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

@frappe.whitelist()
def create_stock_portal_launch_token():
    user = frappe.session.user
    account = frappe.get_doc("User", user)
    is_manager = "Stock Manager" in frappe.get_roles(user)
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": "stock-portal",
        "sub": user,
        "name": account.full_name or user,
        "email": account.email or "",
        "role": "manager" if is_manager else "customer",
        "iat": now,
        "exp": now + 60,
        "jti": secrets.token_urlsafe(32),
    }
    part = b64(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = ("v1." + part).encode()
    signature = b64(hmac.new(SECRET.encode(), signing_input, hashlib.sha256).digest())
    return "v1." + part + "." + signature
```

Example Frappe client-side button handler. This uses a POST instead of putting the token in the URL:

```javascript
frappe.call("your_app.api.create_stock_portal_launch_token").then((response) => {
  const form = document.createElement("form");
  form.method = "POST";
  form.action = "https://stock-portal.example/sso/login/";
  const token = document.createElement("input");
  token.type = "hidden";
  token.name = "token";
  token.value = response.message;
  form.appendChild(token);
  document.body.appendChild(form);
  form.submit();
});
```

The Frappe server method must be the only place that can read the shared secret. The browser code only receives a one-time, 60-second token.

## Other website implementation

Use the same server-side signing algorithm. After the other website authenticates its user, its backend creates the payload, signs it, and returns a small launch page or redirect response containing an auto-submitting POST form to `/sso/login/`.

Example Python signing helper:

```python
def stock_portal_token(subject, name, email, role, issuer, secret):
    now = int(time.time())
    payload = {"iss": issuer, "aud": "stock-portal", "sub": subject,
               "name": name, "email": email, "role": role,
               "iat": now, "exp": now + 60,
               "jti": secrets.token_urlsafe(32)}
    part = b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = b64(hmac.new(secret.encode(), ("v1." + part).encode(), hashlib.sha256).digest())
    return f"v1.{part}.{sig}"
```

## What happens after launch

On first successful launch, Stock Portal creates a local user with an unusable password and records the external issuer and subject. Later launches find that same identity and update its role and last SSO login. The account appears in the Stock Portal User List as an externally authenticated user. Direct navigation to the portal still shows the normal login page unless the user's Stock Portal session is still active.

The token endpoint accepts an optional `next` destination, but Stock Portal only permits local paths beginning with one `/`; external redirect URLs are rejected.

## Complete Frappe Custom HTML Block workflow

This is the recommended click flow:

```text
Logged-in Frappe user
        │ clicks “Go to Stock Portal”
        ▼
Frappe Custom HTML Block JavaScript
        │ calls the Frappe API Server Script
        ▼
Frappe Server Script
        │ checks the current Frappe user and calls Stock Portal /sso/issue/
        ▼
Stock Portal returns a signed, one-time token
        │ JavaScript POSTs that token to /sso/login/
        ▼
Stock Portal creates the Django session and opens the portal
```

### 1. Decide the Stock Portal address

Frappe needs the address of the Stock Portal in two places:

1. The Frappe Server Script needs to call the portal's `/sso/issue/` endpoint.
2. The browser needs to open the portal's `/sso/login/` endpoint.

For a local school network, use the Stock Portal PC's LAN address, for example:

```text
http://192.168.1.50:8765
```

The address must be reachable from both the Frappe server and the user's browser. If Frappe is hosted in the cloud, it normally cannot call a private `192.168.x.x` address. In that case use a school DNS name or secure reverse proxy/VPN, for example:

```text
https://stock.school.example
```

HTTPS is strongly recommended, especially if the portal is reachable outside the local network. The Stock Portal service already listens on the configured portal port; the Windows firewall and any reverse proxy must allow the chosen address.

### 2. Create the Frappe Server Script

In Frappe, search for **Server Script** and create a new record:

- **Script Type:** `API`
- **API Method:** `stock_portal_issue_token`
- **Reference Document Type:** leave blank
- **Event / On Submit:** do not use these; this is an API launch action
- **Allow Guest:** disabled
- **Enable Rate Limit:** enabled if available, with a reasonable limit such as 10 calls per minute per user
- **Script:** use the following, replacing the portal URL and secret

```python
user = frappe.session.user
account = frappe.get_doc("User", user)
roles = frappe.get_roles(user)

# Only trusted Frappe roles may become Stock Managers.
role = "manager" if "Stock Manager" in roles else "customer"

response = frappe.make_post_request(
    "https://stock.school.example/sso/issue/",
    headers={
        "X-Stock-Portal-Secret": "PASTE_SECRET_FROM_STOCK_PORTAL_HERE"
    },
    data={
        "issuer": "frappe",
        "sub": user,
        "name": account.full_name or user,
        "email": account.email or "",
        "role": role,
    },
)

frappe.response["message"] = response["token"]
```

The secret belongs in this server-side script, not in the Custom HTML Block. If the secret is ever exposed, return to **Stock Portal → SSO Integrations**, generate a replacement for `frappe`, and update this script.

Frappe Server Scripts are restricted Python API scripts. On Frappe versions where Server Scripts are disabled, a Frappe administrator must enable them first. Do not create this as a Document Event, Before Submit, or After Submit script: the user is launching an API action by clicking a button, so the correct mode is **API**.

### 3. Add the Custom HTML Block

Place this HTML in the staff portal Custom HTML Block:

```html
<button type="button" id="go-to-stock-portal" class="btn btn-primary">
  Go to Stock Portal
</button>

<script>
(function () {
  const button = document.getElementById("go-to-stock-portal");
  if (!button) return;

  button.addEventListener("click", async function () {
    button.disabled = true;
    button.textContent = "Opening Stock Portal…";

    try {
      const response = await frappe.call({
        method: "stock_portal_issue_token"
      });

      const token = response && response.message;
      if (!token) throw new Error("Frappe did not return a launch token.");

      // POST keeps the one-time token out of the address bar and browser history.
      const form = document.createElement("form");
      form.method = "POST";
      form.action = "https://stock.school.example/sso/login/";

      const tokenField = document.createElement("input");
      tokenField.type = "hidden";
      tokenField.name = "token";
      tokenField.value = token;
      form.appendChild(tokenField);

      document.body.appendChild(form);
      form.submit();
    } catch (error) {
      console.error(error);
      button.disabled = false;
      button.textContent = "Go to Stock Portal";
      frappe.msgprint("Stock Portal could not be opened. Please contact the administrator.");
    }
  });
})();
</script>
```

Replace `https://stock.school.example` in both the Server Script and HTML Block with the real Stock Portal base URL. The endpoint paths remain `/sso/issue/` and `/sso/login/`.

### 4. Test the complete workflow

1. Log in to Frappe as a normal staff user.
2. Open the staff portal page containing the Custom HTML Block.
3. Click **Go to Stock Portal**.
4. Confirm that the browser opens Stock Portal without showing its login page.
5. In Stock Portal, open **User List** as an administrator and confirm that the user appears as a Frappe-authenticated user with the expected role.
6. Test a user without the `Stock Manager` Frappe role and confirm that they arrive as a Customer.
7. Test direct navigation to Stock Portal in a private browser window; it should still show the normal login page because no Stock Portal session exists there.

If the button reports an error, test reachability from the Frappe server to `https://stock.school.example/sso/issue/`, then check the Frappe Error Log and Stock Portal service log. A browser being able to reach the portal does not prove that a cloud-hosted Frappe server can reach the school's private IP.
