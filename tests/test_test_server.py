"""Drive the test server's HTTP API against the mock API."""
import test_server as ts  # tools/ is on sys.path via conftest
from aiohttp import ClientSession
from aiohttp.test_utils import TestClient, TestServer
from aiohttp import web
from cf.api import FuelFinderClient
from mock_fuel_api import CENTRE, make_app, make_dataset


async def test_ui_api_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "SELECTION_FILE", tmp_path / "sel.json")
    stations, prices = make_dataset(1200)
    mock = TestServer(make_app(stations, prices))
    await mock.start_server()
    async with ClientSession() as s:
        app = ts.App(FuelFinderClient(s, "id", "secret", base_url=str(mock.make_url("/api/v1"))),
                     CENTRE[0], CENTRE[1], "mock")
        web_app = web.Application()
        web_app.add_routes([web.get("/", app.index), web.get("/api/candidates", app.candidates),
                            web.post("/api/selection", app.selection), web.get("/api/state", app.state)])
        async with TestClient(TestServer(web_app)) as c:
            assert "Cheapest Fuel" in await (await c.get("/")).text()
            d = await (await c.get(f"/api/candidates?lat={CENTRE[0]}&lon={CENTRE[1]}")).json()
            assert 0 < len(d["candidates"]) and all(x["distance_miles"] <= 5 for x in d["candidates"])
            # no selection yet -> Error
            assert (await (await c.get("/api/state")).json())["state"] == "Error"
            ids = [x["id"] for x in d["candidates"][:3]]
            await c.post("/api/selection", json={"ids": ids})
            st = await (await c.get("/api/state")).json()
            assert isinstance(st["state"], float) and st["attributes"]["unit"] == "p/L"
            assert st["attributes"]["station"]
            mock.app["state"]["fail"] = True
            st = await (await c.get("/api/state")).json()
            assert st["state"] == "Error" and st["incomplete"] is True
    await mock.close()
