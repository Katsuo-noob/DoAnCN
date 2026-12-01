# Sử dụng image TensorFlow chính thức có hỗ trợ GPU
FROM tensorflow/tensorflow:2.16.1-gpu

# Cài đặt các thư viện hệ thống cần thiết
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Đặt thư mục làm việc
WORKDIR /app

# Copy file requirements.txt (nếu có) và cài đặt
# (Tôi khuyên bạn nên tạo file requirements.txt từ pip freeze)
COPY requirements.txt .
RUN pip install --no-cache-dir --ignore-installed -r requirements.txt

# Copy toàn bộ code vào container
COPY . .

# Mở cổng 5000 cho Flask
EXPOSE 5000

# Lệnh mặc định khi container khởi chạy
CMD ["python", "run.py"]