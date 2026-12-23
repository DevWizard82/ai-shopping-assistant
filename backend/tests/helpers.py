from httpx import AsyncClient

TEST_PASSWORD = "correct-horse-battery-staple"


async def register_user(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
    full_name: str | None = None,
    role: str = "user",
) -> dict:
    payload: dict[str, object] = {
        "email": email,
        "password": password,
        "full_name": full_name,
    }
    if role != "user":
        payload["role"] = role
    response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def login_user(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def register_and_login(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
    full_name: str | None = None,
    role: str = "user",
) -> tuple[dict, dict[str, str]]:
    user = await register_user(client, email, password, full_name, role=role)
    headers = await login_user(client, email, password)
    return user, headers


async def create_product(
    client: AsyncClient,
    name: str = "Test product",
    headers: dict[str, str] | None = None,
) -> dict:
    response = await client.post(
        "/api/v1/products/",
        json={"name": name},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
