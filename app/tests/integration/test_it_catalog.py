# trace: FR-010, FR-011, FR-012, FR-021, SCR-001, SCR-002
"""Integration cases IT-013〜IT-017: catalog over real HTTP with
PostgreSQL (collation / LIKE escaping).

Expected values: FR-010〜FR-012 (6.5〜6.7), CMN-32/35/36/39, UC-003 ACs,
AC-UC-004-024.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    Http,
    api_login,
    make_user,
    visible_text,
)

pytestmark = pytest.mark.django_db(transaction=True)


# trace: FR-010
def test_it_013_category_tree_order(base, catalog):
    client = Http(base)
    response = client.get("/api/categories")
    assert response.status == 200 and response.json() == []
    # registered in an order different from the expected display order
    living = catalog.category("living", "リビング", display_order=2)
    kitchen = catalog.category("kitchen", "キッチン", display_order=1)
    cook = catalog.category("cook", "調理器具", parent=kitchen, display_order=2)
    table = catalog.category("table", "食器", parent=kitchen, display_order=1)
    mug_b = catalog.category("mug-b", "マグB", parent=table, display_order=1)
    mug_a = catalog.category("mug-a", "マグA", parent=table, display_order=1)
    towel = catalog.category("towel", "タオル", parent=living, display_order=0)
    body = client.get("/api/categories").json()
    assert isinstance(body, list)
    assert [row["category_id"] for row in body] == [
        kitchen.pk,
        table.pk,
        mug_a.pk,
        mug_b.pk,
        cook.pk,
        living.pk,
        towel.pk,
    ]
    by_id = {row["category_id"]: row for row in body}
    assert by_id[kitchen.pk]["parent_id"] is None and by_id[kitchen.pk]["depth"] == 1
    assert by_id[mug_a.pk]["parent_id"] == table.pk and by_id[mug_a.pk]["depth"] == 3


# trace: FR-011
def test_it_014_product_search_on_postgresql(base, catalog):
    root = catalog.category("root-a", "分類A")
    child = catalog.category("child-a1", "分類A1", parent=root)
    grand = catalog.category("grand-a1a", "分類A1a", parent=child)
    other = catalog.category("root-b", "分類B")
    at = lambda days: BASE_TIME - timedelta(days=days)  # noqa: E731
    p_old = catalog.product("Zebra mug", registered_at=at(5), categories=[grand])
    catalog.sku(p_old, price=1999, stock=5)
    p_new = catalog.product("apple 100%_off", registered_at=at(1), categories=[child])
    catalog.sku(p_new, price=800, stock=0)
    catalog.sku(p_new, price=500, stock=0)
    p_mid = catalog.product("Äpfel", registered_at=at(3), categories=[root, child])
    catalog.sku(p_mid, price=1000, stock=1)
    tie1 = catalog.product("banana", registered_at=at(2), categories=[child])
    catalog.sku(tie1, price=1000)
    tie2 = catalog.product("banana", registered_at=at(2), categories=[grand])
    catalog.sku(tie2, price=1000)
    p_cap = catalog.product("Banana", registered_at=at(4), categories=[root])
    catalog.sku(p_cap, price=3000)
    private = catalog.product("Zebra hidden", published=False, categories=[root])
    catalog.sku(private, price=10)
    catalog.product("Zebra no sku", categories=[root])
    p_b = catalog.product(
        "Bee", description="大容量の MUG です", registered_at=at(6), categories=[other]
    )
    catalog.sku(p_b, price=700)
    for n in range(22):
        filler = catalog.product(
            f"filler {n:02d}", registered_at=at(10) - timedelta(minutes=n), categories=[other]
        )
        catalog.sku(filler, price=100 + n)
    client = Http(base)

    def ids(**query):
        response = client.get("/api/products", query=query)
        assert response.status == 200, response
        return [row["product_id"] for row in response.json()["results"]]

    in_a = ids(category_id=root.pk)
    assert sorted(in_a) == sorted({p_old.pk, p_new.pk, p_mid.pk, tie1.pk, tie2.pk, p_cap.pk})
    assert len(in_a) == len(
        set(in_a)
    )  # no duplicate although p_mid belongs to two categories of the subtree
    assert sorted(ids(keyword="  MUG ")) == sorted([p_old.pk, p_b.pk])
    assert ids(keyword="mug", category_id=root.pk) == [p_old.pk]
    assert ids(keyword="100%_") == [p_new.pk]
    assert ids(keyword="%") == [p_new.pk] and ids(keyword="_") == [p_new.pk]
    assert ids(category_id=root.pk) == [
        p_new.pk,
        tie2.pk,
        tie1.pk,
        p_mid.pk,
        p_cap.pk,
        p_old.pk,
    ]  # newest
    assert ids(category_id=root.pk, sort="price_asc") == [
        p_new.pk,
        p_mid.pk,
        tie1.pk,
        tie2.pk,
        p_old.pk,
        p_cap.pk,
    ]
    assert ids(category_id=root.pk, sort="price_desc") == [
        p_cap.pk,
        p_old.pk,
        p_mid.pk,
        tie1.pk,
        tie2.pk,
        p_new.pk,
    ]
    assert ids(category_id=root.pk, sort="name") == [
        p_cap.pk,
        p_old.pk,
        p_new.pk,
        tie1.pk,
        tie2.pk,
        p_mid.pk,
    ]
    rows = {
        row["product_id"]: row
        for row in client.get("/api/products", query={"category_id": root.pk}).json()["results"]
    }
    assert rows[p_old.pk]["min_price"] == 1999 and rows[p_old.pk]["min_price_incl_tax"] == 2198
    assert rows[p_new.pk]["min_price"] == 500 and rows[p_new.pk]["min_price_incl_tax"] == 550
    assert rows[p_new.pk]["in_stock"] is False and rows[p_mid.pk]["in_stock"] is True
    first = client.get("/api/products").json()
    assert (first["page"], first["page_size"], first["total_count"], first["total_pages"]) == (
        1,
        20,
        29,
        2,
    )
    assert len(first["results"]) == 20
    second = client.get("/api/products", query={"page": 2}).json()
    assert len(second["results"]) == 9
    beyond = client.get("/api/products", query={"page": 3})
    assert (
        beyond.status == 200
        and beyond.json()["results"] == []
        and beyond.json()["total_count"] == 29
    )
    assert not ({private.pk} & set(ids(keyword="Zebra")))


# trace: FR-011
def test_it_015_product_search_validation(base, catalog):
    client = Http(base)
    response = client.get(
        "/api/products",
        query={"sort": "bad", "page": "0", "category_id": "999999", "keyword": "あ" * 51},
    )
    assert response.status == 400 and response.code == "VALIDATION_ERROR", response
    assert {d["field"] for d in response.json()["error"]["details"]} == {
        "sort",
        "page",
        "category_id",
        "keyword",
    }
    response = client.get("/api/products", query={"page": "abc", "category_id": "abc"})
    assert response.status == 400
    assert {d["field"] for d in response.json()["error"]["details"]} == {"page", "category_id"}
    assert client.get("/api/products", query={"keyword": "あ" * 50}).status == 200


# trace: FR-012
def test_it_016_product_detail_and_not_found(base, catalog):
    from catalog.models import Supplier

    secret = Supplier.objects.create(code="SUP-SECRET", name="秘密仕入先")
    category = catalog.category("cat-d", "詳細分類")
    product = catalog.product("詳細商品", description="説明文", categories=[category])
    catalog.sku(product, price=1999, stock=0, spec="青", code="SKU-B-2", supplier=secret)
    catalog.sku(product, price=1000, stock=3, spec="赤", code="SKU-A-1", supplier=secret)
    private = catalog.product("非公開", published=False)
    catalog.sku(private)
    empty = catalog.product("在庫単位なし")
    make_user("viewer.buyer@example.com")
    make_user("viewer.admin@example.com", role="admin", name="管理 一子")
    clients = [
        Http(base),
        api_login(base, "viewer.buyer@example.com"),
        api_login(base, "viewer.admin@example.com"),
    ]
    bodies = []
    for client in clients:
        response = client.get(f"/api/products/{product.pk}")
        assert response.status == 200, response
        bodies.append(response.json())
        assert (
            "秘密仕入先" not in response.text
            and "SUP-SECRET" not in response.text
            and "supplier" not in response.text
        )
    assert bodies[0] == bodies[1] == bodies[2]
    skus = bodies[0]["skus"]
    assert [s["sku"] for s in skus] == ["SKU-A-1", "SKU-B-2"]
    assert (
        skus[0]["price"],
        skus[0]["price_incl_tax"],
        skus[0]["stock_quantity"],
        skus[0]["in_stock"],
    ) == (1000, 1100, 3, True)
    assert (skus[1]["price"], skus[1]["price_incl_tax"], skus[1]["in_stock"]) == (
        1999,
        2198,
        False,
    )
    assert bodies[0]["categories"] == [{"category_id": category.pk, "name": "詳細分類"}]
    codes = set()
    for target in (private.pk, empty.pk, 999999, "abc"):
        response = Http(base).get(f"/api/products/{target}")
        assert response.status == 404, (target, response)
        codes.add((response.code, response.json()["error"]["message"]))
    assert len(codes) == 1  # not distinguishable (ERR-06)


# trace: SCR-001, SCR-002, FR-011, FR-012, FR-021
def test_it_017_product_screens_and_login_redirect(base, catalog):
    from cart.models import CartItem

    product = catalog.product("画面商品", registered_at=BASE_TIME)
    sku = catalog.sku(product, price=1000, stock=5)
    for n in range(20):
        catalog.sku(
            catalog.product(
                f"一覧商品{n:02d}", registered_at=BASE_TIME - timedelta(days=1, minutes=n)
            ),
            price=200,
        )
    make_user("screen.cart@example.com")
    make_user("screen.cart.admin@example.com", role="admin", name="管理 一子")
    visitor = Http(base)
    listing = visitor.get("/")
    assert listing.status == 200
    text = visible_text(listing.text)
    assert (
        "画面商品" in text and "1,100" in text and "1,000" in text
    )  # tax-included price with tax-excluded price
    assert "page=2" in listing.text
    page2 = visible_text(visitor.get("/?page=2").text)
    assert "一覧商品19" in page2 and "画面商品" not in page2
    detail_path = f"/products/{product.pk}"
    action = f"/products/{product.pk}/add-to-cart"
    response = visitor.submit(detail_path, action, {"sku_id": sku.pk, "quantity": "1"})
    assert response.status == 302 and response.location.startswith("/login"), response
    response = visitor.submit(
        response.location, "/login", {"email": "screen.cart@example.com", "password": PASSWORD}
    )
    assert response.status == 302 and response.location == detail_path, response
    assert not CartItem.objects.exists()
    admin = Http(base)
    admin.submit(
        "/login", "/login", {"email": "screen.cart.admin@example.com", "password": PASSWORD}
    )
    admin_detail = admin.get(detail_path)
    assert admin_detail.status == 200 and "画面商品" in admin_detail.text
    assert action not in admin_detail.text and "カートに入れる" not in visible_text(
        admin_detail.text
    )
    assert "カートに入れる" in visible_text(visitor.get(detail_path).text)
