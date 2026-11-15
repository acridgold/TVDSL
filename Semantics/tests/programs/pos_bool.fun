function logic(a: int, b: int) returns bool {
    bool lt = a < b;
    bool le = a <= b;
    bool gt = a > b;
    bool ge = a >= b;
    bool eq = a == b;
    bool ne = a != b;
    bool t = true;
    bool r = (lt and not eq) or (ne and ge);
    r = r and (gt or le) or not t;
    bool same = r == t;
    return r and same;
}
