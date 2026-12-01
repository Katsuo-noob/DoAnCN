"""Chuyển đổi dataset Superviz25-SQL sang định dạng text,label cho pipeline cũ."""
import pandas as pd
import os
from sklearn.model_selection import train_test_split

# 1. Đường dẫn file gốc
INPUT_CSV = "dataset/raw/dataset.csv" 
OUTPUT_DIR = "dataset/processed_superviz"

# 2. Đọc dữ liệu (chỉ lấy 2 cột cần thiết)
print(f"Đang đọc {INPUT_CSV}...")
df = pd.read_csv(INPUT_CSV, usecols=["full_query", "label"])

# Đổi tên cột cho giống pipeline cũ
df = df.rename(columns={"full_query": "text"})

# Xử lý giá trị null
df = df.dropna(subset=["text", "label"])

print(f"Tổng số mẫu gốc: {len(df)}")
print(f"Tổng số SQLi: {df['label'].sum()}")

# 3. TỰ CHIA LẠI TOÀN BỘ (80% Train, 10% Val, 10% Test)
# Bước 3.1: Tách 20% làm tập tạm (Temp) để sau đó chia tiếp
train_df, temp_df = train_test_split(
    df, 
    test_size=0.20, 
    random_state=42, 
    stratify=df["label"] # Đảm bảo tỷ lệ SQLi/Normal đồng đều
)

# Bước 3.2: Chia tập Temp (20%) thành Val (10%) và Test (10%)
val_df, test_df = train_test_split(
    temp_df, 
    test_size=0.50, 
    random_state=42, 
    stratify=temp_df["label"]
)

# 4. Lưu ra file CSV
os.makedirs(OUTPUT_DIR, exist_ok=True)

train_df.to_csv(f"{OUTPUT_DIR}/train.csv", index=False, quoting=1)
val_df.to_csv(f"{OUTPUT_DIR}/val.csv", index=False, quoting=1)
test_df.to_csv(f"{OUTPUT_DIR}/test.csv", index=False, quoting=1)

print("\n=== HOÀN TẤT CHIA LẠI ===")
print(f"Train: {len(train_df)} mẫu (SQLi: {train_df['label'].sum()})")
print(f"Val:   {len(val_df)} mẫu (SQLi: {val_df['label'].sum()})")
print(f"Test:  {len(test_df)} mẫu (SQLi: {test_df['label'].sum()})")
print(f"Dữ liệu mới đã lưu tại: {OUTPUT_DIR}/")