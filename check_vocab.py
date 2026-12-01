import json

v = json.load(open("artifacts/vocab.json", encoding="utf-8"))
chars = v["char2id"]

must_have = {
    "single_quote": "'",
    "double_quote": '"',
    "semicolon": ";",
    "dash": "-",
    "slash": "/",
    "star": "*",
    "percent": "%",
    "at": "@",
    "hash": "#",
    "backslash": "\\",
    "left_paren": "(",
    "right_paren": ")",
    "equals": "=",
    "space": " ",
}

print(f"Vocab size: {v['size']}")
print("--- Kiểm tra ký tự quan trọng ---")
ok = True
for name, ch in must_have.items():
    present = ch in chars
    print(f"  {name:15s} {repr(ch):8s} → {'OK' if present else 'MISSING'}")
    if not present:
        ok = False

print("\nTổng:", "OK" if ok else "THIẾU KÝ TỰ QUAN TRỌNG")