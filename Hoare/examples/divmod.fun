// HW6, процедура 3: деление с остатком вычитанием (цикл, нелинейные термы)
function divmod(a: int, b: int) returns (q: int, r: int)
requires a >= 0 and b > 0
ensures a == q * b + r and 0 <= r and r < b
{
    q = 0;
    r = a;
    // variant: r
    while (r >= b)
        invariant a == q * b + r and 0 <= r
        invariant b > 0
    {
        r = r - b;
        q = q + 1;
    }
}
