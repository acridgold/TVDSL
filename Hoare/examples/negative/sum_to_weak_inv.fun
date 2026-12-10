// НЕГАТИВНЫЙ пример: в инварианте забыто i <= n -> из I ∧ ¬c нельзя вывести i == n
function sum_to(n: int) returns (s: int)
requires n >= 0
ensures 2 * s == n * (n + 1)
{
    int i = 0;
    s = 0;
    // variant: n - i
    while (i < n)
        invariant 0 <= i
        invariant 2 * s == i * (i + 1)
    {
        i = i + 1;
        s = s + i;
    }
}
