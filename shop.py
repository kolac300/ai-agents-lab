"""Данные магазина для агентов.
Если в .env задан SHOPIFY_STORE — реальный магазин через Shopify Admin API, иначе демо-данные.
Функции search_products и get_order_status — это и есть "tools": их вызывают все три фреймворка."""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = "2026-10"

PRODUCTS = [
    {"sku": "TS-001", "title": "Organic Cotton T-Shirt", "price": 29.0, "currency": "USD", "stock": 120, "tags": ["apparel", "eco"]},
    {"sku": "HD-014", "title": "Recycled Fleece Hoodie", "price": 79.0, "currency": "USD", "stock": 8, "tags": ["apparel", "eco", "winter"]},
    {"sku": "BT-200", "title": "Steel Water Bottle 750ml", "price": 24.5, "currency": "USD", "stock": 0, "tags": ["accessories", "eco"]},
    {"sku": "BP-310", "title": "Canvas Day Backpack", "price": 64.0, "currency": "USD", "stock": 33, "tags": ["accessories", "travel"]},
]

ORDERS = {
    "1001": {"status": "shipped", "items": ["TS-001", "BP-310"], "tracking": "UA123456789", "eta": "2026-12-12"},
    "1002": {"status": "processing", "items": ["HD-014"], "tracking": None, "eta": None},
}

PRODUCT_FIELDS = "title handle totalInventory tags priceRangeV2 { minVariantPrice { amount currencyCode } } variants(first: 1) { nodes { sku } }"

_token = {"value": "", "expires": 0.0}


# ---------- Shopify ----------

def _store() -> str:
    return os.getenv("SHOPIFY_STORE", "").strip().removeprefix("https://").strip("/")


def _post(url: str, body: bytes, headers: dict) -> dict:
    request = urllib.request.Request(url, data=body, headers={"User-Agent": "ai-agents-lab", **headers})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Shopify returned {error.code}: {error.read().decode(errors='replace')[:300]}") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"Cannot reach {_store()}: {error.reason}") from None


def _access_token() -> str:
    """Постоянный токен старого custom app либо 24-часовой токен приложения из Dev Dashboard."""
    if static := os.getenv("SHOPIFY_ACCESS_TOKEN", "").strip():
        return static
    if _token["expires"] > time.time():
        return _token["value"]
    client_id = os.getenv("SHOPIFY_CLIENT_ID", "").strip()
    client_secret = os.getenv("SHOPIFY_CLIENT_SECRET", "").strip()
    if not (client_id and client_secret):
        raise RuntimeError("Add SHOPIFY_CLIENT_ID and SHOPIFY_CLIENT_SECRET to the .env file.")
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret})
    data = _post(f"https://{_store()}/admin/oauth/access_token", body.encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    _token.update(value=data["access_token"], expires=time.time() + data.get("expires_in", 3600) - 300)
    return _token["value"]


def _graphql(query: str, variables: dict | None = None) -> dict:
    data = _post(
        f"https://{_store()}/admin/api/{API_VERSION}/graphql.json",
        json.dumps({"query": query, "variables": variables or {}}).encode(),
        {"Content-Type": "application/json", "X-Shopify-Access-Token": _access_token()},
    )
    if data.get("errors"):
        raise RuntimeError(f"Shopify GraphQL error: {json.dumps(data['errors'])[:300]}")
    return data["data"]


def _product(node: dict) -> dict:
    price = node["priceRangeV2"]["minVariantPrice"]
    variants = node["variants"]["nodes"]
    return {
        "sku": (variants[0]["sku"] if variants else "") or node["handle"],
        "title": node["title"],
        "price": float(price["amount"]),
        "currency": price["currencyCode"],
        "stock": node["totalInventory"] or 0,
        "tags": node["tags"],
    }


# ---------- Tools ----------

def search_products(query: str) -> str:
    """Search the store catalog by a keyword (title or tag). Returns matching products with price and stock."""
    keyword = re.sub(r"[^\w\s-]", " ", query).strip()
    if _store():
        data = _graphql(
            "query($q: String!) { products(first: 10, query: $q) { nodes { %s } } }" % PRODUCT_FIELDS,
            {"q": f'status:active AND ({keyword} OR tag:"{keyword}")'},
        )
        hits = [_product(node) for node in data["products"]["nodes"]]
    else:
        hits = [p for p in PRODUCTS if keyword.lower() in p["title"].lower() or any(keyword.lower() in t for t in p["tags"])]
    if not hits:
        return f"No products found for '{query}'."
    return "\n".join(
        f"{p['sku']}: {p['title']} | {p['price']} {p['currency']} | stock: {p['stock']} | tags: {', '.join(p['tags'])}" for p in hits
    )


def get_order_status(order_id: str) -> str:
    """Get the status, items, tracking number and ETA of an order by its number (e.g. '1001')."""
    number = re.sub(r"\D", "", order_id)
    if not number:
        return "The order id must contain a number."
    if not _store():
        order = ORDERS.get(number)
        if not order:
            return f"Order {number} not found."
        return f"Order {number}: {order['status']}, items: {order['items']}, tracking: {order['tracking']}, eta: {order['eta']}"

    # Данные покупателя (имя, адрес, email) намеренно не запрашиваются: модели они не нужны.
    data = _graphql(
        """query($q: String!) { orders(first: 1, query: $q) { nodes {
             name cancelledAt displayFinancialStatus displayFulfillmentStatus
             lineItems(first: 20) { nodes { title quantity } }
             fulfillments(first: 5) { estimatedDeliveryAt trackingInfo(first: 3) { company number } }
           } } }""",
        {"q": f"name:{number}"},
    )
    orders = data["orders"]["nodes"]
    if not orders:
        return f"Order {number} not found."
    order = orders[0]
    items = ", ".join(f"{item['quantity']} x {item['title']}" for item in order["lineItems"]["nodes"])
    tracking = [f"{t['company'] or ''} {t['number']}".strip() for f in order["fulfillments"] for t in f["trackingInfo"] if t["number"]]
    eta = next((f["estimatedDeliveryAt"] for f in order["fulfillments"] if f["estimatedDeliveryAt"]), None)
    status = "cancelled" if order["cancelledAt"] else order["displayFulfillmentStatus"].lower()
    return (
        f"Order {order['name']}: fulfillment {status}, payment {order['displayFinancialStatus'].lower()}, items: {items}, "
        f"tracking: {', '.join(tracking) or 'none yet'}, eta: {eta or 'unknown'}"
    )


# ---------- Для интерфейса ----------

def catalog() -> dict:
    """Товары и последние заказы для боковой панели приложения."""
    if _store():
        data = _graphql(
            """{ products(first: 25, query: "status:active") { nodes { %s } }
                 orders(first: 5, sortKey: CREATED_AT, reverse: true) { nodes {
                   name displayFulfillmentStatus lineItems(first: 5) { nodes { title } } } } }""" % PRODUCT_FIELDS
        )
        products = [_product(node) for node in data["products"]["nodes"]]
        orders = {
            o["name"].lstrip("#"): {"status": o["displayFulfillmentStatus"].lower(), "items": [i["title"] for i in o["lineItems"]["nodes"]]}
            for o in data["orders"]["nodes"]
        }
        source = _store()
    else:
        products = PRODUCTS
        orders = {number: {"status": o["status"], "items": o["items"]} for number, o in ORDERS.items()}
        source = "demo data"
    tags = sorted({tag for product in products for tag in product["tags"]})
    return {"source": source, "products": products, "orders": orders, "tags": tags}
