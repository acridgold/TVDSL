function add(a: int, b: int) returns int {
    return a + b;
}

function main(n: int, data: int[]) returns int {
    var total = 0;
    var i = 0;
    while (i < n) invariant i >= 0 {
        total = add(total, data[i]);
        i = 5 + 1;
    }
    data[0] = total;
    return total;
}
