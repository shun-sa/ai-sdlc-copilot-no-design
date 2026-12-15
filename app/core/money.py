# trace: FR-011, FR-012, FR-020, FR-033, NFR-LG-02
"""Tax-included price (CMN-30, CMN-32): price x 110 / 100, fractions
below one yen truncated.
"""

TAX_RATE_PERCENT = 10


# trace: FR-011, FR-012, FR-020, FR-033, NFR-LG-02
def incl_tax(price: int) -> int:
    return price * (100 + TAX_RATE_PERCENT) // 100
