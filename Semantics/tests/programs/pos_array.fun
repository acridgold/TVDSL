function sum(a: int[], n: int) returns int {
    int i = 0;
    int s = 0;
    while (i < n) {
        s = s + a[i];
        i = i + 1;
    }
    a[0] = s;
    a[i - 1] = a[0] + length(a);
    return s;
}

function flags(b: bool[], k: int) {
    b[0] = true;
    bool x = b[k] and not b[k + 1];
    b[k] = x or b[0];
}
