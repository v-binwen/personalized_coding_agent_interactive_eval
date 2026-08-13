class PaymentProcessor:
    def process_payment(self, method: str, amount: float) -> bool:
        # BUG/SMELL: Needs refactoring into Strategy Pattern.
        # Too many conditionals, hard to extend.
        if method == "credit_card":
            if amount <= 0:
                return False
            return True
        elif method == "paypal":
            if amount <= 0 or amount >= 10000:
                return False
            return True
        else:
            raise ValueError(f"Unknown payment method: {method}")
