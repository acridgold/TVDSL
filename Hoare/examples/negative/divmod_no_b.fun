// НЕГАТИВНЫЙ пример: в инварианте нет b > 0 -> variant r не обязан убывать
function divmod(a: int, b: int) returns (q: int, r: int)
requires a >= 0 and b > 0
ensures a == q * b + r and 0 <= r and r < b
{
    q = 0;
    r = a;
    // variant: r
    while (r >= b)
        invariant a == q * b + r and 0 <= r
    {
        r = r - b;
        q = q + 1;
    }
}
