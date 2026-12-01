import pandas as pd
from sklearn.model_selection import train_test_split
import os

# 1. Đọc toàn bộ file dataset gốc
print("Đang đọc dữ liệu gốc (1.2 triệu dòng)...")
input_csv = "dataset/raw/dataset.csv" # Sửa lại đường dẫn nếu file của bạn nằm chỗ khác
df = pd.read_csv(input_csv)

print(f"Tổng số mẫu gốc: {len(df)}")
print(f"Tổng số SQLi gốc: {df['label'].sum()}")

# 2. Lấy ngẫu nhiên 70.000 mẫu (Stratified - giữ nguyên tỷ lệ SQLi/Normal)
print("Đang lấy ngẫu nhiên 70.000 dòng để làm tập Test độc lập...")
# Chúng ta dùng train_test_split, nhưng thực chất là lấy ra 70k dòng ngẫu nhiên
# Phần "train" ở đây là phần dư (không dùng), phần "test" là 70k mẫu ta cần.
_, my_test_set = train_test_split(
    df, 
    test_size=70000, 
    random_state=42, 
    stratify=df["label"] # Giữ nguyên tỷ lệ 9% SQLi
)

# 3. Đổi tên cột cho giống pipeline cũ (full_query -> text)
my_test_set = my_test_set.rename(columns={"full_query": "text"})

# 4. Lưu ra file riêng, KHÔNG ghi đè vào thư mục processed
output_dir = "dataset/my_test"
os.makedirs(output_dir, exist_ok=True)
output_path = os.path.join(output_dir, "my_test_dataset.csv")

my_test_set[["text", "label"]].to_csv(output_path, index=False)

print("\n=== HOÀN TẤT TẠO TẬP TEST ĐỘC LẬP ===")
print(f"Đã lưu: {output_path}")
print(f"Tổng số mẫu: {len(my_test_set)}")
print(f"Số mẫu SQLi: {my_test_set['label'].sum()}")
print(f"Số mẫu Normal: {len(my_test_set) - my_test_set['label'].sum()}")