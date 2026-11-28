"""
Ultra-Lightweight (<12 KB) Zero-Framework Vanilla HTML Captive Portal Renderer.
Designed specifically for MikroTik `flash/hotspot/login.html` so Android & iOS
CaptiveNetworkSupport mini-browsers render instantaneously with zero JS bundle lag.
"""
from __future__ import annotations

import html
from apps.billing.models import ServicePlan
from apps.comms.models import HotspotPortalConfig
from apps.tenancy.models import Tenant

THEME_ACCENTS: dict[str, tuple[str, str]] = {
    "green": ("#15803d", "#16a34a"),
    "blue": ("#1d4ed8", "#2563eb"),
    "orange": ("#c2410c", "#ea580c"),
    "red": ("#b91c1c", "#dc2626"),
    "brown": ("#78350f", "#92400e"),
    "black": ("#0f172a", "#1e293b"),
    "yellow": ("#a16207", "#ca8a04"),
    "pink": ("#be185d", "#db2777"),
}


def render_captive_portal_html(
    tenant: Tenant,
    config: HotspotPortalConfig,
    plans: list[ServicePlan],
    api_base_url: str = "",
) -> str:
    dark_accent, accent = THEME_ACCENTS.get(config.color_scheme, THEME_ACCENTS["blue"])
    title = html.escape(config.page_title or tenant.name)
    tagline = html.escape(config.tagline)
    phone = html.escape(config.support_phone)
    currency = html.escape(tenant.currency_code or "Ksh.")

    cards_html = []
    for p in plans:
        if p.hide_from_main_cards:
            continue
        badge = '<span class="pop">POPULAR</span>' if p.is_popular else ""
        combo = '<span class="tag">TV+Phone</span>' if p.is_tv_phone_combo else ""
        cards_html.append(
            f'<div class="card" onclick="pickPlan(\'{p.id}\',\'{html.escape(p.name)}\',\'{p.price}\')">'
            f"{badge}<h3>{html.escape(p.name)}</h3>"
            f'<div class="price">{currency} {p.price}</div>'
            f'<div class="meta">{p.validity_value} {p.validity_unit} • {p.shared_users} device(s) {combo}</div>'
            f'<button type="button" class="btn">Buy Now</button></div>'
        )
    cards_block = "".join(cards_html) or '<p class="empty">No Hotspot packages configured yet.</p>'

    mpesa_name_input = (
        '<label>M-Pesa Registered Name (helps auto-recovery)</label>'
        '<input id="mpesaName" type="text" placeholder="e.g. JOHN KAMAU" />'
        if config.ask_mpesa_name
        else ""
    )

    voucher_block = (
        '<div class="box"><h3>Have a Voucher?</h3>'
        '<form method="post" action="$(link-login-only)">'
        '<input name="username" type="text" placeholder="Enter Voucher Code" required />'
        '<input name="password" type="hidden" value="" />'
        '<button class="btn" type="submit">Connect with Voucher</button></form></div>'
        if config.enable_vouchers
        else ""
    )

    tv_block = (
        '<div class="box"><h3>Connect Smart TV</h3>'
        '<input id="tvMac" type="text" placeholder="TV MAC e.g. AA:BB:CC:DD:EE:FF" />'
        '<p class="hint">Pick a package above to bind your TV automatically after M-Pesa.</p></div>'
        if config.enable_tv_binding
        else ""
    )

    faq_items = config.faq_json if isinstance(config.faq_json, list) and config.faq_json else [
        {"q": "How do I connect after paying?", "a": "Wait 5 seconds after entering your M-Pesa PIN; your device connects automatically."},
        {"q": "Paid but not connected?", "a": f"Call or WhatsApp support on {phone} with your M-Pesa receipt code."},
    ]
    faq_block = ""
    if config.enable_faq:
        rows = "".join(
            f"<details><summary>{html.escape(str(f.get('q', '')))}</summary><p>{html.escape(str(f.get('a', '')))}</p></details>"
            for f in faq_items
        )
        faq_block = f'<div class="box"><h3>Frequently Asked Questions</h3>{rows}</div>'

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,-apple-system,sans-serif}}
body{{background:#f1f5f9;color:#0f172a;padding:14px}}
.wrap{{max-width:480px;margin:0 auto}}
.hero{{background:linear-gradient(135deg,{dark_accent},{accent});color:#fff;padding:20px;border-radius:16px;text-align:center;margin-bottom:14px}}
.hero h1{{font-size:20px;margin-bottom:4px}}.hero p{{font-size:13px;opacity:.92}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:14px}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:12px;position:relative;cursor:pointer}}
.card h3{{font-size:14px;margin-bottom:4px}}.price{{font-size:18px;font-weight:800;color:{accent}}}
.meta{{font-size:11px;color:#64748b;margin:4px 0 10px}}
.pop{{position:absolute;top:-8px;right:8px;background:#f59e0b;color:#fff;font-size:9px;font-weight:800;padding:2px 6px;border-radius:99px}}
.tag{{background:#ede9fe;color:#6d28d9;padding:1px 5px;border-radius:4px;font-weight:700}}
.btn{{width:100%;border:0;border-radius:8px;background:{accent};color:#fff;font-weight:700;padding:9px;font-size:13px;cursor:pointer}}
.box{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:14px;margin-bottom:12px}}
.box h3{{font-size:14px;margin-bottom:8px}}
label{{display:block;font-size:12px;font-weight:700;margin:8px 0 4px}}
input{{width:100%;padding:9px;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:8px;font-size:14px}}
.hint{{font-size:11px;color:#64748b}}
details{{border-top:1px solid #e2e8f0;padding:8px 0;font-size:12px}}summary{{font-weight:700;cursor:pointer}}
.foot{{text-align:center;font-size:11px;color:#64748b;margin-top:10px}}
#payBox{{display:none;border:2px solid {accent}}}
</style></head><body><div class="wrap">
<div class="hero"><h1>{title}</h1><p>{tagline}</p><p style="margin-top:6px;font-weight:700">Support: {phone}</p></div>
<div id="payBox" class="box">
  <h3 id="selTitle">Pay via M-Pesa STK Push</h3>
  <label>M-Pesa Phone Number</label>
  <input id="phone" type="tel" placeholder="0712345678" />
  {mpesa_name_input}
  <button class="btn" type="button" onclick="sendStk()">Pay Now</button>
  <p id="stkMsg" class="hint" style="margin-top:8px"></p>
</div>
<div class="grid">{cards_block}</div>
{voucher_block}{tv_block}{faq_block}
<div class="foot">Powered by BeeSync • {html.escape(tenant.name)}</div>
</div>
<script>
var chosenPlan=null;
function pickPlan(id,name,price){{
  chosenPlan=id;
  document.getElementById('selTitle').innerText='Pay {currency} '+price+' for '+name;
  document.getElementById('payBox').style.display='block';
  window.scrollTo({{top:0,behavior:'smooth'}});
}}
function sendStk(){{
  var ph=document.getElementById('phone').value.trim();
  if(!ph||!chosenPlan){{alert('Enter your phone number');return;}}
  var msg=document.getElementById('stkMsg');
  msg.innerText='Sending M-Pesa prompt to '+ph+'...';
  fetch('{api_base_url}/api/payments/stk/initiate',{{
    method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{plan_id:chosenPlan,phone:ph,mpesa_name:(document.getElementById('mpesaName')||{{value:''}}).value}})
  }}).then(function(r){{return r.json()}}).then(function(d){{
    msg.innerText=d.detail||'Check your phone and enter M-Pesa PIN.';
  }}).catch(function(){{msg.innerText='Could not reach billing server.';}});
}}
</script></body></html>"""
