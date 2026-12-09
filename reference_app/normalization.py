from decimal import Decimal

from .config import Defects
from .storage import Row


def normalize(raw: Row, defects: Defects) -> tuple[str | None, str | None, str]:
    """Configured body-mass conversion only. Original Quantity always remains in raw JSON."""
    quantity = raw.get("valueQuantity", {})
    codes = {(c.get("system"), c.get("code")) for c in raw.get("code", {}).get("coding", [])}
    factors = {"kg": Decimal("1"), "g": Decimal("0.001")}
    if defects.quantity_factor:
        factors["g"] = Decimal("0.01")
    if (
        raw.get("status") not in {"final", "amended", "corrected"}
        or ("http://loinc.org", "29463-7") not in codes
        or quantity.get("system") != "http://unitsofmeasure.org"
        or quantity.get("code") not in factors
        or quantity.get("comparator")
        or "value" not in quantity
    ):
        return None, None, "quarantined"
    value = Decimal(str(quantity["value"])) * factors[quantity["code"]]
    return format(value.normalize(), "f"), "kg", "available"
