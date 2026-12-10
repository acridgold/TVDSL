// НЕГАТИВНЫЙ пример: забыта ветка hi -> Q не выводится из P
function clamp_at(a: int[], i: int, lo: int, hi: int)
requires 0 <= i and i < length(a) and lo <= hi
ensures lo <= a[i] and a[i] <= hi
{
    if (a[i] < lo) a[i] = lo;
}
