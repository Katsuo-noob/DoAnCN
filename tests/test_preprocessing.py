"""Test cho module preprocessing — đảm bảo tính nhất quán và không regression."""
import numpy as np
import pytest


class TestPreprocessorShape:
    def test_output_shape_is_max_len(self, preprocessor):
        out = preprocessor.transform("hello")
        assert out.shape == (preprocessor.max_len,)
        assert out.dtype == np.int32

    def test_empty_string_all_pad(self, preprocessor):
        out = preprocessor.transform("")
        assert (out == preprocessor.pad_idx).all()

    def test_short_string_padded(self, preprocessor):
        out = preprocessor.transform("hi")
        # 2 ký tự + phần còn lại là pad
        assert out[0] != preprocessor.pad_idx
        assert out[1] != preprocessor.pad_idx
        assert (out[2:] == preprocessor.pad_idx).all()

    def test_long_string_truncated(self, preprocessor):
        s = "a" * (preprocessor.max_len + 50)
        out = preprocessor.transform(s)
        assert len(out) == preprocessor.max_len
        assert (out != preprocessor.pad_idx).all()


class TestPreprocessorEncoding:
    def test_no_unk_for_known_chars(self, preprocessor):
        out = preprocessor.transform("hello world 123")
        assert preprocessor.unk_idx not in out.tolist()

    def test_unknown_char_maps_to_unk(self, preprocessor):
        # Ký tự gần như chắc chắn không có trong vocab (emoji)
        out = preprocessor.transform("😀")
        assert out[0] == preprocessor.unk_idx

    def test_sqli_chars_preserved(self, preprocessor):
        """Các ký tự đặc trưng SQLi phải có trong vocab."""
        important = ["'", '"', ";", "-", "/", "*", "(", ")", "=", "%", "@", "#"]
        for ch in important:
            assert ch in preprocessor.char2id, f"Thiếu ký tự {ch!r} trong vocab"

    def test_lowercase_false_keeps_case(self, preprocessor):
        """Cấu hình lowercase=false → 'A' và 'a' phải khác id."""
        if preprocessor.lowercase:
            pytest.skip("Config lowercase=true, bỏ qua test case-sensitivity")
        ids_A = preprocessor.encode("A")
        ids_a = preprocessor.encode("a")
        assert ids_A != ids_a

    def test_idempotent_normalize(self, preprocessor):
        """Normalize 2 lần = normalize 1 lần."""
        s = "‘quoted’"
        n1 = preprocessor.normalize(s)
        n2 = preprocessor.normalize(n1)
        assert n1 == n2

    def test_smart_quotes_to_ascii(self, preprocessor):
        """Smart quote phải map về ASCII quote."""
        s = "‘abc’"  # ‘abc’
        n = preprocessor.normalize(s)
        assert n == "'abc'"


class TestPreprocessorBatch:
    def test_transform_batch_shape(self, preprocessor):
        texts = ["a", "bb", "ccc"]
        out = preprocessor.transform_batch(texts)
        assert out.shape == (3, preprocessor.max_len)

    def test_batch_matches_individual(self, preprocessor):
        texts = ["' OR 1=1 --", "hello", "", "DROP TABLE"]
        batch = preprocessor.transform_batch(texts)
        for i, t in enumerate(texts):
            single = preprocessor.transform(t)
            np.testing.assert_array_equal(batch[i], single)


class TestPreprocessorConsistency:
    def test_same_input_same_output(self, preprocessor):
        """Cùng input → cùng output (tất định, không random)."""
        s = "' UNION SELECT null, version() --"
        out1 = preprocessor.transform(s)
        out2 = preprocessor.transform(s)
        np.testing.assert_array_equal(out1, out2)

    def test_reload_gives_same_output(self, preprocessor):
        """Load lại từ artifacts → cùng kết quả (đảm bảo không phụ thuộc state)."""
        from app.deep_learning.preprocessing import Preprocessor
        p2 = Preprocessor.from_artifacts("artifacts")
        s = "admin' OR '1'='1"
        np.testing.assert_array_equal(
            preprocessor.transform(s), p2.transform(s)
        )


class TestPreprocessorEdgeCases:
    def test_single_space(self, preprocessor):
        out = preprocessor.transform(" ")
        # " " được strip ở normalize → rỗng
        assert (out == preprocessor.pad_idx).all()

    def test_whitespace_only_stripped(self, preprocessor):
        out = preprocessor.transform("   \t\n  ")
        assert (out == preprocessor.pad_idx).all()

    def test_non_string_input_handled(self, preprocessor):
        """None/int không crash."""
        assert (preprocessor.transform(None) == preprocessor.pad_idx).all()
        assert (preprocessor.transform(123) == preprocessor.pad_idx).all()

    def test_known_unicode_not_unk(self, preprocessor):
        """Nếu ký tự unicode có trong vocab → không bị map UNK.

        Lưu ý: vocab chỉ build từ TRAIN set, nên một số ký tự Tây Ban Nha
        (như ñ) chỉ xuất hiện ở val/test sẽ map UNK. Đó là hành vi đúng.
        Test này kiểm tra: ký tự NÀO có trong vocab thì encode đúng.
        """
        # Tìm một ký tự unicode (không phải ASCII) có trong vocab
        non_ascii_chars = [
            ch for ch in preprocessor.char2id.keys()
            if len(ch) == 1 and ord(ch) > 127 and ch not in ("[PAD]", "[UNK]")
        ]
        if not non_ascii_chars:
            pytest.skip("Vocab không có ký tự non-ASCII nào")
        ch = non_ascii_chars[0]
        out = preprocessor.encode(ch)
        assert len(out) == 1
        assert out[0] != preprocessor.unk_idx, f"Ký tự {ch!r} bị map UNK dù có trong vocab"

    def test_unknown_unicode_maps_to_unk(self, preprocessor):
        """Ký tự không có trong vocab → map UNK (hành vi đúng)."""
        # Ký tự gần như chắc chắn không có trong train: chữ Hán
        out = preprocessor.encode("中")
        assert out[0] == preprocessor.unk_idx