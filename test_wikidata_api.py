"""
test_wikidata_rest.py
Test Wikidata MediaWiki Action API to fetch predicate descriptions.
Supports batch queries (multiple PIDs in one request).
"""
import requests

USER_AGENT = "Text2KG-DB/1.0 (yuchen.zhou@tum.de)"
API_URL    = "https://www.wikidata.org/w/api.php"

def fetch_descriptions_batch(pids: list) -> dict:
    """Fetch English descriptions for multiple PIDs in one request."""
    params = {
        "action":    "wbgetentities",
        "ids":       "|".join(pids),
        "props":     "descriptions",
        "languages": "en",
        "format":    "json",
    }
    headers = {"User-Agent": USER_AGENT}
    resp    = requests.get(API_URL, params=params, headers=headers, timeout=20)
    print(f"  HTTP {resp.status_code}")
    resp.raise_for_status()
    data    = resp.json()
    results = {}
    for pid, entity in data.get("entities", {}).items():
        desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
        results[pid] = desc
    return results

# Test with a few known predicates
test_pids = ["P106", "P31", "P175", "P569", "P570"]

print(f"Fetching {test_pids} in one request ...")
try:
    results = fetch_descriptions_batch(test_pids)
    for pid, desc in results.items():
        print(f"  {pid}: {desc}")
except Exception as e:
    print(f"  -> Failed: {e}")