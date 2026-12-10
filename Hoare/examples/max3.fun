// HW6, процедура 1: максимум трёх чисел (вложенные ветвления)
function max3(a: int, b: int, c: int) returns (m: int)
requires true
ensures m >= a and m >= b and m >= c
ensures m == a or m == b or m == c
{
    if (a >= b) {
        if (a >= c) m = a; else m = c;
    } else {
        if (b >= c) m = b; else m = c;
    }
}
