"""Test server with a simple UI showing what the integration's entities would show.

  python tools/test_server.py           # live Fuel Finder API, credentials from .env
  python tools/test_server.py --mock    # built-in fake API, no credentials needed
Then open http://127.0.0.1:8099
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import types
from pathlib import Path

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
pkg = types.ModuleType("cf")
pkg.__path__ = [str(ROOT / "custom_components" / "cheapest_fuel")]
sys.modules["cf"] = pkg

from cf.api import FuelFinderClient, FuelFinderError  # noqa: E402
from cf.const import PRICE_UNIT, SEARCH_RADIUS_MILES, STATE_ERROR, FUEL_TYPE, API_BASE  # noqa: E402
from cf.logic import candidate_stations  # noqa: E402
from cf.service import async_refresh  # noqa: E402

SELECTION_FILE = ROOT / "tools" / "selection.json"
STATION_CACHE_SECONDS = 3600


def read_env() -> dict[str, str]:
    env = {}
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env


PAGE = """<!doctype html><meta charset=utf-8><title>Cheapest Fuel - test server</title>
<style>
body{font:15px system-ui;margin:2rem auto;max-width:760px;color:#222}
h1{font-size:1.3rem} .card{border:1px solid #ccc;border-radius:8px;padding:1rem;margin:1rem 0}
.row{display:flex;justify-content:space-between;padding:.25rem 0}.big{font-size:2rem;font-weight:600}
.bad{color:#b00020}.ok{color:#0a7d2c} label{display:block;padding:.15rem 0}
input[type=number]{width:7rem} button{padding:.4rem 1rem;margin-right:.5rem} small{color:#666}
pre{background:#f5f5f5;padding:.6rem;border-radius:6px;overflow:auto}
</style>
<h1>Cheapest Fuel - test server <small id=mode></small></h1>
<div class=card><b>Home location</b> (Home Assistant would use your configured home)<br>
lat <input id=lat type=number step=any> lon <input id=lon type=number step=any>
<button onclick=loadCands()>Find stations within 5 miles</button><small id=cmsg></small></div>
<div class=card><b>Choose stations to compare</b><div id=cands><small>Press the button above.</small></div>
<button onclick=save()>Save selection and refresh</button></div>
<div class=card><b>Entities</b>
<div class=row><span>sensor.cheapest_fuel_cheapest_e10_price</span><span class=big id=state>-</span></div>
<div class=row><span>binary_sensor.cheapest_fuel_incomplete_data_warning</span><span id=warn>-</span></div>
<pre id=attrs></pre><button onclick=refresh()>Refresh now</button><small id=ts></small></div>
<script>
const $=id=>document.getElementById(id);
async function j(u,o){const r=await fetch(u,o);return r.json()}
async function loadCands(){$('cmsg').textContent=' loading (first call fetches all UK stations)...';
 const d=await j(`/api/candidates?lat=${$('lat').value}&lon=${$('lon').value}`);
 if(d.error){$('cmsg').textContent=' '+d.error;return}
 $('cmsg').textContent=` ${d.candidates.length} stations`;
 $('cands').innerHTML=d.candidates.map(c=>`<label><input type=checkbox value="${c.id}" ${d.selected.includes(c.id)?'checked':''}> ${c.label} <small>${c.distance_miles} mi</small></label>`).join('')}
async function save(){const ids=[...document.querySelectorAll('#cands input:checked')].map(i=>i.value);
 await j('/api/selection',{method:'POST',body:JSON.stringify({ids})});refresh()}
async function refresh(){$('state').textContent='...';const d=await j('/api/state');
 $('state').textContent=d.state;$('state').className='big '+(d.state==='Error'?'bad':'');
 $('warn').textContent=d.incomplete?'ON (problem)':'off';$('warn').className=d.incomplete?'bad':'ok';
 $('attrs').textContent=JSON.stringify({sensor_attributes:d.attributes,warning_attributes:d.warning_attributes},null,2);
 $('ts').textContent=' updated '+new Date().toLocaleTimeString()}
(async()=>{const c=await j('/api/config');$('lat').value=c.lat;$('lon').value=c.lon;$('mode').textContent='('+c.mode+')';
 if(c.selected.length)refresh()})();
</script>"""


class App:
    def __init__(self, client: FuelFinderClient, lat: float, lon: float, mode: str):
        self.client, self.lat, self.lon, self.mode = client, lat, lon, mode
        self._stations: list | None = None
        self._stations_at = 0.0
        self.locations: dict = {}
        self.selected: list[str] = (
            json.loads(SELECTION_FILE.read_text()) if SELECTION_FILE.exists() else []
        )

    async def stations(self):
        if self._stations is None or time.time() - self._stations_at > STATION_CACHE_SECONDS:
            self._stations = await self.client.async_get_stations()
            self._stations_at = time.time()
        return self._stations

    async def index(self, _):
        return web.Response(text=PAGE, content_type="text/html")

    async def config(self, _):
        return web.json_response(
            {"lat": self.lat, "lon": self.lon, "mode": self.mode, "selected": self.selected}
        )

    async def candidates(self, req):
        try:
            lat, lon = float(req.query["lat"]), float(req.query["lon"])
            self.lat, self.lon = lat, lon
            cands = candidate_stations(await self.stations(), lat, lon, SEARCH_RADIUS_MILES)
        except FuelFinderError as err:
            return web.json_response({"error": f"Fuel Finder error: {err}"})
        except (KeyError, ValueError):
            return web.json_response({"error": "lat and lon must be numbers"})
        return web.json_response({"candidates": cands, "selected": self.selected})

    async def selection(self, req):
        ids = (await req.json()).get("ids", [])
        self.selected = [str(i) for i in ids]
        SELECTION_FILE.write_text(json.dumps(self.selected))
        return web.json_response({"ok": True})

    async def state(self, _):
        if not self.selected:
            res_state, attrs, warn, missing = "Error", {"error_reason": "no stations selected"}, True, []
        else:
            res = await async_refresh(self.client, self.selected, self.locations)
            if res.ok:
                res_state = res.price
                attrs = {"unit": PRICE_UNIT, "fuel_type": FUEL_TYPE, "station": res.station,
                         "price_last_updated": res.last_updated,
                         "latitude": res.latitude, "longitude": res.longitude}
            else:
                res_state = STATE_ERROR
                attrs = {"unit": PRICE_UNIT, "fuel_type": FUEL_TYPE, "error_reason": res.reason}
            warn, missing = res.incomplete, list(res.missing)
        return web.json_response({"state": res_state, "attributes": attrs, "incomplete": warn,
                                  "warning_attributes": {"missing_stations": missing}})


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    args = ap.parse_args()

    mock_srv = None
    async with ClientSession() as session:
        if args.mock:
            from mock_fuel_api import CENTRE, make_app, make_dataset
            st, pr = make_dataset(1200)
            mock_srv = TestServer(make_app(st, pr))
            await mock_srv.start_server()
            client = FuelFinderClient(session, "id", "secret", base_url=str(mock_srv.make_url("/api/v1")))
            lat, lon, mode = (args.lat or CENTRE[0]), (args.lon or CENTRE[1]), "mock API"
        else:
            env = read_env()
            if "client_id" not in env or "client_api_key" not in env:
                sys.exit("client_id / client_api_key missing from .env (or use --mock)")
            client = FuelFinderClient(session, env["client_id"], env["client_api_key"], base_url=API_BASE)
            lat, lon, mode = (args.lat or 51.5074), (args.lon or -0.1278), "live API"
        app = App(client, lat, lon, mode)
        web_app = web.Application()
        web_app.add_routes([
            web.get("/", app.index), web.get("/api/config", app.config),
            web.get("/api/candidates", app.candidates), web.post("/api/selection", app.selection),
            web.get("/api/state", app.state)])
        runner = web.AppRunner(web_app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", args.port).start()
        print(f"Test server ({mode}) on http://127.0.0.1:{args.port}  - Ctrl+C to stop")
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()
            if mock_srv:
                await mock_srv.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
