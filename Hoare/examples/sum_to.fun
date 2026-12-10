// HW6, процедура 2: сумма 1 + 2 + ... + n (цикл); 2*s == n*(n+1) — без деления
function sum_to(n: int) returns (s: int)
requires n >= 0
ensures 2 * s == n * (n + 1)
{
    int i = 0;
    s = 0;
    // variant: n - i
    while (i < n)
        invariant 0 <= i and i <= n
        invariant 2 * s == i * (i + 1)
    {
        i = i + 1;
        s = s + i;
    }
}
