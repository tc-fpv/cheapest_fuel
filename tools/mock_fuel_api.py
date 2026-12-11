"""Mock of the Fuel Finder API, for tests and the test server's --mock mode."""
from __future__ import annotations

import random

from aiohttp import web

BATCH = 500
CENTRE = (51.5, -0.12)  # synthetic stations are scattered around this point


def make_dataset(n: int = 1200, seed: int = 1):
    rng = random.Random(seed)
    stations, prices = [], []
    brands = ["Tesco", "Shell", "BP", "Asda", "Esso", "Morrisons"]
    for i in range(n):
        node = f"node{i:05d}"
        brand = rng.choice(brands)
        lat = CENTRE[0] + rng.uniform(-0.3, 0.3)
        lon = CENTRE[1] + rng.uniform(-0.45, 0.45)
        name = f"{brand} Town{i % 40}"
        stations.append({
            "node_id": node, "trading_name": name, "brand_name": brand,
            "permanent_closure": False,
            "location": {"postcode": f"AB{i % 90} {i % 9}XY", "latitude": lat, "longitude": lon},
            "fuel_types": ["E10"],
        })
        fps = [{"fuel_type": "E5", "price": round(rng.uniform(150, 170), 1),
                "price_last_updated": "2026-12-11T09:00:00.000Z"}]
        if rng.random() > 0.1:  # ~10% do not sell E10
            fps.append({"fuel_type": "E10", "price": round(rng.uniform(135, 155), 1),
                        "price_last_updated": "2026-12-11T09:00:00.000Z"})
        prices.append({"node_id": node, "trading_name": name, "fuel_prices": fps})
    return stations, prices


def make_app(stations, prices, client_id="id", client_secret="secret") -> web.Application:
    state = {"tokens": 0, "price_calls": 0, "fail": False}

    async def token(req):
        form = await req.post()
        if form.get("client_id") != client_id or form.get("client_secret") != client_secret:
            return web.json_response({"success": False, "message": "bad"}, status=401)
        state["tokens"] += 1
        return web.json_response({"success": True, "message": "ok", "data": {
            "access_token": f"tok{state['tokens']}", "token_type": "Bearer", "expires_in": 3600}})

    def paged(data, counter=None):
        async def handler(req):
            if not req.headers.get("Authorization", "").startswith("Bearer tok"):
                return web.json_response({"message": "unauthorised"}, status=401)
            if state["fail"]:
                return web.Response(status=503)
            try:
                b = int(req.query["batch-number"])
                assert b >= 1
            except Exception:
                return web.json_response({"success": False}, status=400)
            if counter:
                state[counter] += 1
            chunk = data[(b - 1) * BATCH: b * BATCH]
            if not chunk:
                return web.json_response({"success": False}, status=404)
            return web.json_response(chunk)
        return handler

    app = web.Application()
    app["state"] = state
    app["stations"], app["prices"] = stations, prices
    app.router.add_post("/api/v1/oauth/generate_access_token", token)
    app.router.add_get("/api/v1/pfs", lambda r: paged(r.app["stations"])(r))
    app.router.add_get("/api/v1/pfs/fuel-prices", lambda r: paged(r.app["prices"], "price_calls")(r))
    return app
