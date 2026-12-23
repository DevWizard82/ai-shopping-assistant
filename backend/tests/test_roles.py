import jwt
from httpx import AsyncClient

from app.core.config import settings
from tests.helpers import TEST_PASSWORD, login_user, register_user


async def test_roles_in_registration_me_and_jwt(client: AsyncClient):
    shopper = await register_user(client, "shopper@example.com", role="user")
    admin = await register_user(client, "boss@example.com", role="admin")

    assert shopper["role"] == "user"
    assert admin["role"] == "admin"

    shopper_headers = await login_user(client, "shopper@example.com")
    admin_headers = await login_user(client, "boss@example.com")

    shopper_token = shopper_headers["Authorization"].split(" ", 1)[1]
    admin_token = admin_headers["Authorization"].split(" ", 1)[1]

    assert (
        jwt.decode(
            shopper_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )["role"]
        == "user"
    )
    assert (
        jwt.decode(
            admin_token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )["role"]
        == "admin"
    )

    me_shopper = await client.get("/api/v1/auth/me", headers=shopper_headers)
    me_admin = await client.get("/api/v1/auth/me", headers=admin_headers)
    assert me_shopper.status_code == 200
    assert me_shopper.json()["role"] == "user"
    assert me_admin.status_code == 200
    assert me_admin.json()["role"] == "admin"


async def test_catalogue_writes_require_admin_role(
    client: AsyncClient,
    user_a,
    admin_headers,
    product,
):
    _, user_headers = user_a

    # Unauthenticated write -> 401
    assert (
        await client.post("/api/v1/products/", json={"name": "Anon"})
    ).status_code == 401
    assert (
        await client.post("/api/v1/retailers/", json={"name": "Anon Shop"})
    ).status_code == 401

    # Regular shopper write -> 403
    assert (
        await client.post(
            "/api/v1/products/", json={"name": "Shopper"}, headers=user_headers
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/products/{product['id']}",
            json={"name": "Hacked"},
            headers=user_headers,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/products/{product['id']}", headers=user_headers
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/retailers/", json={"name": "Shopper Shop"}, headers=user_headers
        )
    ).status_code == 403
    assert (
        await client.get("/api/v1/users/", headers=user_headers)
    ).status_code == 403

    # Regular shopper reads still succeed
    assert (await client.get("/api/v1/products/", headers=user_headers)).status_code == 200
    assert (await client.get("/api/v1/retailers/", headers=user_headers)).status_code == 200
    assert (await client.get("/api/v1/listings/", headers=user_headers)).status_code == 200

    # Admin write succeeds across products, retailers, listings, price history, and users list
    retailer = await client.post(
        "/api/v1/retailers/", json={"name": "Admin Shop"}, headers=admin_headers
    )
    assert retailer.status_code == 201

    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Admin Offer",
            "url": "https://admin.example/offer",
            "price": "199.00",
        },
        headers=admin_headers,
    )
    assert listing.status_code == 201
    listing_id = listing.json()["id"]

    # Shopper cannot record price history
    assert (
        await client.post(
            "/api/v1/price-history/",
            json={"listing_id": listing_id, "price": "189.00", "currency": "MAD"},
            headers=user_headers,
        )
    ).status_code == 403

    # Admin can record and delete price history
    ph = await client.post(
        "/api/v1/price-history/",
        json={"listing_id": listing_id, "price": "189.00", "currency": "MAD"},
        headers=admin_headers,
    )
    assert ph.status_code == 201
    assert (
        await client.delete(
            f"/api/v1/price-history/{ph.json()['id']}", headers=admin_headers
        )
    ).status_code == 204

    # Admin can list users
    users_res = await client.get("/api/v1/users/", headers=admin_headers)
    assert users_res.status_code == 200
    assert len(users_res.json()) >= 2


async def test_admin_registration_blocked_in_production(
    client: AsyncClient,
    monkeypatch,
):
    monkeypatch.setattr(settings, "environment", "production")
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "prod-admin@example.com",
            "password": TEST_PASSWORD,
            "role": "admin",
        },
    )
    assert res.status_code == 403
