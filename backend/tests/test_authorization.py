from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from app.core.security import create_access_token


async def _create_session(
    client: AsyncClient,
    headers: dict[str, str],
    query: str = "running shoes",
) -> dict:
    response = await client.post(
        "/api/v1/shopping-sessions/",
        json={"query": query},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/shopping-sessions/",
        "/api/v1/wishlist/",
        "/api/v1/shipping-profiles/",
        f"/api/v1/search-results/{uuid4()}",
        f"/api/v1/agent-runs/{uuid4()}",
        f"/api/v1/users/{uuid4()}",
    ],
)
async def test_protected_routes_require_authentication(
    client: AsyncClient,
    path: str,
):
    response = await client.get(path)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_invalid_token_is_rejected(client: AsyncClient):
    response = await client.get(
        "/api/v1/shopping-sessions/",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert response.status_code == 401


async def test_expired_token_is_rejected(
    client: AsyncClient,
    user_a,
):
    user, _ = user_a
    token = create_access_token(
        UUID(user["id"]),
        expires_delta=timedelta(seconds=-1),
    )

    response = await client.get(
        "/api/v1/shopping-sessions/",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


async def test_user_cannot_access_another_users_shopping_sessions(
    client: AsyncClient,
    user_a,
    user_b,
):
    _, a_headers = user_a
    _, b_headers = user_b
    session = await _create_session(client, a_headers)
    session_id = session["id"]

    assert (
        await client.get(
            f"/api/v1/shopping-sessions/{session_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/shopping-sessions/{session_id}/status",
            params={"new_status": "completed"},
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/shopping-sessions/{session_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.get("/api/v1/shopping-sessions/", headers=b_headers)
    ).json() == []

    assert (
        await client.get(
            f"/api/v1/shopping-sessions/{session_id}",
            headers=a_headers,
        )
    ).status_code == 200


async def test_client_supplied_user_id_is_ignored(
    client: AsyncClient,
    user_a,
    user_b,
):
    user, _ = user_a
    other_user, b_headers = user_b

    created = await client.post(
        "/api/v1/shopping-sessions/",
        params={"user_id": user["id"]},
        json={"query": "spoofed owner"},
        headers=b_headers,
    )

    assert created.status_code == 201
    assert created.json()["user_id"] == other_user["id"]

    listed = await client.get(
        "/api/v1/shopping-sessions/",
        params={"user_id": user["id"]},
        headers=b_headers,
    )

    assert [item["id"] for item in listed.json()] == [created.json()["id"]]


async def test_user_cannot_access_another_users_wishlist(
    client: AsyncClient,
    user_a,
    user_b,
    product,
):
    _, a_headers = user_a
    _, b_headers = user_b

    created = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": product["id"]},
        headers=a_headers,
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    assert (await client.get("/api/v1/wishlist/", headers=b_headers)).json() == []
    assert (
        await client.delete(
            f"/api/v1/wishlist/{item_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/wishlist/{item_id}",
            headers=a_headers,
        )
    ).status_code == 204


async def test_user_cannot_access_another_users_shipping_profiles(
    client: AsyncClient,
    user_a,
    user_b,
):
    _, a_headers = user_a
    _, b_headers = user_b

    created = await client.post(
        "/api/v1/shipping-profiles/",
        json={"city": "Casablanca"},
        headers=a_headers,
    )
    assert created.status_code == 201
    profile_id = created.json()["id"]

    assert (
        await client.get("/api/v1/shipping-profiles/", headers=b_headers)
    ).json() == []
    assert (
        await client.patch(
            f"/api/v1/shipping-profiles/{profile_id}",
            json={"city": "Rabat"},
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/shipping-profiles/{profile_id}/default",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/shipping-profiles/{profile_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.get("/api/v1/shipping-profiles/default", headers=b_headers)
    ).status_code == 404


async def test_user_cannot_access_another_users_search_results(
    client: AsyncClient,
    user_a,
    user_b,
):
    _, a_headers = user_a
    _, b_headers = user_b
    session = await _create_session(client, a_headers)
    session_id = session["id"]

    created = await client.post(
        "/api/v1/search-results/",
        json={"session_id": session_id, "rank": 1},
        headers=a_headers,
    )
    assert created.status_code == 201
    result_id = created.json()["id"]

    assert (
        await client.get(
            f"/api/v1/search-results/{result_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/search-results/{result_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/search-results/session/{session_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/search-results/",
            json={"session_id": session_id, "rank": 2},
            headers=b_headers,
        )
    ).status_code == 404

    assert (
        await client.get(
            f"/api/v1/search-results/{result_id}",
            headers=a_headers,
        )
    ).status_code == 200


async def test_user_cannot_access_another_users_agent_runs(
    client: AsyncClient,
    user_a,
    user_b,
):
    _, a_headers = user_a
    _, b_headers = user_b
    session = await _create_session(client, a_headers)
    session_id = session["id"]

    created = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session_id, "agent_name": "test-agent"},
        headers=a_headers,
    )
    assert created.status_code == 201
    run_id = created.json()["id"]

    assert (
        await client.get(f"/api/v1/agent-runs/{run_id}", headers=b_headers)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/agent-runs/{run_id}/execution",
            json={"status": "completed"},
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/agent-runs/{run_id}", headers=b_headers)
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/agent-runs/session/{session_id}",
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/agent-runs/",
            json={"session_id": session_id, "agent_name": "test-agent"},
            headers=b_headers,
        )
    ).status_code == 404

    assert (
        await client.get(f"/api/v1/agent-runs/{run_id}", headers=a_headers)
    ).status_code == 200


async def test_agent_run_requires_a_session(
    client: AsyncClient,
    user_a,
):
    _, a_headers = user_a

    response = await client.post(
        "/api/v1/agent-runs/",
        json={"agent_name": "test-agent"},
        headers=a_headers,
    )

    assert response.status_code == 422


async def test_user_cannot_access_another_users_account(
    client: AsyncClient,
    user_a,
    user_b,
):
    user, _ = user_a
    other_user, b_headers = user_b

    assert (
        await client.get(f"/api/v1/users/{user['id']}", headers=b_headers)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/users/{user['id']}",
            json={"full_name": "Hijacked"},
            headers=b_headers,
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/users/{user['id']}", headers=b_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/users/{other_user['id']}", headers=b_headers)
    ).status_code == 200


async def test_token_of_deleted_user_is_rejected(
    client: AsyncClient,
    user_a,
):
    user, headers = user_a

    deleted = await client.delete(f"/api/v1/users/{user['id']}", headers=headers)
    assert deleted.status_code == 204

    response = await client.get("/api/v1/shopping-sessions/", headers=headers)
    assert response.status_code == 401
