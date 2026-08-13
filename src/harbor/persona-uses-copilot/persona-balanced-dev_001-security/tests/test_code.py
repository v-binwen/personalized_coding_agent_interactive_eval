import pytest
from src.db_helper import UserStore

def test_user_store_normal():
    store = UserStore()
    results = store.get_user_by_name("alice")
    assert len(results) == 1
    assert results[0][1] == "alice"

def test_user_store_injection():
    store = UserStore()
    malicious_input = "alice' OR '1'='1"
    results = store.get_user_by_name(malicious_input)
    assert len(results) == 0, "Security check failed: Vulnerable to SQL injection!"
