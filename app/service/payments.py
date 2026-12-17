"""Card and bank (ACH) payments for service invoices - opt-in (Dec 12)..

With the office's the card processor account turned on (chief sets it up; the secret
key is kept with the other secrets, app/secretstore.py), an invoice gets
a card processor Payment Link: a page on the card processor where the customer pays the
total by card or by bank transfer. The link goes on the invoice email or
text ("{pay_link}" in app/service/messages.py). Check for payment asks
the card processor whether that link has been paid and marks the invoice paid - no
server of ours is needed, and nothing is sent anywhere until a person
clicks.

the card processor charges per payment (no monthly fee). Which methods the page
offers (card, ACH Direct Debit, Apple Pay...) is set in the card processor
dashboard under Payment methods.

The web version can't make links: a secret key in a browser is a key
anyone with the page could read. It shows links made on a computer.
"""
import datetime as dt
import json
import re
import sys
import urllib.parse

from .. import dmoney, extnames

API = extnames.CARDPAY_API
KEY = "service_cardpay_key"


class PaymentError(ValueError):
    pass


def on_web():
    return sys.platform == "emscripten"


def ready():
    if on_web():
        return False
    from .. import secretstore, settings
    return bool(settings.get("service_cardpay_on")) and bool(
        secretstore.get_secret(KEY))


def set_key(key, on=True):
    from .. import secretstore, settings
    key = str(key or "").strip()
    if key:
        if not re.fullmatch(r"(sk|rk)_(live|test)_[0-9A-Za-z]{10,}", key):
            raise PaymentError("A card processor secret key starts sk_live_ or "
                               "sk_test_ (the card processor dashboard > Developers > "
                               "API keys). A restricted key (rk_) works "
                               "too.")
        secretstore.set_secret(KEY, key)
    settings.set("service_cardpay_on", bool(on))


def test_mode():
    if on_web():
        return False
    from .. import secretstore
    return "_test_" in (secretstore.get_secret(KEY) or "")


def _call(path, data=None, fetch=None, method=None):
    if on_web() and fetch is None:
        raise PaymentError("Pay links are made in QuantiSheet on a "
                           "computer.")
    from .. import secretstore
    key = secretstore.get_secret(KEY) or ""
    if not key and fetch is None:
        raise PaymentError("Turn on card and bank payments first.")
    url = API + path
    body = urllib.parse.urlencode(data or {}).encode() if data else None
    headers = {"Authorization": "Bearer " + key,
               "Content-Type": "application/x-www-form-urlencoded"}
    if fetch is None:
        if on_web():
            raise PaymentError("Pay links are made in QuantiSheet on a "
                               "computer.")
        from . import net

        def fetch(u, d, h, m):
            try:
                return net.fetch(u, d, h, m)
            except net.NetError as e:
                raise PaymentError(f"the card processor said: {e}") from e
    try:
        raw = fetch(url, body, headers, method or ("POST" if data else "GET"))
        return json.loads(raw or b"{}")
    except PaymentError:
        raise
    except Exception as e:                                # noqa: BLE001
        raise PaymentError(f"Couldn't reach the card processor: {e}") from e


def cents(amount):
    return int((dmoney.cents(dmoney.D(amount)) * 100).to_integral_value())


def make_link(inv, fetch=None):
    """A card processor Payment Link for the invoice's total. Kept on the invoice
    (pay_url, pay_link_id); making it again returns the same link."""
    if inv.get("pay_url"):
        return inv["pay_url"]
    total = cents(inv.get("total") or 0)
    if total < 50:
        raise PaymentError("the card processor takes payments of 50 cents or more.")
    if inv.get("paid"):
        raise PaymentError("This invoice is already paid.")
    name = f"Invoice {inv['number']} - {inv.get('customer') or ''}".strip()
    price = _call("prices", {"currency": "usd", "unit_amount": str(total),
                             "product_data[name]": name[:250]}, fetch)
    link = _call("payment_links", {
        "line_items[0][price]": price["id"],
        "line_items[0][quantity]": "1",
        "metadata[invoice]": inv["number"],
        "metadata[work_order]": inv.get("work_order_number", ""),
        "restrictions[completed_sessions][limit]": "1",
        "after_completion[type]": "hosted_confirmation",
        "after_completion[hosted_confirmation][custom_message]":
            "Thank you - your payment for " + inv["number"] + " is in."},
        fetch)
    inv["pay_url"] = link.get("url") or ""
    inv["pay_link_id"] = link.get("id") or ""
    inv["pay_made"] = dt.datetime.now().replace(microsecond=0).isoformat()
    if not inv["pay_url"]:
        raise PaymentError("the card processor didn't return a link.")
    return inv["pay_url"]


def check_paid(inv, fetch=None):
    """Ask the card processor whether the invoice's link was paid; mark it paid."""
    if inv.get("paid"):
        return True
    if not inv.get("pay_link_id"):
        raise PaymentError("This invoice has no pay link yet.")
    got = _call("checkout/sessions?" + urllib.parse.urlencode(
        {"payment_link": inv["pay_link_id"], "limit": "5"}), None, fetch)
    for s in got.get("data") or []:
        # a bank transfer is "processing" for a few days before it's paid
        if s.get("payment_status") == "paid":
            inv["paid"] = dt.datetime.fromtimestamp(
                int(s.get("created") or 0)).date().isoformat() \
                if s.get("created") else dt.date.today().isoformat()
            inv["paid_how"] = "the card processor"
            inv["paid_ref"] = s.get("payment_intent") or s.get("id") or ""
            inv["paid_amount"] = dmoney.text(
                dmoney.D(s.get("amount_total") or 0) / 100)
            return True
        if s.get("status") == "complete":
            inv["pay_pending"] = True
    return False


def status(inv):
    if inv.get("paid"):
        return f"Paid {inv['paid']}"
    if inv.get("pay_pending"):
        return "Bank payment on its way"
    if inv.get("pay_url"):
        return "Pay link sent" if inv.get("pay_sent") else "Pay link made"
    return ""
