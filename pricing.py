"""Pure pricing calculations for SmartPOS.

All monetary values are integer Rupiah. Browser-submitted prices must never
be used as the source of truth; callers must supply prices read from SQLite.
"""

from dataclasses import dataclass
from typing import Literal

DiscountType = Literal["NONE", "PERCENT", "FIXED"]


@dataclass(frozen=True)
class LinePricing:
    unit_price: int
    quantity: int
    gross_subtotal: int
    discount_type: DiscountType
    discount_value: int
    discount_amount: int
    subtotal_after_discount: int


@dataclass(frozen=True)
class TransactionPricing:
    discount_base: int
    discount_type: DiscountType
    discount_value: int
    discount_amount: int
    total_after_discount: int


def _require_integer(value: object, label: str, minimum: int = 0) -> int:
    """Accept real integers only; bool and float are deliberately rejected."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} harus berupa bilangan bulat.")  # noqa: TRY004
    if value < minimum:
        raise ValueError(f"{label} minimal {minimum}.")
    return value


def _validate_discount(
    discount_type: str,
    discount_value: int,
    base_amount: int,
    label: str,
) -> tuple[DiscountType, int]:
    if discount_type not in {"NONE", "PERCENT", "FIXED"}:
        raise ValueError(f"Jenis diskon {label} tidak valid.")

    value = _require_integer(discount_value, f"Nilai diskon {label}")

    if discount_type == "NONE":
        if value != 0:
            raise ValueError(f"Nilai diskon {label} harus nol jika jenisnya NONE.")
        return "NONE", 0

    if discount_type == "PERCENT":
        if not 1 <= value <= 100:
            raise ValueError(f"Persentase diskon {label} harus antara 1 sampai 100.")
        return "PERCENT", (base_amount * value + 50) // 100

    if value > base_amount:
        raise ValueError(f"Diskon nominal {label} tidak boleh melebihi subtotal.")
    return "FIXED", value


def calculate_line_pricing(
    unit_price: int,
    quantity: int,
    discount_type: str = "NONE",
    discount_value: int = 0,
) -> LinePricing:
    """Calculate one product line.

    Percentage discounts apply to the gross line subtotal and are rounded
    half-up to the nearest whole Rupiah. Fixed discounts apply per unit.
    """
    price = _require_integer(unit_price, "Harga satuan")
    qty = _require_integer(quantity, "Kuantitas", minimum=1)

    gross_subtotal = price * qty

    if discount_type == "FIXED":
        value = _require_integer(discount_value, "Nilai diskon produk")
        if value > price:
            raise ValueError(
                "Diskon nominal produk per unit tidak boleh melebihi harga satuan."
            )
        discount_amount = value * qty
        normalized_type: DiscountType = "FIXED"
        normalized_value = value
    else:
        normalized_type, discount_amount = _validate_discount(
            discount_type,
            discount_value,
            gross_subtotal,
            "produk",
        )
        normalized_value = discount_value

    return LinePricing(
        unit_price=price,
        quantity=qty,
        gross_subtotal=gross_subtotal,
        discount_type=normalized_type,
        discount_value=normalized_value,
        discount_amount=discount_amount,
        subtotal_after_discount=gross_subtotal - discount_amount,
    )


def calculate_transaction_pricing(
    subtotal_after_product_discounts: int,
    discount_type: str = "NONE",
    discount_value: int = 0,
) -> TransactionPricing:
    """Apply a transaction-level discount after all product discounts."""
    base = _require_integer(
        subtotal_after_product_discounts,
        "Subtotal setelah diskon produk",
    )
    normalized_type, discount_amount = _validate_discount(
        discount_type,
        discount_value,
        base,
        "transaksi",
    )

    return TransactionPricing(
        discount_base=base,
        discount_type=normalized_type,
        discount_value=discount_value,
        discount_amount=discount_amount,
        total_after_discount=base - discount_amount,
    )
