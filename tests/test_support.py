import re
import uuid

from app import User, app, db


TEST_PASSWORD = "Correct-Horse-Battery-42!"


def csrf_token(client):
    response = client.get("/")
    match = re.search(
        r'<meta name="csrf-token" content="([^"]+)"',
        response.get_data(as_text=True),
    )
    if not match:
        raise AssertionError("The page did not provide a CSRF token.")
    return match.group(1)


def post_with_csrf(client, url, data=None, **kwargs):
    values = dict(data or {})
    values["csrf_token"] = csrf_token(client)
    return client.post(url, data=values, **kwargs)


def create_logged_in_user(client, name="Test user"):
    email = f"test-{uuid.uuid4().hex}@example.test"
    with app.app_context():
        user = User(name=name, email=email)
        user.set_password(TEST_PASSWORD)
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    token = csrf_token(client)
    response = client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": TEST_PASSWORD,
        },
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
    )
    if response.status_code != 302:
        raise AssertionError(f"Test user login failed: {response.status_code}")
    return user_id, email
