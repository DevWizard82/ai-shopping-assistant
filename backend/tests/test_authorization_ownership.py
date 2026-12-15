"""Ownership enforcement for user-owned resources.

The cross-user cases live in ``test_authorization.py``. This module covers the
other half of each contract: owners can read, update and delete their own
resources, and unauthenticated requests are rejected for every HTTP method, not
only ``GET``.
"""

from uuid import uuid4

import pytest
from httpx import AsyncClient

SESSION_PATH = "/api/v1/shopping-sessions/"


async def _create_session(
    client: AsyncClient,
    headers: dict[str, str],
    query: str = "running shoes",
) -> dict:
    response = await client.post(
        SESSION_PATH,
        json={"query": query},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", SESSION_PATH, {"query": "unauthenticated"}),
        ("PATCH", f"{SESSION_PATH}{uuid4()}/status?new_status=completed", None),
        ("DELETE", f"{SESSION_PATH}{uuid4()}", None),
        ("POST", "/api/v1/wishlist/", {"product_id": str(uuid4())}),
        ("DELETE", f"/api/v1/wishlist/{uuid4()}", None),
        ("POST", "/api/v1/shipping-profiles/", {"city": "Casablanca"}),
        ("PATCH", f"/api/v1/shipping-profiles/{uuid4()}", {"city": "Rabat"}),
        ("PATCH", f"/api/v1/shipping-profiles/{uuid4()}/default", None),
        ("DELETE", f"/api/v1/shipping-profiles/{uuid4()}", None),
        ("POST", "/api/v1/search-results/", {"session_id": str(uuid4()), "rank": 1}),
        ("DELETE", f"/api/v1/search-results/{uuid4()}", None),
        (
            "POST",
            "/api/v1/agent-runs/",
            {"session_id": str(uuid4()), "agent_name": "test-agent"},
        ),
        ("PATCH", f"/api/v1/agent-runs/{uuid4()}/execution", {"status": "completed"}),
        ("DELETE", f"/api/v1/agent-runs/{uuid4()}", None),
        ("PATCH", f"/api/v1/users/{uuid4()}", {"full_name": "Anonymous"}),
        ("DELETE", f"/api/v1/users/{uuid4()}", None),
    ],
)
async def test_every_user_owned_endpoint_requires_authentication(
    client: AsyncClient,
    method: str,
    path: str,
    body: dict | None,
):
    response = await client.request(method, path, json=body)

    assert response.status_code == 401, response.text
    assert response.headers["www-authenticate"] == "Bearer"


async def test_shopping_session_owner_can_read_update_and_delete(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a
    session = await _create_session(client, headers)

    updated = await client.patch(
        f"{SESSION_PATH}{session['id']}/status",
        params={"new_status": "completed"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"

    fetched = await client.get(f"{SESSION_PATH}{session['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "completed"

    deleted = await client.delete(f"{SESSION_PATH}{session['id']}", headers=headers)
    assert deleted.status_code == 204

    assert (
        await client.get(f"{SESSION_PATH}{session['id']}", headers=headers)
    ).status_code == 404


async def test_shopping_session_list_is_paginated(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a
    for index in range(3):
        await _create_session(client, headers, query=f"query {index}")

    first_page = await client.get(SESSION_PATH, params={"limit": 2}, headers=headers)
    second_page = await client.get(
        SESSION_PATH,
        params={"skip": 2, "limit": 2},
        headers=headers,
    )

    assert first_page.status_code == 200
    assert len(first_page.json()) == 2
    assert len(second_page.json()) == 1
    assert {item["id"] for item in first_page.json()}.isdisjoint(
        {item["id"] for item in second_page.json()}
    )


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"skip": -1}],
)
async def test_shopping_session_list_rejects_invalid_pagination(
    client: AsyncClient,
    user_a,
    params: dict,
):
    _, headers = user_a

    response = await client.get(SESSION_PATH, params=params, headers=headers)

    assert response.status_code == 422


async def test_missing_shopping_session_returns_404(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a

    response = await client.get(f"{SESSION_PATH}{uuid4()}", headers=headers)

    assert response.status_code == 404


async def test_wishlist_owner_lifecycle(
    client: AsyncClient,
    user_a,
    product,
):
    _, headers = user_a

    created = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": product["id"]},
        headers=headers,
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    listed = await client.get("/api/v1/wishlist/", headers=headers)
    assert [item["id"] for item in listed.json()] == [item_id]

    duplicate = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": product["id"]},
        headers=headers,
    )
    assert duplicate.status_code == 409

    assert (
        await client.delete(f"/api/v1/wishlist/{item_id}", headers=headers)
    ).status_code == 204
    assert (await client.get("/api/v1/wishlist/", headers=headers)).json() == []


async def test_wishlist_rejects_unknown_product(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a

    response = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": str(uuid4())},
        headers=headers,
    )

    assert response.status_code == 404


async def test_shipping_profile_owner_lifecycle(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a

    first = await client.post(
        "/api/v1/shipping-profiles/",
        json={"city": "Casablanca", "is_default": True},
        headers=headers,
    )
    assert first.status_code == 201
    first_id = first.json()["id"]

    second = await client.post(
        "/api/v1/shipping-profiles/",
        json={"city": "Rabat", "is_default": True},
        headers=headers,
    )
    assert second.status_code == 201
    second_id = second.json()["id"]

    profiles = await client.get("/api/v1/shipping-profiles/", headers=headers)
    defaults = {
        item["id"]: item["is_default"] for item in profiles.json()
    }
    assert defaults == {first_id: False, second_id: True}

    default = await client.get("/api/v1/shipping-profiles/default", headers=headers)
    assert default.json()["id"] == second_id

    updated = await client.patch(
        f"/api/v1/shipping-profiles/{first_id}",
        json={"city": "Marrakech"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Marrakech"

    promoted = await client.patch(
        f"/api/v1/shipping-profiles/{first_id}/default",
        headers=headers,
    )
    assert promoted.status_code == 200
    assert promoted.json()["is_default"] is True

    assert (
        await client.delete(
            f"/api/v1/shipping-profiles/{second_id}",
            headers=headers,
        )
    ).status_code == 204


async def test_default_shipping_profile_returns_404_when_absent(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a

    response = await client.get("/api/v1/shipping-profiles/default", headers=headers)

    assert response.status_code == 404


async def test_search_result_owner_lifecycle(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a
    session = await _create_session(client, headers)

    created = await client.post(
        "/api/v1/search-results/",
        json={"session_id": session["id"], "rank": 1},
        headers=headers,
    )
    assert created.status_code == 201
    result_id = created.json()["id"]

    listed = await client.get(
        f"/api/v1/search-results/session/{session['id']}",
        headers=headers,
    )
    assert [item["id"] for item in listed.json()] == [result_id]

    assert (
        await client.get(f"/api/v1/search-results/{result_id}", headers=headers)
    ).status_code == 200

    assert (
        await client.delete(f"/api/v1/search-results/{result_id}", headers=headers)
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/search-results/{result_id}", headers=headers)
    ).status_code == 404


async def test_search_result_requires_an_owned_session(
    client: AsyncClient,
    user_a,
    user_b,
):
    _, a_headers = user_a
    _, b_headers = user_b
    a_session = await _create_session(client, a_headers)

    unknown_session = await client.post(
        "/api/v1/search-results/",
        json={"session_id": str(uuid4()), "rank": 1},
        headers=a_headers,
    )
    foreign_session = await client.post(
        "/api/v1/search-results/",
        json={"session_id": a_session["id"], "rank": 1},
        headers=b_headers,
    )

    assert unknown_session.status_code == 404
    assert foreign_session.status_code == 404


async def test_agent_run_owner_lifecycle(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a
    session = await _create_session(client, headers)

    created = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session["id"], "agent_name": "test-agent"},
        headers=headers,
    )
    assert created.status_code == 201
    run_id = created.json()["id"]

    listed = await client.get(
        f"/api/v1/agent-runs/session/{session['id']}",
        headers=headers,
    )
    assert [item["id"] for item in listed.json()] == [run_id]

    updated = await client.patch(
        f"/api/v1/agent-runs/{run_id}/execution",
        json={"status": "completed"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"

    assert (
        await client.delete(f"/api/v1/agent-runs/{run_id}", headers=headers)
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/agent-runs/{run_id}", headers=headers)
    ).status_code == 404


async def test_agent_run_requires_an_existing_owned_session(
    client: AsyncClient,
    user_a,
):
    _, headers = user_a

    unknown_session = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": str(uuid4()), "agent_name": "test-agent"},
        headers=headers,
    )

    assert unknown_session.status_code == 404


async def test_user_can_update_their_own_account(
    client: AsyncClient,
    user_a,
):
    user, headers = user_a

    updated = await client.patch(
        f"/api/v1/users/{user['id']}",
        json={"full_name": "Updated Name"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Updated Name"

    fetched = await client.get(f"/api/v1/users/{user['id']}", headers=headers)
    assert fetched.json()["full_name"] == "Updated Name"
