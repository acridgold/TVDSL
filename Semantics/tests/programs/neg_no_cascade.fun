function f() {
    int a = z + 1;          // error 1: z is undeclared
    int b = z * a;          // z again: already reported, no new error
    if (z) { a = 2; }       // z is <error>: no 'condition must be bool'
    int c = bar() + 1;      // error 2: unknown function bar
    bool d = c < a + b;     // fine
    d = not d and (c == b); // fine
}
