"""Shared current-selection policy. Historical records are never filtered."""
import math
ML_FLOOR = -500

def ml_price_allowed(pick):
    prices = [pick.get(k) for k in ('odds', 'reference_odds') if pick.get(k) is not None]
    if not prices:
        return False
    try:
        return all(math.isfinite(float(p)) and abs(float(p)) >= 100 and float(p) >= ML_FLOOR for p in prices)
    except (TypeError, ValueError):
        return False
