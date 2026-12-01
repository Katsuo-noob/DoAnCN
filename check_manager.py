from app import create_app
from app.deep_learning.model_manager import ModelManager

app = create_app()
with app.app_context():
    mm = ModelManager()
    print("status:", mm.status())
    print("current model:", mm.current_model())
    print("ready:", mm.is_ready())

    # Test switch (không thực sự switch nếu đã cùng model)
    ok, msg = mm.switch_model("cnn_1d")
    print("switch cnn_1d:", ok, msg)

    # Test hot-swap sang BiLSTM
    ok, msg = mm.switch_model("cnn_bilstm")
    print("switch cnn_bilstm:", ok, msg)
    print("current model:", mm.current_model())

    # Switch lại
    ok, msg = mm.switch_model("cnn_1d")
    print("switch back:", ok, msg)