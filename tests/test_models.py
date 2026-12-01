"""Test kiến trúc 2 model — đảm bảo shape, params, layer, forward pass."""
import numpy as np
import pytest

from app.deep_learning.cnn_1d import build_cnn_1d
from app.deep_learning.cnn_bilstm import build_cnn_bilstm


VOCAB_SIZE = 127
MAX_LEN = 200


@pytest.fixture(scope="module")
def model_cnn():
    return build_cnn_1d(vocab_size=VOCAB_SIZE, max_len=MAX_LEN)


@pytest.fixture(scope="module")
def model_bilstm():
    return build_cnn_bilstm(vocab_size=VOCAB_SIZE, max_len=MAX_LEN)


# ===================== CNN 1D =====================
class TestCNN1D:
    def test_input_shape(self, model_cnn):
        assert model_cnn.input_shape == (None, MAX_LEN)

    def test_output_shape(self, model_cnn):
        assert model_cnn.output_shape == (None, 1)

    def test_total_params(self, model_cnn):
        assert model_cnn.count_params() == 139_585

    def test_loss(self, model_cnn):
        assert model_cnn.loss == "binary_crossentropy"

    def test_optimizer_is_adam(self, model_cnn):
        from tensorflow.keras.optimizers import Adam
        assert isinstance(model_cnn.optimizer, Adam)

    def test_last_activation_sigmoid(self, model_cnn):
        last = model_cnn.layers[-1]
        assert last.activation.__name__ == "sigmoid"

    def test_has_required_layers(self, model_cnn):
        layer_types = [type(l).__name__ for l in model_cnn.layers]
        for required in ("Embedding", "Conv1D", "MaxPooling1D",
                         "GlobalMaxPooling1D", "Dropout", "Dense"):
            assert required in layer_types, f"Thiếu layer {required}"

    def test_no_bilstm(self, model_cnn):
        """CNN 1D không được có LSTM/Bidirectional."""
        layer_types = [type(l).__name__ for l in model_cnn.layers]
        assert "LSTM" not in layer_types
        assert "Bidirectional" not in layer_types

    def test_forward_pass(self, model_cnn):
        """Chạy forward pass với dữ liệu ngẫu nhiên, không crash."""
        X = np.random.randint(0, VOCAB_SIZE, size=(4, MAX_LEN), dtype=np.int32)
        y = model_cnn.predict(X, verbose=0)
        assert y.shape == (4, 1)
        assert ((y >= 0) & (y <= 1)).all()


# ===================== CNN-BiLSTM =====================
class TestCNNBiLSTM:
    def test_input_shape(self, model_bilstm):
        assert model_bilstm.input_shape == (None, MAX_LEN)

    def test_output_shape(self, model_bilstm):
        assert model_bilstm.output_shape == (None, 1)

    def test_total_params(self, model_bilstm):
        assert model_bilstm.count_params() == 156_353

    def test_loss(self, model_bilstm):
        assert model_bilstm.loss == "binary_crossentropy"

    def test_optimizer_is_adam(self, model_bilstm):
        from tensorflow.keras.optimizers import Adam
        assert isinstance(model_bilstm.optimizer, Adam)

    def test_last_activation_sigmoid(self, model_bilstm):
        last = model_bilstm.layers[-1]
        assert last.activation.__name__ == "sigmoid"

    def test_has_required_layers(self, model_bilstm):
        layer_types = [type(l).__name__ for l in model_bilstm.layers]
        for required in ("Embedding", "Conv1D", "MaxPooling1D",
                         "Bidirectional", "Dropout", "Dense"):
            assert required in layer_types, f"Thiếu layer {required}"

    def test_has_bilstm(self, model_bilstm):
        """Phải có Bidirectional wrapping LSTM.

        Lưu ý: Keras 3 không expose .layer trên Bidirectional nữa,
        nên ta kiểm tra gián tiếp: phải có layer Bidirectional,
        và bên trong nó phải có LSTM cell (qua class name của _layers).
        """
        from tensorflow.keras.layers import Bidirectional
        bi_layers = [l for l in model_bilstm.layers if isinstance(l, Bidirectional)]
        assert len(bi_layers) == 1, "Phải có đúng 1 layer Bidirectional"

        bi = bi_layers[0]
        # Keras 3: duyệt _layers để tìm LSTM cell
        inner_names = [type(x).__name__ for x in getattr(bi, "_layers", [])]
        assert "LSTM" in inner_names, (
            f"Bidirectional không wrap LSTM. Layers bên trong: {inner_names}"
        )

    def test_forward_pass(self, model_bilstm):
        X = np.random.randint(0, VOCAB_SIZE, size=(4, MAX_LEN), dtype=np.int32)
        y = model_bilstm.predict(X, verbose=0)
        assert y.shape == (4, 1)
        assert ((y >= 0) & (y <= 1)).all()