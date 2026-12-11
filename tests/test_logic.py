from cf.logic import candidate_stations, compute_cheapest, haversine_miles


def st(i, lat, lon, **kw):
    return {"node_id": i, "trading_name": f"Stn {i}", "brand_name": "Shell",
            "location": {"latitude": str(lat), "longitude": str(lon), "postcode": "AA1 1AA"}, **kw}


def px(i, e10=None, e5=150.0, name=None):
    fps = [{"fuel_type": "E5", "price": e5, "price_last_updated": "t5"}]
    if e10 is not None:
        fps.append({"fuel_type": "E10", "price": e10, "price_last_updated": f"t{i}"})
    return {"node_id": i, "trading_name": name or f"Stn {i}", "fuel_prices": fps}


def test_haversine_known_distance():
    # London to Paris is ~213 miles
    assert 210 < haversine_miles(51.5074, -0.1278, 48.8566, 2.3522) < 216
    assert haversine_miles(51, 0, 51, 0) == 0


def test_candidates_radius_sorted_and_closed_excluded():
    stations = [
        st("far", 52.5, -0.12),
        st("mid", 51.55, -0.12),
        st("near", 51.51, -0.12),
        st("closed", 51.5, -0.12, permanent_closure=True),
        {"node_id": "noloc", "trading_name": "x", "location": {}},
    ]
    got = candidate_stations(stations, 51.5, -0.12, 5.0)
    assert [c["id"] for c in got] == ["near", "mid"]
    assert got[0]["distance_miles"] < got[1]["distance_miles"] < 5.0
    assert "AA1 1AA" in got[0]["label"]


def test_cheapest_picks_lowest_e10_ignoring_e5():
    r = compute_cheapest([px("a", 140.9, e5=100), px("b", 138.9), px("c", 145.0)], ["a", "b", "c"])
    assert r.ok and r.price == 138.9 and r.station == "Stn b"
    assert not r.incomplete and r.last_updated == "tb"


def test_missing_e10_flags_incomplete_but_still_answers():
    r = compute_cheapest([px("a", 140.9), px("b", None), px("c", 145.0)], ["a", "b", "c"])
    assert r.ok and r.price == 140.9 and r.incomplete and r.missing == ("Stn b",)


def test_station_absent_from_feed_counts_as_missing():
    r = compute_cheapest([px("a", 140.9)], ["a", "gone"])
    assert r.ok and r.incomplete and r.missing == ("gone",)


def test_no_e10_anywhere_is_error():
    r = compute_cheapest([px("a", None), px("b", None)], ["a", "b"])
    assert not r.ok and r.incomplete and r.reason == "no_e10_price" and r.price is None


def test_zero_or_bad_price_treated_as_missing():
    r = compute_cheapest([px("a", 0), px("b", 150.0)], ["a", "b"])
    assert r.price == 150.0 and r.incomplete


def test_tie_is_deterministic_first_listed():
    r = compute_cheapest([px("a", 140.0), px("b", 140.0)], ["b", "a"])
    assert r.station == "Stn b"


def test_cheapest_carries_coordinates():
    locs = {"a": (53.1, -3.1), "b": (53.8, -3.0)}
    r = compute_cheapest([px("a", 150.0), px("b", 140.0)], ["a", "b"], locations=locs)
    assert r.station_id == "b" and (r.latitude, r.longitude) == (53.8, -3.0)


def test_unknown_coordinates_are_none_not_error():
    r = compute_cheapest([px("a", 150.0)], ["a"], locations={})
    assert r.ok and r.latitude is None and r.longitude is None
