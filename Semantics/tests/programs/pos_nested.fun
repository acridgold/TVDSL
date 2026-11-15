function nest(a: int) returns int {
    int x = a;
    {
        int y = x + 1;
        {
            int z = y * 2;
            x = z;
        }
    }
    {
        int y = 5;
        x = x + y;
    }
    if (x > 0) {
        int t = x;
        x = t;
    } else {
        bool t = false;
        if (t) x = 1; else x = 0;
    }
    return x;
}
