"""What-if arithmetic for buyers and sellers.

Every input is the user's assumption. Nothing here predicts prices, and the
results never feed the price checker or the client summary.
"""

from dataclasses import dataclass

DAYS_PER_MONTH = 30


@dataclass(frozen=True)
class Buyer:
    price: float            # per tonne today
    freight: float          # per tonne
    monthly_demand: float   # tonnes
    stock: float            # tonnes on hand
    safety_stock: float     # tonnes to keep in reserve
    lead_days: float
    order: float            # tonnes being considered
    wait_months: float
    price_change: float     # assumed % change by then
    holding_cost: float     # % of value per month
    budget: float = 0.0     # 0 = no limit


def buyer(s: Buyer) -> dict:
    if s.monthly_demand <= 0 or s.price <= 0 or s.order <= 0:
        raise ValueError("price, monthly demand and order size must be above zero")
    if s.price_change <= -100:
        raise ValueError("the price change must be above -100%")
    usable = max(s.stock - s.safety_stock, 0)
    cover = usable / s.monthly_demand * DAYS_PER_MONTH
    order_within = cover - s.lead_days
    now = s.order * (s.price + s.freight)
    # buying now means carrying the goods until you would otherwise have bought
    carrying = now * s.holding_cost / 100 * s.wait_months
    later = s.order * (s.price * (1 + s.price_change / 100) + s.freight)
    return {
        "days_of_cover": cover,
        "order_within_days": order_within,
        "runs_short": s.wait_months * DAYS_PER_MONTH > order_within,
        "buy_now": now + carrying,
        "buy_later": later,
        "saving_by_waiting": now + carrying - later,
        # the price change at which both choices cost the same
        "breakeven_change": carrying / (s.order * s.price) * 100,
        "over_budget_now": bool(s.budget) and now > s.budget,
        "over_budget_later": bool(s.budget) and later > s.budget,
    }


def landed(price: float, freight: float, duty: float) -> float:
    """Cost per tonne delivered: price and freight, plus import duty % on both."""
    return (price + freight) * (1 + duty / 100)


def seller(variable_cost: float, fixed_cost: float, volume: float, margin: float) -> dict:
    """margin is profit as a % of the selling price."""
    if volume <= 0 or variable_cost < 0 or fixed_cost < 0:
        raise ValueError("volume must be above zero and costs cannot be negative")
    if not 0 <= margin < 100:
        raise ValueError("margin must be from 0% to under 100%")
    unit_cost = variable_cost + fixed_cost / volume
    price = unit_cost / (1 - margin / 100)
    return {"unit_cost": unit_cost, "price": price,
            "monthly_profit": (price - unit_cost) * volume}
