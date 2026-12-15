import math
from typing import Optional, Tuple

# Reference coordinates for major Indian agricultural districts / hubs
KNOWN_LOCATIONS: dict[str, Tuple[float, float]] = {
    "karnal": (29.6857, 76.9905),
    "ludhiana": (30.9010, 75.8573),
    "jalgaon": (21.0077, 75.5626),
    "kolhapur": (16.7050, 74.2433),
    "nashik": (19.9975, 73.7898),
    "junagadh": (21.5222, 70.4579),
    "pune": (18.5204, 73.8567),
    "nagpur": (21.1458, 79.0882),
    "ahmednagar": (19.0948, 74.7480),
    "sangli": (16.8524, 74.5815),
    "satara": (17.6805, 74.0183),
    "solapur": (17.6599, 75.9064),
    "amritsar": (31.6340, 74.8723),
    "patiala": (30.3398, 76.3869),
    "hisar": (29.1492, 75.7217),
    "indore": (22.7196, 75.8577),
    "bhopal": (23.2599, 77.4126),
    "lucknow": (26.8467, 80.9462),
    "patna": (25.5941, 85.1376),
    "raipur": (21.2514, 81.6296),
    "hyderabad": (17.3850, 78.4867),
    "bengaluru": (12.9716, 77.5946),
    "delhi": (28.6139, 77.2090),
    "mumbai": (19.0760, 72.8777),
}


def resolve_coordinates(
    latitude: Optional[float],
    longitude: Optional[float],
    district: Optional[str] = None,
    location_text: Optional[str] = None,
) -> Tuple[Optional[float], Optional[float]]:
    if latitude is not None and longitude is not None:
        return latitude, longitude

    search_text = f"{district or ''} {location_text or ''}".lower()
    for city, coords in KNOWN_LOCATIONS.items():
        if city in search_text:
            return coords
    return None, None


def haversine_km(
    lat1: Optional[float],
    lon1: Optional[float],
    lat2: Optional[float],
    lon2: Optional[float],
    fallback_km: float = 40.0,
) -> float:
    """Compute great-circle distance in kilometers, with a conservative fallback."""
    if None in (lat1, lon1, lat2, lon2):
        return fallback_km

    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)
