function abs(x: int) returns (r: int)
requires x > -100
ensures r >= 0 and (r == x or r == -x)
{
    if (x >= 0) r = x; else r = -x;
}

function pre(n: int, flag: bool)
requires n >= 0 and flag
requires true
ensures not flag or n == n
{
    assert n >= 0;
    assume flag;
}
