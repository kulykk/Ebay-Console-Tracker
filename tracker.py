"""Check eBay for listings that match config.json and push new ones to your phone via ntfy."""
import base64, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
SEEN = HERE / "seen.json"
API = "https://api.ebay.com"
RETRY_WAITS = [5, 15]  # Seconds to wait before trying a refused alert again.


def call(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def get_token():
    creds = f"{os.environ['EBAY_CLIENT_ID']}:{os.environ['EBAY_CLIENT_SECRET']}"
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "scope": "https://api.ebay.com/oauth/api_scope",
    }).encode()
    return json.loads(call(f"{API}/identity/v1/oauth2/token", body, {
        "Authorization": "Basic " + base64.b64encode(creds.encode()).decode(),
        "Content-Type": "application/x-www-form-urlencoded",
    }))["access_token"]


def search(token, watch, market, currency):
    filters = ["buyingOptions:{%s}" % "|".join(watch.get("buying_options", ["FIXED_PRICE", "AUCTION"]))]
    if watch.get("condition_ids"):
        filters.append("conditionIds:{%s}" % "|".join(map(str, watch["condition_ids"])))
    low, high = watch.get("min_price"), watch.get("max_price")
    if low is not None or high is not None:
        filters.append(f"price:[{'' if low is None else low}..{'' if high is None else high}]")
        filters.append(f"priceCurrency:{currency}")
    if watch.get("item_location_country"):
        filters.append(f"itemLocationCountry:{watch['item_location_country']}")
    params = {
        "q": watch["keywords"], "filter": ",".join(filters),
        "sort": "newlyListed", "limit": 200,
    }
    if watch.get("category_id"):
        params["category_ids"] = watch["category_id"]
    query = urllib.parse.urlencode(params)
    raw = call(f"{API}/buy/browse/v1/item_summary/search?{query}", headers={
        "Authorization": f"Bearer {token}",
        "X-EBAY-C-MARKETPLACE-ID": market,
    })
    return json.loads(raw).get("itemSummaries", [])


def price_of(item):
    return float((item.get("price") or item.get("currentBidPrice") or {}).get("value", 0))


def shipping_of(item):
    """Shipping cost, or None when eBay doesn't give one (e.g. calculated at checkout)."""
    for option in item.get("shippingOptions", []):
        if "shippingCost" in option:
            return float(option["shippingCost"]["value"])
    return None


def matches(item, watch):
    title = item.get("title", "").lower()
    if any(w.lower() not in title for w in watch.get("must_include", [])):
        return False
    if any(w.lower() in title for w in watch.get("exclude", [])):
        return False
    feedback = float(item.get("seller", {}).get("feedbackPercentage", 0))
    if feedback < watch.get("min_seller_feedback", 0):
        return False
    cap = watch.get("max_total")
    if cap is not None and price_of(item) + (shipping_of(item) or 0) > cap:
        return False
    return True


def notify(title, message, link=None):
    payload = {"topic": os.environ["NTFY_TOPIC"], "title": title, "message": message}
    if link:
        payload["click"] = link
    # ntfy limits senders by IP address, and GitHub's machines share theirs.
    for wait in RETRY_WAITS + [None]:
        try:
            call("https://ntfy.sh/", json.dumps(payload).encode(), {"Content-Type": "application/json"})
            return
        except urllib.error.HTTPError as error:
            if error.code != 429 or wait is None:
                raise RuntimeError(f"ntfy refused the alert ({error}); the next run will try again") from error
        time.sleep(wait)


def main():
    config = json.loads((HERE / "config.json").read_text())
    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    token = get_token()
    failed = False
    for watch in config["watches"]:
        name = watch["name"]
        try:
            first_run = name not in seen
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            state = seen.get(name, {"since": now, "ids": []})
            try:
                items = search(token, watch, config.get("marketplace", "EBAY_US"), config.get("currency", "USD"))
            except urllib.error.HTTPError as error:
                raise RuntimeError(f"eBay refused the search ({error})") from error
            old = set(state["ids"])
            # Only listings created after tracking began count as new.
            new = [i for i in items
                   if i["itemId"] not in old
                   and i.get("itemCreationDate", now) >= state["since"]
                   and matches(i, watch)]
            if first_run:
                notify(f"{name}: tracking started", "You'll be alerted about new listings from now on.")
                state["ids"] = [i["itemId"] for i in items]
                seen[name] = state
                new = []
            for item in new[:10]:
                ship = shipping_of(item)
                ship_text = "shipping unknown" if ship is None else f"+ {ship:.2f} shipping"
                notify(f"{name}: {price_of(item):.2f} {ship_text}",
                       f"{item.get('title')}\n{item.get('condition', 'Condition not listed')}",
                       item.get("itemWebUrl"))
                state["ids"].append(item["itemId"])
                seen[name] = state
            # Anything past the first 10 stays unseen and goes out on the next run.
            state["ids"] = state["ids"][-2000:]
            seen[name] = state
            print(f"{name}: {len(items)} results, {len(new)} new matches")
        except Exception as error:
            failed = True
            print(f"{name}: failed: {error}", file=sys.stderr)
    SEEN.write_text(json.dumps(seen, indent=1))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
