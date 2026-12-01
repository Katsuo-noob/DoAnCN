"""Đánh giá model trên tập dữ liệu Test độc lập (Custom Test Set)."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

from app.deep_learning.preprocessing import Preprocessor

def evaluate_custom(model_name: str, custom_test_path: str):
    print(f"Đang tải model: {model_name}...")
    model_path = Path(f"artifacts/{model_name}/best_model.keras")
    model = tf.keras.models.load_model(model_path, compile=False)
    
    print(f"Đang tải dữ liệu test từ: {custom_test_path}...")
    df = pd.read_csv(custom_test_path)
    X_texts = df["text"].astype(str).tolist()
    y_true = df["label"].astype(int).values
    
    # Load preprocessor
    pre = Preprocessor.from_artifacts("artifacts")
    X_test = pre.transform_batch(X_texts)
    
    print("Đang dự đoán...")
    y_probs = model.predict(X_test, batch_size=256, verbose=1).ravel()
    
    # Sử dụng threshold = 0.5 (giống trong evaluate.py)
    threshold = 0.5
    y_pred = (y_probs >= threshold).astype(int)
    
    # Tính metrics
    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    cm = confusion_matrix(y_true, y_pred)
    tn, fp, fn, tp = cm.ravel()
    
    print("\n" + "=" * 50)
    print(f"KẾT QUẢ ĐÁNH GIÁ TRÊN TẬP TEST ĐỘC LẬP — {model_name}")
    print("=" * 50)
    print(f"Tổng số mẫu test: {len(y_true)}")
    print(f"Confusion Matrix:")
    print(f"  TN={tn}, FP={fp}")
    print(f"  FN={fn}, TP={tp}")
    print(f"\nMetrics:")
    print(f"  Accuracy:  {acc:.4f}")
    print(f"  Precision: {prec:.4f}")
    print(f"  Recall:    {rec:.4f}")
    print(f"  F1-score:  {f1:.4f}")
    print("=" * 50)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, choices=["cnn_1d", "cnn_bilstm"])
    parser.add_argument("--test_path", default="dataset/my_test/my_test_dataset.csv")
    args = parser.parse_args()
    
    evaluate_custom(args.model, args.test_path)
    