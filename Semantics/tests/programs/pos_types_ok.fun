function calc(a: int, b: int) returns int {
    int x = a + b * 2;
    int y = (x - 1) / 2;
    int z = -y;
    int w = 0;
    w = x + y - z * 3;
    return x + y + z + w;
}
