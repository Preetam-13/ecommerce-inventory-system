from app.cache import product_key


def test_only_admins_can_manage_products(client, customer, admin):
    body = {"name": "Phone", "category": "electronics", "price": "20000.00", "stock": 5}
    assert client.post("/products", json=body, headers=customer).status_code == 403
    assert client.post("/products", json=body).status_code == 401
    assert client.post("/products", json=body, headers=admin).status_code == 201


def test_list_supports_pagination_and_filters(client, make_product):
    make_product("Laptop", "electronics", "50000.00", 3)
    make_product("Phone", "electronics", "20000.00", 0)
    make_product("Desk", "furniture", "8000.00", 2)

    page = client.get("/products", params={"page": 1, "size": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2

    names = lambda params: [p["name"] for p in client.get("/products", params=params).json()["items"]]
    assert names({"category": "electronics"}) == ["Laptop", "Phone"]
    assert names({"max_price": "20000"}) == ["Phone", "Desk"]
    assert names({"in_stock": "true"}) == ["Laptop", "Desk"]
    assert names({"q": "des"}) == ["Desk"]


def test_invalid_price_is_rejected(client, admin):
    body = {"name": "Free thing", "category": "misc", "price": "0", "stock": 1}
    assert client.post("/products", json=body, headers=admin).status_code == 422


def test_product_details_are_cached_and_cleared_on_update(client, admin, cache, make_product):
    product = make_product(price="100.00")
    key = product_key(product["id"])

    assert client.get(f"/products/{product['id']}").json()["price"] == "100.00"
    assert cache.get(key)["price"] == "100.00"  # stored in the cache

    client.patch(f"/products/{product['id']}", json={"price": "120.00"}, headers=admin)
    assert cache.get(key) is None  # update cleared it
    assert client.get(f"/products/{product['id']}").json()["price"] == "120.00"


def test_unknown_product_returns_404(client):
    response = client.get("/products/999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_restock_and_write_off(client, admin, make_product):
    product = make_product(stock=5)
    url = f"/products/{product['id']}/stock"
    assert client.post(url, json={"change": 3}, headers=admin).json()["stock"] == 8
    assert client.post(url, json={"change": -8}, headers=admin).json()["stock"] == 0
    response = client.post(url, json={"change": -1}, headers=admin)
    assert response.status_code == 409


def test_stock_cannot_drop_below_reserved_units(client, admin, customer, make_product):
    product = make_product(stock=5)
    client.post("/cart/items", json={"product_id": product["id"], "quantity": 4}, headers=customer)
    client.post("/orders", headers=customer)  # reserves 4

    response = client.post(f"/products/{product['id']}/stock", json={"change": -2}, headers=admin)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stock_below_reserved"
