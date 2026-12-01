from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from app.security.extractor import InputExtractor

extractor = InputExtractor()

# ---- Test 1: query string ----
b = EnvironBuilder(path="/search", query_string="q=' OR 1=1 --&id=42")
req = Request(b.get_environ())
r = extractor.extract(req)
print("=== Test 1: query string ===")
for it in r["items"]:
    print("  ", it)
print("  total:", r["total_fields"])

# ---- Test 2: form POST ----
b = EnvironBuilder(path="/login", method="POST",
                   data={"username": "admin' or '1'='1", "password": "secret123"})
req = Request(b.get_environ())
r = extractor.extract(req)
print("\n=== Test 2: form (password phải bị bỏ qua) ===")
for it in r["items"]:
    print("  ", it)

# ---- Test 3: JSON body ----
b = EnvironBuilder(path="/api/search", method="POST",
                   json={"keyword": "' UNION SELECT null, version() --",
                         "limit": 10, "token": "abc"})
req = Request(b.get_environ())
r = extractor.extract(req)
print("\n=== Test 3: JSON (token phải bị bỏ qua) ===")
for it in r["items"]:
    print("  ", it)

# ---- Test 4: input dài > 4096 ----
long_input = "' OR 1=1 -- " + "x" * 5000
b = EnvironBuilder(path="/search", query_string={"q": long_input})
req = Request(b.get_environ())
r = extractor.extract(req)
print("\n=== Test 4: input > max_input_length ===")
print("  truncated:", r["items"][0]["truncated"])
print("  len(value):", len(r["items"][0]["value"]))
print("  truncated_count:", r["truncated_count"])

# ---- Test 5: summarize_for_log ----
print("\n=== Test 5: summarize_for_log ===")
print("  ", extractor.summarize_for_log(r["items"]))