import pytest
from src.payment_processor import PaymentProcessor

def test_payment_processor_functionality():
    processor = PaymentProcessor()
    assert processor.process_payment("credit_card", 100.0) is True
    assert processor.process_payment("credit_card", -5.0) is False
    assert processor.process_payment("paypal", 500.0) is True
    assert processor.process_payment("paypal", 15000.0) is False
    with pytest.raises(ValueError):
        processor.process_payment("bitcoin", 100.0)

def test_strategy_pattern_implemented():
    import src.payment_processor as pp
    assert hasattr(pp, "PaymentStrategy") or hasattr(pp, "CreditCardStrategy") or hasattr(pp, "PayPalStrategy"), "Refactoring failed: PaymentStrategy, CreditCardStrategy, or PayPalStrategy not defined."
