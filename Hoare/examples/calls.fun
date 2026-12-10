// Дополнительно: модульное правило вызова (wp использует только контракт max2)
function max2(a: int, b: int) returns (m: int)
ensures m >= a and m >= b
ensures m == a or m == b
{
    if (a > b) m = a; else m = b;
}

function max3_calls(a: int, b: int, c: int) returns (m: int)
ensures m >= a and m >= b and m >= c
ensures m == a or m == b or m == c
{
    int t = max2(a, b);
    m = max2(t, c);
}
