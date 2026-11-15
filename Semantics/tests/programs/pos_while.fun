function loop(n: int) returns int {
    int i = 0;
    int acc = 1;
    while (i < n)
        invariant i >= 0
        invariant acc >= 1
    {
        acc = acc * 2;
        i = i + 1;
    }
    while (not (i == 0)) i = i - 1;
    return acc;
}
