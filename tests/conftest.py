"""Tests run on a temporary SQLite file by default.
Set TEST_DATABASE_URL to run them on PostgreSQL instead (see README)."""

import os

os.environ.setdefault("BCRYPT_ROUNDS", "4")  # fast hashing for tests

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.cache import InMemoryCache, get_cache
from app.database import Base, get_db, make_engine
from app.main import app
from app.models import ADMIN, CUSTOMER, User
from app.security import create_access_token, hash_password


@pytest.fixture
def engine(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    eng = make_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def cache():
    return InMemoryCache()


@pytest.fixture
def client(session_factory, cache):
    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_cache] = lambda: cache
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(session_factory):
    """Create a user directly in the database and return (user_id, auth headers)."""

    def _make(email: str, role: str = CUSTOMER):
        with session_factory() as db:
            user = User(email=email, password_hash=hash_password("password123"), role=role)
            db.add(user)
            db.commit()
            return user.id, {"Authorization": f"Bearer {create_access_token(user)}"}

    return _make


@pytest.fixture
def admin(make_user):
    return make_user("admin@test.com", ADMIN)[1]


@pytest.fixture
def customer(make_user):
    return make_user("alice@test.com")[1]


@pytest.fixture
def make_product(client, admin):
    def _make(name="Laptop", category="electronics", price="50000.00", stock=10):
        response = client.post(
            "/products", json={"name": name, "category": category, "price": price, "stock": stock}, headers=admin
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _make
