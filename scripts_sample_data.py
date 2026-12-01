import pandas as pd
from sklearn.model_selection import train_test_split
import os

# 1. Đọc TOÀN BỘ file dataset gốc (1.2 triệu dòng)
print("Đang đọc toàn bộ dữ liệu gốc...")
input_csv = "dataset/raw/dataset.csv" # Sửa lại đường dẫn nếu cần
df = pd.read_csv(input_csv)

print(f"Tổng số mẫu gốc: {len(df)}")
print(f"Tổng số SQLi gốc: {df['label'].sum()}")

# 2. Lấy ngẫu nhiên 500.000 mẫu (stratify để giữ nguyên tỷ lệ SQLi)
print("Đang lấy mẫu ngẫu nhiên 500.000 dòng...")
df_sample, _ = train_test_split(
    df, 
    train_size=500000, 
    random_state=42, 
    stratify=df["label"] # Cực kỳ quan trọng: Giữ nguyên tỷ lệ
)

# 3. Tách tiếp 10% từ 500.000 mẫu đó ra làm Validation
# (Để đảm bảo tập Validation cũng ngẫu nhiên)
df_train, df_val = train_test_split(
    df_sample, 
    test_size=0.1, 
    random_state=42, 
    stratify=df_sample["label"]
)

# 4. Ghi đè lại vào thư mục processed
os.makedirs("dataset/processed", exist_ok=True)

# Đổi tên cột full_query thành text cho giống pipeline cũ
df_train = df_train.rename(columns={"full_query": "text"})
df_val = df_val.rename(columns={"full_query": "text"})

df_train[["text", "label"]].to_csv("dataset/processed/train.csv", index=False)
df_val[["text", "label"]].to_csv("dataset/processed/val.csv", index=False)

print("\n=== HOÀN TẤT LẤY MẪU ===")
print(f"Tập Train: {len(df_train)} mẫu (SQLi: {df_train['label'].sum()})")
print(f"Tập Val: {len(df_val)} mẫu (SQLi: {df_val['label'].sum()})")