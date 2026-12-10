### `max3` (examples/max3.fun)

- **P**: `true`
- **Q**: `m >= a and m >= b and m >= c and (m == a or m == b or m == c)`

**Вывод wp (справа налево):**

```text
        [assign] m = a;   (стр. 8)
            Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
            wp = a >= b and a >= c
        [assign] m = c;   (стр. 8)
            Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
            wp = c >= a and c >= b
    [if] if (a >= c) ... else ...   (стр. 8)
        Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
        wp = (a >= c => a >= b and a >= c) and (a < c => c >= a and c >= b)
        [assign] m = b;   (стр. 10)
            Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
            wp = b >= a and b >= c
        [assign] m = c;   (стр. 10)
            Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
            wp = c >= a and c >= b
    [if] if (b >= c) ... else ...   (стр. 10)
        Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
        wp = (b >= c => b >= a and b >= c) and (b < c => c >= a and c >= b)
[if] if (a >= b) ... else ...   (стр. 7)
    Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
    wp = (a >= b => (a >= c => a >= b and a >= c) and (a < c => c >= a and c >= b)) and (a < b => (b >= c => b >= a and b >= c) and (b < c => c >= a and c >= b))
```

**Условия верификации:**

```text
VC0 [main] max3: P ⇒ wp(тело, Q)
    (a >= b => (a >= c => a >= b and a >= c) and (a < c => c >= a and c >= b)) and (a < b => (b >= c => b >= a and b >= c) and (b < c => c >= a and c >= b))
    -> область: ок (729 наборов); z3: proved
```

### `sum_to` (examples/sum_to.fun)

- **P**: `n >= 0`
- **Q**: `2 * s == n * (n + 1)`

**Вывод wp (справа налево):**

```text
    [assign] s = s + i;   (стр. 14)
        Q  = 0 <= i and i <= n and 2 * s == i * (i + 1)
        wp = 0 <= i and i <= n and 2 * (s + i) == i * (i + 1)
    [assign] i = i + 1;   (стр. 13)
        Q  = 0 <= i and i <= n and 2 * (s + i) == i * (i + 1)
        wp = 0 <= i + 1 and i + 1 <= n and 2 * (s + (i + 1)) == (i + 1) * (i + 1 + 1)
[while] while (i < n) ...   (стр. 9)   // wp цикла = инвариант; остальное — побочные VC
    Q  = 2 * s == n * (n + 1)
    wp = 0 <= i and i <= n and 2 * s == i * (i + 1)
[assign] s = 0;   (стр. 7)
    Q  = 0 <= i and i <= n and 2 * s == i * (i + 1)
    wp = 0 <= i and i <= n and 0 == i * (i + 1)
[assign] int i = 0;   (стр. 6)
    Q  = 0 <= i and i <= n and 0 == i * (i + 1)
    wp = 0 <= n
```

**Условия верификации:**

```text
VC0 [main] sum_to: P ⇒ wp(тело, Q)
    n >= 0 => 0 <= n
    -> область: ок (9 наборов); z3: proved
VC1 [preserve] цикл (стр. 9): инвариант сохраняется
    0 <= i and i <= n and 2 * s == i * (i + 1) and i < n => 0 <= i + 1 and i + 1 <= n and 2 * (s + (i + 1)) == (i + 1) * (i + 1 + 1)
    -> область: ок (729 наборов); z3: proved
VC2 [exit] цикл (стр. 9): по выходу из цикла следует Q
    0 <= i and i <= n and 2 * s == i * (i + 1) and i >= n => 2 * s == n * (n + 1)
    -> область: ок (729 наборов); z3: proved
VC3 [bounded] цикл (стр. 9): variant ограничен снизу
    0 <= i and i <= n and 2 * s == i * (i + 1) and i < n => n - i >= 0
    -> область: ок (729 наборов); z3: proved
VC4 [decrease] цикл (стр. 9): variant строго убывает
    0 <= i and i <= n and 2 * s == i * (i + 1) and i < n and n - i == v0_1 => n - (i + 1) < v0_1
    -> область: ок (6561 наборов); z3: proved
```

### `divmod` (examples/divmod.fun)

- **P**: `a >= 0 and b > 0`
- **Q**: `a == q * b + r and 0 <= r and r < b`

**Вывод wp (справа налево):**

```text
    [assign] q = q + 1;   (стр. 14)
        Q  = a == q * b + r and 0 <= r and b > 0
        wp = a == (q + 1) * b + r and 0 <= r and b > 0
    [assign] r = r - b;   (стр. 13)
        Q  = a == (q + 1) * b + r and 0 <= r and b > 0
        wp = a == (q + 1) * b + (r - b) and 0 <= r - b and b > 0
[while] while (r >= b) ...   (стр. 9)   // wp цикла = инвариант; остальное — побочные VC
    Q  = a == q * b + r and 0 <= r and r < b
    wp = a == q * b + r and 0 <= r and b > 0
[assign] r = a;   (стр. 7)
    Q  = a == q * b + r and 0 <= r and b > 0
    wp = a == q * b + a and 0 <= a and b > 0
[assign] q = 0;   (стр. 6)
    Q  = a == q * b + a and 0 <= a and b > 0
    wp = 0 <= a and b > 0
```

**Условия верификации:**

```text
VC0 [main] divmod: P ⇒ wp(тело, Q)
    a >= 0 and b > 0 => 0 <= a and b > 0
    -> область: ок (81 наборов); z3: proved
VC1 [preserve] цикл (стр. 9): инвариант сохраняется
    a == q * b + r and 0 <= r and b > 0 and r >= b => a == (q + 1) * b + (r - b) and 0 <= r - b and b > 0
    -> область: ок (6561 наборов); z3: proved
VC2 [exit] цикл (стр. 9): по выходу из цикла следует Q
    a == q * b + r and 0 <= r and b > 0 and r < b => a == q * b + r and 0 <= r and r < b
    -> область: ок (6561 наборов); z3: proved
VC3 [bounded] цикл (стр. 9): variant ограничен снизу
    a == q * b + r and 0 <= r and b > 0 and r >= b => r >= 0
    -> область: ок (6561 наборов); z3: proved
VC4 [decrease] цикл (стр. 9): variant строго убывает
    a == q * b + r and 0 <= r and b > 0 and r >= b and r == v0_1 => r - b < v0_1
    -> область: ок (40000 наборов); z3: proved
```

### `clamp_at` (examples/clamp_at.fun)

- **P**: `0 <= i and i < length(a) and lo <= hi`
- **Q**: `lo <= a[i] and a[i] <= hi`

**Вывод wp (справа налево):**

```text
    [store] a[i] = lo;   (стр. 7)
        Q  = lo <= a[i] and a[i] <= hi
        wp = 0 <= i and i < length(a) and lo <= hi
        [store] a[i] = hi;   (стр. 9)
            Q  = lo <= a[i] and a[i] <= hi
            wp = 0 <= i and i < length(a) and lo <= hi
    [if] if (a[i] > hi) ...   (стр. 9)
        Q  = lo <= a[i] and a[i] <= hi
        wp = 0 <= i and i < length(a) and (a[i] > hi => 0 <= i and i < length(a) and lo <= hi) and (a[i] <= hi => lo <= a[i] and a[i] <= hi)
[if] if (a[i] < lo) ... else ...   (стр. 6)
    Q  = lo <= a[i] and a[i] <= hi
    wp = 0 <= i and i < length(a) and (a[i] < lo => 0 <= i and i < length(a) and lo <= hi) and (a[i] >= lo => 0 <= i and i < length(a) and (a[i] > hi => 0 <= i and i < length(a) and lo <= hi) and (a[i] <= hi => lo <= a[i] and a[i] <= hi))
```

**Условия верификации:**

```text
VC0 [main] clamp_at: P ⇒ wp(тело, Q)
    0 <= i and i < length(a) and lo <= hi => 0 <= i and i < length(a) and (a[i] < lo => 0 <= i and i < length(a) and lo <= hi) and (a[i] >= lo => 0 <= i and i < length(a) and (a[i] > hi => 0 <= i and i < length(a) and lo <= hi) and (a[i] <= hi => lo <= a[i] and a[i] <= hi))
    -> область: ок (40000 наборов); z3: proved
```

### `max2` (examples/calls.fun)

- **P**: `true`
- **Q**: `m >= a and m >= b and (m == a or m == b)`

**Вывод wp (справа налево):**

```text
    [assign] m = a;   (стр. 6)
        Q  = m >= a and m >= b and (m == a or m == b)
        wp = a >= b
    [assign] m = b;   (стр. 6)
        Q  = m >= a and m >= b and (m == a or m == b)
        wp = b >= a
[if] if (a > b) ... else ...   (стр. 6)
    Q  = m >= a and m >= b and (m == a or m == b)
    wp = (a > b => a >= b) and (a <= b => b >= a)
```

**Условия верификации:**

```text
VC0 [main] max2: P ⇒ wp(тело, Q)
    (a > b => a >= b) and (a <= b => b >= a)
    -> область: ок (81 наборов); z3: proved
```

### `max3_calls` (examples/calls.fun)

- **P**: `true`
- **Q**: `m >= a and m >= b and m >= c and (m == a or m == b or m == c)`

**Вывод wp (справа налево):**

```text
[call] m = max2(t, c);   (стр. 14)
    Q  = m >= a and m >= b and m >= c and (m == a or m == b or m == c)
    wp = max2_m_1 >= t and max2_m_1 >= c and (max2_m_1 == t or max2_m_1 == c) => max2_m_1 >= a and max2_m_1 >= b and max2_m_1 >= c and (max2_m_1 == a or max2_m_1 == b or max2_m_1 == c)
[call] int t = max2(a, b);   (стр. 13)
    Q  = max2_m_1 >= t and max2_m_1 >= c and (max2_m_1 == t or max2_m_1 == c) => max2_m_1 >= a and max2_m_1 >= b and max2_m_1 >= c and (max2_m_1 == a or max2_m_1 == b or max2_m_1 == c)
    wp = max2_m_2 >= a and max2_m_2 >= b and (max2_m_2 == a or max2_m_2 == b) => max2_m_1 >= max2_m_2 and max2_m_1 >= c and (max2_m_1 == max2_m_2 or max2_m_1 == c) => max2_m_1 >= a and max2_m_1 >= b and max2_m_1 >= c and (max2_m_1 == a or max2_m_1 == b or max2_m_1 == c)
```

**Условия верификации:**

```text
VC0 [main] max3_calls: P ⇒ wp(тело, Q)
    max2_m_2 >= a and max2_m_2 >= b and (max2_m_2 == a or max2_m_2 == b) => max2_m_1 >= max2_m_2 and max2_m_1 >= c and (max2_m_1 == max2_m_2 or max2_m_1 == c) => max2_m_1 >= a and max2_m_1 >= b and max2_m_1 >= c and (max2_m_1 == a or max2_m_1 == b or max2_m_1 == c)
    -> область: ок (40000 наборов); z3: proved
```
