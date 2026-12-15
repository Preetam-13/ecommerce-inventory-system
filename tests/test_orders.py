def product_state(client, product_id):
    p = client.get(f"/products/{product_id}").json()
    return p["stock"], p["reserved"], p["available"]


def add(client, headers, product_id, quantity):
    return client.post("/cart/items", json={"product_id": product_id, "quantity": quantity}, headers=headers)


def test_cart_add_remove_and_total(client, customer, make_product):
    laptop = make_product("Laptop", price="100.00")
    mouse = make_product("Mouse", price="25.50")
    add(client, customer, laptop["id"], 1)
    add(client, customer, mouse["id"], 2)
    cart = add(client, customer, laptop["id"], 1).json()  # adding again increases the quantity
    assert cart["total"] == "251.00"
    assert [(i["name"], i["quantity"]) for i in cart["items"]] == [("Laptop", 2), ("Mouse", 2)]

    cart = client.delete(f"/cart/items/{mouse['id']}", headers=customer).json()
    assert cart["total"] == "200.00"


def test_cannot_add_more_than_available(client, customer, make_product):
    product = make_product(stock=2)
    response = add(client, customer, product["id"], 3)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_stock"


def test_checkout_reserves_stock_and_empties_cart(client, customer, make_product):
    product = make_product(price="100.00", stock=5)
    add(client, customer, product["id"], 2)

    order = client.post("/orders", headers=customer)
    assert order.status_code == 201
    assert order.json()["status"] == "reserved"
    assert order.json()["total"] == "200.00"
    assert product_state(client, product["id"]) == (5, 2, 3)  # stock, reserved, available
    assert client.get("/cart", headers=customer).json()["items"] == []


def test_confirm_removes_stock_and_cannot_happen_twice(client, customer, make_product):
    product = make_product(stock=5)
    add(client, customer, product["id"], 2)
    order_id = client.post("/orders", headers=customer).json()["id"]

    response = client.post(f"/orders/{order_id}/confirm", headers=customer)
    assert response.json()["status"] == "confirmed"
    assert product_state(client, product["id"]) == (3, 0, 3)

    again = client.post(f"/orders/{order_id}/confirm", headers=customer)
    assert again.status_code == 409
    assert client.post(f"/orders/{order_id}/cancel", headers=customer).status_code == 409


def test_cancel_releases_reserved_stock(client, customer, make_product):
    product = make_product(stock=5)
    add(client, customer, product["id"], 2)
    order_id = client.post("/orders", headers=customer).json()["id"]

    assert client.post(f"/orders/{order_id}/cancel", headers=customer).json()["status"] == "cancelled"
    assert product_state(client, product["id"]) == (5, 0, 5)


def test_checkout_is_all_or_nothing(client, make_user, make_product):
    _, alice = make_user("alice@test.com")
    _, bob = make_user("bob@test.com")
    keyboard = make_product("Keyboard", stock=10)
    monitor = make_product("Monitor", stock=1)

    add(client, alice, monitor["id"], 1)
    add(client, bob, keyboard["id"], 2)
    add(client, bob, monitor["id"], 1)  # allowed: nothing is reserved yet

    assert client.post("/orders", headers=alice).status_code == 201  # Alice takes the last monitor
    response = client.post("/orders", headers=bob)
    assert response.status_code == 409
    assert "Monitor" in response.json()["error"]["message"]

    # Bob's keyboards were not reserved and his cart is untouched.
    assert product_state(client, keyboard["id"]) == (10, 0, 10)
    assert len(client.get("/cart", headers=bob).json()["items"]) == 2


def test_empty_cart_cannot_check_out(client, customer):
    response = client.post("/orders", headers=customer)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "cart_empty"


def test_customers_only_see_their_own_orders(client, make_user, admin, make_product):
    _, alice = make_user("alice@test.com")
    _, bob = make_user("bob@test.com")
    product = make_product()
    add(client, alice, product["id"], 1)
    order_id = client.post("/orders", headers=alice).json()["id"]

    assert client.get(f"/orders/{order_id}", headers=bob).status_code == 404
    assert client.post(f"/orders/{order_id}/cancel", headers=bob).status_code == 404
    assert client.get("/orders", headers=bob).json() == []
    assert client.get(f"/orders/{order_id}", headers=admin).status_code == 200


def test_checkout_clears_cached_stock(client, customer, cache, make_product):
    product = make_product(stock=5)
    client.get(f"/products/{product['id']}")  # now cached with available = 5
    add(client, customer, product["id"], 2)
    client.post("/orders", headers=customer)
    assert client.get(f"/products/{product['id']}").json()["available"] == 3
