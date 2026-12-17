from httpx import ASGITransport, AsyncClient

from backend.app.main import create_app


async def test_liveness_and_schema() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as http:
        res = await http.get("/health")
        assert res.json() == {"status": "ok"}
        assert res.headers["X-Request-ID"]
        spec = (await http.get("/openapi.json")).json()
        assert "/ready" in spec["paths"]
        assert "/version" in spec["paths"]
