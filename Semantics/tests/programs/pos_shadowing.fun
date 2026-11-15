function shadow(x: int) returns int {
    {
        bool x = true;
        if (x) {
            x = false;
        }
        {
            int x = 7;
            x = x + 1;
        }
    }
    return x + 1;
}
