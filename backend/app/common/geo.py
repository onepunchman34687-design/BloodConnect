"""Distance and location rounding.

Coordinates are rounded to two decimal places before they are stored. Two
decimal places is roughly 1.1 km, so an exact home address cannot be rebuilt
from the database.
"""

import math

EARTH_RADIUS_KM = 6371.0


def round_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    return round(float(latitude), 2), round(float(longitude), 2)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def radius_for_wave(wave_number: int, sequence: list[int]) -> int:
    """5 km, then 10 km, then 20 km, then stay at 20 km."""
    if not sequence:
        return 20
    index = min(max(wave_number - 1, 0), len(sequence) - 1)
    return int(sequence[index])
