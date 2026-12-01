"""Kiến trúc CNN 1D cho phân loại SQLi.

Input:  (batch, max_len)         — id ký tự
Output: (batch, 1)               — xác suất SQLi (0..1)
"""
from __future__ import annotations

from typing import Any

from tensorflow.keras import layers, models, optimizers, regularizers


def build_cnn_1d(
    vocab_size: int,
    max_len: int,
    embed_dim: int = 64,
    filters: int = 128,
    kernel_size: int = 5,
    dense_units: int = 64,
    dropout: float = 0.4,
    learning_rate: float = 0.001,
    l2_reg: float = 1e-5,
) -> "models.Model":
    """Build model CNN 1D.

    Args:
        vocab_size: số ký tự trong vocab (bao gồm PAD và UNK).
        max_len:    độ dài chuỗi sau padding.
        embed_dim:  số chiều embedding.
        filters:    số filter của Conv1D.
        kernel_size: kích thước kernel.
        dense_units: số neuron lớp Dense trước output.
        dropout:    tỷ lệ dropout.
        learning_rate: learning rate cho Adam.
        l2_reg:     hệ số L2 regularization (chống overfit).
    """
    reg = regularizers.l2(l2_reg) if l2_reg > 0 else None

    inputs = layers.Input(shape=(max_len,), dtype="int32", name="char_ids")

    # Embedding — mask_zero=True để bỏ qua pad trong pooling
    x = layers.Embedding(
        input_dim=vocab_size,
        output_dim=embed_dim,
        name="embedding",
    )(inputs)

    # Block Conv 1
    x = layers.Conv1D(
        filters=filters,
        kernel_size=kernel_size,
        padding="valid",
        activation="relu",
        kernel_regularizer=reg,
        name="conv1",
    )(x)
    x = layers.MaxPooling1D(pool_size=2, name="pool1")(x)

    # Block Conv 2
    x = layers.Conv1D(
        filters=filters,
        kernel_size=kernel_size,
        padding="valid",
        activation="relu",
        kernel_regularizer=reg,
        name="conv2",
    )(x)

    # Global max pooling — giữ đặc trưng nổi bật nhất
    x = layers.GlobalMaxPooling1D(name="global_max_pool")(x)

    # Classifier head
    x = layers.Dropout(dropout, name="dropout1")(x)
    x = layers.Dense(
        dense_units, activation="relu", kernel_regularizer=reg, name="dense1"
    )(x)
    x = layers.Dropout(dropout, name="dropout2")(x)

    outputs = layers.Dense(1, activation="sigmoid", name="output")(x)

    model = models.Model(inputs=inputs, outputs=outputs, name="cnn_1d")
    model.compile(
        optimizer=optimizers.Adam(learning_rate=learning_rate),
        loss="binary_crossentropy",
        metrics=["accuracy"],
    )
    return model