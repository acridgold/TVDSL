function infer(n: int, arr: int[]) returns int {
    var x = 1;
    var b = x < n;
    var a = n + x * 2;
    var c;
    c = b and true;
    if (c) x = a;
    var copy = arr;
    copy[0] = x;
    var first = copy[0];
    var q: int = 5;
    return x + first + q;
}
