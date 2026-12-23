import jwt
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.repositories import UserRepository
from tests.helpers import login_user, register_user


async def test_roles_in_me_and_jwt(
    client: AsyncClient,
    db_session: AsyncSession,
):
    shopper = await register_user(client, "shopper@example.com")
    await register_user(client, "boss@example.com")
    boss = await UserRepository(db_session).get_by_email("boss@example.com")
    assert boss is not None
    boss.role = "admin"
    await db_session.commit()

    assert shopper["role"] == "user"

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


async def test_catalogue_writes_require_curator_or_admin_role(
    client: AsyncClient,
    user_a,
    admin_headers,
    curator_headers,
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
    assert (
        await client.get("/api/v1/users/", headers=curator_headers)
    ).status_code == 403

    # Regular shopper reads still succeed
    assert (await client.get("/api/v1/products/", headers=user_headers)).status_code == 200
    assert (await client.get("/api/v1/retailers/", headers=user_headers)).status_code == 200
    assert (await client.get("/api/v1/listings/", headers=user_headers)).status_code == 200

    # Curator and Admin writes succeed across products, retailers, listings, price history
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
        headers=curator_headers,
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
