# Cheapest Fuel

Home Assistant custom integration (HACS) that shows the cheapest **E10** price across stations you choose, using the UK government Fuel Finder API.

## Entities
- `sensor.cheapest_fuel_cheapest_e10_price` - state is the price in pence per litre (number) or `Error`. Attributes: `station`, `unit` (p/L), `fuel_type`, `price_last_updated`, `error_reason`.
- `binary_sensor.cheapest_fuel_incomplete_data_warning` - on when any chosen station has no E10 price, or the sensor is in `Error`. Attribute: `missing_stations`.

## Setup
Add the integration, enter your Fuel Finder client ID and secret, then tick your stations from those within 5 miles of your Home Assistant home location. Change them later via the integration's options. Prices refresh every 90 minutes. Only one instance is allowed.

## Development
```
py -3.12 -m venv .venv && .venv\Scripts\pip install aiohttp pytest pytest-asyncio
.venv\Scripts\python -m pytest
.venv\Scripts\python tools\test_server.py --lat <lat> --lon <lon>   # live API, credentials from .env
.venv\Scripts\python tools\test_server.py --mock                    # fake API
```
`.env` needs `client_id` and `client_api_key` (the client secret). It is gitignored. Test server: http://127.0.0.1:8099
