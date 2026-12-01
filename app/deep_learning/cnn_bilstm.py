"""Kiến trúc CNN + BiLSTM cho phân loại SQLi.

Input:  (batch, max_len)         — id ký tự
Output: (batch, 1)               — xác suất SQLi (0..1)
"""
from __future__ import annotations
import tensorflow as tf
from tensorflow.keras import layers, models, optimizers, regularizers
import os
os.environ['CUDA_VISIBLE_DEVICES'] = '-1'  # Ẩn GPU, chỉ dùng CPU
import tensorflow as tf

def build_cnn_bilstm(
    vocab_size: int,
    max_len: int,
    embed_dim: int = 64,
    filters: int = 128,
    kernel_size: int = 5,
    lstm_units: int = 64,
    dense_units: int = 64,
    dropout: float = 0.4,
    learning_rate: float = 0.001,
    l2_reg: float = 1e-5,
) -> "models.Model":
    """Build model CNN-BiLSTM."""
    reg = regularizers.l2(l2_reg) if l2_reg > 0 else None

    inputs = layers.Input(shape=(max_len,), dtype="int32", name="char_ids")

    x = layers.Embedding(
        input_dim=vocab_size,
        output_dim=embed_dim,
        name="embedding",
    )(inputs)

    # Conv1D trích xuất đặc trưng cục bộ
    x = layers.Conv1D(
        filters=filters,
        kernel_size=kernel_size,
        padding="valid",
        activation="relu",
        kernel_regularizer=reg,
        name="conv1",
    )(x)
    x = layers.MaxPooling1D(pool_size=2, name="pool1")(x)

    # === SỬA LẠI: CHỈ DÙNG DUY NHẤT 1 LỚP LSTM VÀ ÉP CHẠY TRÊN CPU ===
    with tf.device('/CPU:0'):
        x = layers.Bidirectional(
            layers.LSTM(
                lstm_units,
                return_sequences=False,
                dropout=0.2,
                recurrent_dropout=0.0,
                kernel_regularizer=reg,
            ),
            name="bilstm",
        )(x)
    # ==============================================================

    # Classifier head
    x = layers.Dropout(dropout, name="dropout1")(x)
    x = layers.Dense(
        dense_units, activation="relu", kernel_regularizer=reg, name="dense1"
    )(x)
    x = layers.Dropout(dropout, name="dropout2")(x)

    outputs = layers.Dense(1, activation="sigmoid", name="output")(x)

    model = models.Model(inputs=inputs, outputs=outputs, name="cnn_bilstm")
    model.compile(
        optimizer=optimizers.Adam(learning_rate=learning_rate),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    return model