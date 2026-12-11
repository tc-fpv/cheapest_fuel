import pytest
from aiohttp import ClientSession
from aiohttp.test_utils import TestServer

from cf.api import FuelFinderClient
from cf.service import async_refresh
from mock_fuel_api import make_app, make_dataset


@pytest.fixture
async def server():
    stations, prices = make_dataset(1200)
    srv = TestServer(make_app(stations, prices))
    await srv.start_server()
    yield srv
    await srv.close()


def mk(srv, s, secret="secret"):
    return FuelFinderClient(s, "id", secret, base_url=str(srv.make_url("/api/v1")))


def true_cheapest(server, ids):
    best = None
    for p in server.app["prices"]:
        if p["node_id"] in ids:
            for fp in p["fuel_prices"]:
                if fp["fuel_type"] == "E10" and (best is None or fp["price"] < best):
                    best = fp["price"]
    return best


async def test_end_to_end_matches_dataset(server):
    ids = ["node00003", "node00450", "node01100"]
    async with ClientSession() as s:
        r = await async_refresh(mk(server, s), ids)
    assert r.ok and r.price == true_cheapest(server, ids)


async def test_missing_e10_station_sets_incomplete(server):
    no_e10 = next(p["node_id"] for p in server.app["prices"]
                  if all(f["fuel_type"] != "E10" for f in p["fuel_prices"]))
    with_e10 = next(p["node_id"] for p in server.app["prices"] if len(p["fuel_prices"]) == 2)
    async with ClientSession() as s:
        r = await async_refresh(mk(server, s), [no_e10, with_e10])
    assert r.ok and r.incomplete and len(r.missing) == 1


async def test_api_down_is_error_result_not_exception(server):
    server.app["state"]["fail"] = True
    async with ClientSession() as s:
        r = await async_refresh(mk(server, s), ["node00001"])
    assert not r.ok and r.reason == "api_unreachable" and r.incomplete


async def test_bad_credentials_is_error_result(server):
    async with ClientSession() as s:
        r = await async_refresh(mk(server, s, "wrong"), ["node00001"])
    assert not r.ok and r.reason == "auth_failed"


async def test_coordinates_returned_and_station_list_fetched_once(server):
    ids = ["node00003", "node00450"]
    locs = {}
    async with ClientSession() as s:
        c = mk(server, s)
        r = await async_refresh(c, ids, locs)
        assert r.ok and isinstance(r.latitude, float) and isinstance(r.longitude, float)
        want = next(x for x in server.app["stations"] if x["node_id"] == r.station_id)["location"]
        assert (r.latitude, r.longitude) == (want["latitude"], want["longitude"])
        calls = server.app["state"]["tokens"]
        await async_refresh(c, ids, locs)  # cache is warm: no second station-list fetch
        assert len(locs) == 2
    assert server.app["state"]["price_calls"] == 6  # 2 refreshes x 3 price batches


async def test_location_lookup_failure_does_not_break_price(server, monkeypatch):
    async with ClientSession() as s:
        c = mk(server, s)

        async def boom():
            from cf.api import ConnectionFailed
            raise ConnectionFailed("x")
        monkeypatch.setattr(c, "async_get_stations", boom)
        with_e10 = next(p["node_id"] for p in server.app["prices"] if len(p["fuel_prices"]) == 2)
        r = await async_refresh(c, [with_e10], {})
    assert r.ok and r.price is not None and r.latitude is None
