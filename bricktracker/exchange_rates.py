import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from flask import current_app
import requests

logger = logging.getLogger(__name__)


def _cache_path() -> Path:
    return Path(current_app.config['EXCHANGE_RATES_PATH'])


# Fetch and cache live exchange rates (base currency + one rate per other
# currency), mirroring theme_list.py's fetch-and-cache-to-disk pattern.
# Raises on failure - callers decide how to report it, matching
# BrickThemeList.update()'s own convention.
def refresh() -> None:
    url = current_app.config['EXCHANGE_RATES_FILE_URL']

    response = requests.get(url, timeout=10)
    response.raise_for_status()
    data = response.json()

    rates = data.get('rates', {})
    base = data.get('base', 'USD')

    payload = {
        'base': base,
        'rates': rates,
        'fetched_at': datetime.now(timezone.utc).isoformat(),
    }

    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))

    logger.info('Exchange rates refreshed ({count} currencies, base {base})'.format(  # noqa: E501
        count=len(rates),
        base=base,
    ))


def _load() -> Optional[dict]:
    path = _cache_path()

    if not path.exists():
        return None

    try:
        return json.loads(path.read_text())
    except Exception:
        return None


# Cross-rate from one ISO currency code to another, computed via the
# cached base-currency rate table (e.g. base USD: 1 EUR = rates[EUR] USD,
# so A -> B is rates[B] / rates[A]). None when the cache doesn't exist yet
# or either currency isn't in it - callers treat that as "can't convert",
# same as an unconfigured manual rate.
def get_rate(from_currency: str, to_currency: str, /) -> Optional[float]:
    if from_currency == to_currency:
        return 1.0

    cache = _load()
    if not cache:
        return None

    rates = cache.get('rates', {})
    base = cache.get('base', 'USD')

    if from_currency == base:
        return rates.get(to_currency)

    if to_currency == base:
        rate = rates.get(from_currency)
        return (1 / rate) if rate else None

    rate_from = rates.get(from_currency)
    rate_to = rates.get(to_currency)

    if not rate_from or not rate_to:
        return None

    return rate_to / rate_from


# Cache summary for the admin UI.
def status() -> dict[str, Any]:
    cache = _load()

    if not cache:
        return {
            'available': False,
            'fetched_at': None,
            'base': None,
            'currency_count': 0,
        }

    return {
        'available': True,
        'fetched_at': cache.get('fetched_at'),
        'base': cache.get('base'),
        'currency_count': len(cache.get('rates', {})),
    }
