import pytest
from aiohttp import ClientSession
from aiohttp.test_utils import TestServer

from cf.api import AuthError, ConnectionFailed, FuelFinderClient
from mock_fuel_api import make_app, make_dataset


@pytest.fixture
async def server():
    stations, prices = make_dataset(1200)
    srv = TestServer(make_app(stations, prices))
    await srv.start_server()
    yield srv
    await srv.close()


def client(srv, session, secret="secret"):
    return FuelFinderClient(session, "id", secret, base_url=str(srv.make_url("/api/v1")))


async def test_fetches_all_batches(server):
    async with ClientSession() as s:
        c = client(server, s)
        assert len(await c.async_get_stations()) == 1200
        assert len(await c.async_get_prices()) == 1200
    assert server.app["state"]["price_calls"] == 3  # 500 + 500 + 200


async def test_token_reused_across_batches(server):
    async with ClientSession() as s:
        c = client(server, s)
        await c.async_get_prices()
        await c.async_get_prices()
    assert server.app["state"]["tokens"] == 1


async def test_exact_multiple_of_batch_size_stops_on_404():
    stations, prices = make_dataset(1000)
    srv = TestServer(make_app(stations, prices))
    await srv.start_server()
    try:
        async with ClientSession() as s:
            assert len(await client(srv, s).async_get_prices()) == 1000
    finally:
        await srv.close()


async def test_bad_credentials(server):
    async with ClientSession() as s:
        with pytest.raises(AuthError):
            await client(server, s, secret="wrong").async_validate()


async def test_server_error_is_connection_failed(server):
    server.app["state"]["fail"] = True
    async with ClientSession() as s:
        with pytest.raises(ConnectionFailed):
            await client(server, s).async_get_prices()


async def test_unreachable_host():
    async with ClientSession() as s:
        c = FuelFinderClient(s, "id", "secret", base_url="http://127.0.0.1:9/api/v1")
        with pytest.raises(ConnectionFailed):
            await c.async_validate()
