"""Smoke test — chỉ verify fixture hoạt động."""


def test_app_fixture(app):
    """App tạo được, DB schema có."""
    assert app is not None
    assert app.config["TESTING"] is True


def test_admin_user(admin_user):
    """Admin user tồn tại, password đúng."""
    assert admin_user is not None
    assert admin_user.username == "admin"
    assert admin_user.check_password("Admin@123456")


def test_client_anonymous(client):
    """Client chưa login — dashboard redirect về login."""
    r = client.get("/dashboard/", follow_redirects=False)
    assert r.status_code == 302
    assert "/auth/login" in r.headers.get("Location", "")


def test_logged_in_client(logged_in_client):
    """Client đã login — dashboard 200."""
    r = logged_in_client.get("/dashboard/", follow_redirects=False)
    assert r.status_code == 200


def test_sample_events(app, sample_events):
    """sample_events tạo 5 event."""
    from app.models.security_event import SecurityEvent
    with app.app_context():
        assert SecurityEvent.query.count() == 5


def test_sample_blocked_ip(sample_blocked_ip):
    """sample_blocked_ip tạo 1 IP."""
    assert sample_blocked_ip == "10.0.0.99"