"""Quick verification of all external services used by this project."""

import httpx
import json
import os
from dotenv import load_dotenv

load_dotenv()

RESULTS = {}

# ── 1. Geoapify Geocoding ──
print("=" * 60)
print("1. GEOAPIFY GEOCODING")
print("=" * 60)
try:
    key = os.getenv("GEOAPIFY_API_KEY", "")
    if not key or key == "replace-with-geoapify-api-key":
        print("   SKIP: No API key configured")
        RESULTS["geoapify_geocoding"] = "SKIP"
    else:
        r = httpx.get(
            "https://api.geoapify.com/v1/geocode/search",
            params={"text": "Colombo, Sri Lanka", "format": "json", "limit": 1, "apiKey": key},
            timeout=15,
        )
        data = r.json()
        results = data.get("results", [])
        if r.status_code == 200 and results:
            print(f"   OK: Status {r.status_code}, found {results[0].get('city', 'Colombo')}")
            print(f"   Lat: {results[0]['lat']}, Lon: {results[0]['lon']}")
            RESULTS["geoapify_geocoding"] = "PASS"
        else:
            print(f"   FAIL: Status {r.status_code}, results: {len(results)}")
            RESULTS["geoapify_geocoding"] = "FAIL"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["geoapify_geocoding"] = "ERROR"

# ── 2. Geoapify Restaurant Discovery ──
print()
print("=" * 60)
print("2. GEOAPIFY RESTAURANT DISCOVERY")
print("=" * 60)
try:
    key = os.getenv("GEOAPIFY_API_KEY", "")
    if not key or key == "replace-with-geoapify-api-key":
        print("   SKIP: No API key configured")
        RESULTS["geoapify_restaurants"] = "SKIP"
    else:
        r = httpx.get(
            "https://api.geoapify.com/v2/places",
            params={
                "categories": "catering.restaurant",
                "filter": "circle:79.8542,6.9389,3000",
                "bias": "proximity:79.8542,6.9389",
                "limit": 3,
                "apiKey": key,
            },
            timeout=15,
        )
        data = r.json()
        features = data.get("features", [])
        if r.status_code == 200 and features:
            print(f"   OK: Status {r.status_code}, found {len(features)} restaurants")
            for f in features[:3]:
                name = f.get("properties", {}).get("name", "unnamed")
                website = f.get("properties", {}).get("website", "none")
                print(f"     - {name} (website: {website})")
            RESULTS["geoapify_restaurants"] = "PASS"
        else:
            print(f"   FAIL: Status {r.status_code}, features: {len(features)}")
            RESULTS["geoapify_restaurants"] = "FAIL"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["geoapify_restaurants"] = "ERROR"

# ── 3. Pinecone Policy RAG ──
print()
print("=" * 60)
print("3. PINECONE POLICY RAG")
print("=" * 60)
try:
    pinecone_key = os.getenv("PINECONE_API_KEY", "")
    pinecone_host = os.getenv("PINECONE_INDEX_HOST", "")
    if not pinecone_key or "replace" in pinecone_host:
        print("   SKIP: No Pinecone index host configured")
        RESULTS["pinecone"] = "SKIP (no index host)"
    else:
        from pinecone import Pinecone
        pc = Pinecone(api_key=pinecone_key)
        indexes = pc.list_indexes()
        print(f"   OK: Pinecone client connected, indexes: {indexes}")
        RESULTS["pinecone"] = "PASS (client only, no index host)"
except ImportError:
    print("   SKIP: pinecone package not installed")
    RESULTS["pinecone"] = "SKIP (not installed)"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["pinecone"] = "ERROR"

# ── 5. BeautifulSoup / Official Site Scraper ──
print()
print("=" * 60)
print("5. BEAUTIFULSOUP / OFFICIAL SITE SCRAPER")
print("=" * 60)
try:
    from bs4 import BeautifulSoup
    html = '<html><head><meta property="og:image" content="https://example.com/photo.jpg"></head><body><h1>Test Hotel</h1></body></html>'
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.select_one('meta[property="og:image"][content]')
    if meta and meta.get("content"):
        print(f"   OK: BeautifulSoup works, extracted image: {meta['content']}")
        RESULTS["beautifulsoup"] = "PASS"
    else:
        print("   FAIL: Could not extract og:image")
        RESULTS["beautifulsoup"] = "FAIL"
except ImportError:
    print("   SKIP: beautifulsoup4 package not installed")
    RESULTS["beautifulsoup"] = "SKIP (not installed)"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["beautifulsoup"] = "ERROR"

# ── 5b. Test a real HTTPS scrape ──
print()
print("=" * 60)
print("5b. REAL HTTPS SCRAPE TEST (example.com)")
print("=" * 60)
try:
    r = httpx.get("https://example.com", timeout=15, headers={"User-Agent": "TripLoopCommerceBot/0.1"})
    if r.status_code == 200:
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.string if soup.title else "no title"
        print(f"   OK: Fetched example.com, title='{title}'")
        RESULTS["scraper_https"] = "PASS"
    else:
        print(f"   FAIL: Status {r.status_code}")
        RESULTS["scraper_https"] = "FAIL"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["scraper_https"] = "ERROR"

# ── 6. Gemini / CrewAI Model ──
print()
print("=" * 60)
print("6. GEMINI API KEY")
print("=" * 60)
try:
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if not gemini_key or "replace" in gemini_key:
        print("   SKIP: No Gemini API key")
        RESULTS["gemini"] = "SKIP"
    else:
        r = httpx.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={gemini_key}",
            timeout=15,
        )
        if r.status_code == 200:
            models = r.json().get("models", [])
            print(f"   OK: Gemini API key works, {len(models)} models available")
            RESULTS["gemini"] = "PASS"
        else:
            print(f"   FAIL: Status {r.status_code}")
            print(f"   Response: {r.text[:200]}")
            RESULTS["gemini"] = "FAIL"
except Exception as e:
    print(f"   ERROR: {e}")
    RESULTS["gemini"] = "ERROR"

# ── SUMMARY ──
print()
print("=" * 60)
print("SUMMARY")
print("=" * 60)
for service, status in RESULTS.items():
    icon = "OK" if "PASS" in status else ("--" if "SKIP" in status else "XX")
    print(f"  [{icon}] {service}: {status}")
