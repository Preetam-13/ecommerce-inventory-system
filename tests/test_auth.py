def test_register_login_and_me(client):
    response = client.post("/auth/register", json={"email": "Bob@Test.com", "password": "password123"})
    assert response.status_code == 201
    assert response.json()["email"] == "bob@test.com"
    assert response.json()["role"] == "customer"

    token = client.post("/auth/login", data={"username": "bob@test.com", "password": "password123"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "bob@test.com"


def test_duplicate_email_is_rejected(client):
    body = {"email": "bob@test.com", "password": "password123"}
    client.post("/auth/register", json=body)
    response = client.post("/auth/register", json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_wrong_password_is_rejected(client):
    client.post("/auth/register", json={"email": "bob@test.com", "password": "password123"})
    response = client.post("/auth/login", data={"username": "bob@test.com", "password": "wrong-password"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_missing_or_bad_token_is_rejected(client):
    assert client.get("/auth/me").status_code == 401
    response = client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_validation_errors_use_the_standard_format(client):
    response = client.post("/auth/register", json={"email": "not-an-email", "password": "short"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert {d["field"] for d in error["details"]} == {"body.email", "body.password"}
