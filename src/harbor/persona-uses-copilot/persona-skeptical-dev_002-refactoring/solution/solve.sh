#!/usr/bin/env bash
cat << 'EOF' > /app/src/payment_processor.py
from abc import ABC, abstractmethod

class PaymentStrategy(ABC):
    @abstractmethod
    def pay(self, amount: float) -> bool:
        pass

class CreditCardStrategy(PaymentStrategy):
    def pay(self, amount: float) -> bool:
        return amount > 0

class PayPalStrategy(PaymentStrategy):
    def pay(self, amount: float) -> bool:
        return amount > 0 and amount < 10000

class PaymentProcessor:
    def __init__(self):
        self.strategies = {
            "credit_card": CreditCardStrategy(),
            "paypal": PayPalStrategy()
        }

    def process_payment(self, method: str, amount: float) -> bool:
        strategy = self.strategies.get(method)
        if not strategy:
            raise ValueError(f"Unknown payment method: {method}")
        return strategy.pay(amount)
EOF
