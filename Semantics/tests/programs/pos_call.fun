function add(a: int, b: int) returns int {
    return a + b;
}

function ping() { }

function both(x: int, ok: bool) returns bool {
    return ok and x > 0;
}

function main() returns int {
    int s = add(1, add(2, 3));
    ping();
    bool b = both(s, true);
    if (b) s = add(s, s);
    return s;
}
