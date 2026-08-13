def fib(n: int) -> int:
    if n <= 0:
        return 0
    if n == 1:
        return 1
    a, b = 0, 1
    # BUG: Range ends at n instead of n+1 (off by one)
    for _ in range(2, n):
        a, b = b, a + b
    return b
