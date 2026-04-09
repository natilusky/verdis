"""Golden: High cyclomatic complexity and poor readability."""


def process_order(order: dict) -> str:
    status = order.get("status")
    payment = order.get("payment")
    shipping = order.get("shipping")
    priority = order.get("priority", "normal")
    discount = order.get("discount", 0)

    if status == "new":
        if payment == "credit":
            if shipping == "express":
                if priority == "high":
                    if discount > 50:
                        return "flagged"
                    return "rush_credit_express"
                return "credit_express"
            if shipping == "standard":
                return "credit_standard"
            return "credit_unknown"
        if payment == "debit":
            if shipping == "express":
                return "debit_express"
            return "debit_standard"
        if payment == "crypto":
            return "crypto_pending"
        return "unknown_payment"
    if status == "pending":
        if payment == "credit":
            return "pending_credit"
        return "pending_other"
    if status == "cancelled":
        return "cancelled"
    return "unknown"


def x(a, b, c, d, e, f, g):
    return (a + b) * (c - d) / (e + f) - g if a > 0 and b > 0 else 0
