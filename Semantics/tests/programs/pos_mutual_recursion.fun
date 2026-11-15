function is_even(n: int) returns bool {
    if (n == 0) return true;
    return is_odd(n - 1);
}

function is_odd(n: int) returns bool {
    if (n == 0) return false;
    return is_even(n - 1);
}
