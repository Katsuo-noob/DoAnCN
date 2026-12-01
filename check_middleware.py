from app import create_app

app = create_app()
client = app.test_client()

print("=" * 70)
print("TEST END-TO-END PIPELINE")
print("=" * 70)

# ---- Test 1: request bình thường ----
print("\n=== Test 1: GET /health (bị skip) ===")
r = client.get("/health")
print(f"  Status: {r.status_code}")
print(f"  X-Request-Id: {r.headers.get('X-Request-Id')}")
print(f"  X-Detection-Model: {r.headers.get('X-Detection-Model')} (None vì skip)")

# ---- Test 2: search với input bình thường ----
print("\n=== Test 2: GET /?q=hello (input bình thường) ===")
r = client.get("/?q=hello")
print(f"  Status: {r.status_code}")
print(f"  X-Detection-Result: {r.headers.get('X-Detection-Result')}")
print(f"  X-Detection-Risk: {r.headers.get('X-Detection-Risk')}")
print(f"  X-Detection-Confidence: {r.headers.get('X-Detection-Confidence')}")
print(f"  X-Detection-Action: {r.headers.get('X-Detection-Action')}")

# ---- Test 3: search với SQLi rõ ràng ----
print("\n=== Test 3: GET /?q=' OR 1=1 -- (SQLi) ===")
r = client.get("/?q='+OR+1=1+--")
print(f"  Status: {r.status_code}")
print(f"  X-Detection-Result: {r.headers.get('X-Detection-Result')}")
print(f"  X-Detection-Risk: {r.headers.get('X-Detection-Risk')}")
print(f"  X-Detection-Confidence: {r.headers.get('X-Detection-Confidence')}")
print(f"  X-Detection-Action: {r.headers.get('X-Detection-Action')}")

# ---- Test 4: SQLi nặng (Union-based) ----
print("\n=== Test 4: GET /?q=UNION SELECT - SQLi nặng ===")
import urllib.parse as _up
payload = _up.quote("' UNION SELECT null, version() --")
r = client.get(f"/?q={payload}")
print(f"  Status: {r.status_code}")
print(f"  X-Detection-Risk: {r.headers.get('X-Detection-Risk')}")
print(f"  X-Detection-Confidence: {r.headers.get('X-Detection-Confidence')}")
print(f"  X-Detection-Action: {r.headers.get('X-Detection-Action')}")

# ---- Test 5: POST form với SQLi ----
print("\n=== Test 5: POST /auth/login với SQLi trong username ===")
r = client.post("/auth/login", data={
    "username": "admin' or '1'='1",
    "password": "whatever",
})
print(f"  Status: {r.status_code}")
# /auth/login bị skip → không có header detection
print(f"  X-Detection-Result: {r.headers.get('X-Detection-Result')} (None vì skip)")

# ---- Test 6: API predict ----
print("\n=== Test 6: POST /api/predict ===")
r = client.post("/api/predict", json={"input": "' OR 1=1 --"})
print(f"  Status: {r.status_code}")
print(f"  Body: {r.get_json()}")