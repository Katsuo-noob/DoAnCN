from app.security.risk_engine import RiskEngine, RiskDecision

engine = RiskEngine(low_max=0.5, medium_max=0.7, high_max=0.9)

cases = [
    (0, 0.02, "NORMAL rõ ràng"),
    (0, 0.45, "NORMAL nhưng confidence cao (vẫn low)"),
    (1, 0.20, "SQLi confidence thấp → low"),
    (1, 0.60, "SQLi medium"),
    (1, 0.80, "SQLi high"),
    (1, 0.95, "SQLi critical"),
    (1, 1.00, "SQLi chắc chắn"),
    (1, 0.50, "SQLi đúng ngưỡng low→medium"),
    (1, 0.70, "SQLi đúng ngưỡng medium→high"),
    (1, 0.90, "SQLi đúng ngưỡng high→critical"),
]

print(f"{'label':>5} {'conf':>6}  {'risk':<10} {'action':<7} reason")
print("-" * 70)
for label, conf, _desc in cases:
    d = engine.evaluate(label, conf)
    print(f"{label:>5} {conf:>6.2f}  {d.risk_level:<10} {d.action:<7} {d.reason}")

# Test validate ngưỡng
print("\n=== Test validate ngưỡng không hợp lệ ===")
for bad in [(0.7, 0.5, 0.9), (0.5, 0.5, 0.9), (0.5, 0.9, 1.5)]:
    try:
        RiskEngine(*bad)
        print(f"  {bad}: KHÔNG báo lỗi (sai)")
    except ValueError as e:
        print(f"  {bad}: OK - {e}")