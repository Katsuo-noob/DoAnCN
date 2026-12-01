from app.deep_learning.preprocessing import Preprocessor

p = Preprocessor.from_artifacts("artifacts")

samples = [
    "' OR 1=1 --",
    "hello world",
    "",
    "'; DROP TABLE users; --",
    "a" * 300,  # > max_len → bị truncate
]

print(f"max_len = {p.max_len}, vocab_size = {len(p.char2id)}")
for s in samples:
    out = p.transform(s)
    print(f"\nInput: {repr(s[:60])}{'...' if len(s) > 60 else ''} (len={len(s)})")
    print(f"  Output shape: {out.shape}, dtype: {out.dtype}")
    print(f"  First 15:     {out[:15].tolist()}")
    # Kiểm tra pad: các phần tử cuối phải = 0
    nonzero = (out != 0).sum()
    print(f"  Non-pad count: {nonzero}")