/* Intentionally broken variant: requests are admitted without arbitration. */
bool want[2];
bool in_cs[2];
byte turn = 0;

active [2] proctype worker()
{
    byte id = _pid;
    byte other = 1 - id;
    do
    :: turn = other;
       want[id] = true;
       /* Broken protocol: no arbitration at all after both requests. */
       do
       :: true -> break
       od;
       atomic {
           in_cs[id] = true;
           assert(!(in_cs[0] && in_cs[1]));
       }
       skip;
       atomic {
           in_cs[id] = false;
           want[id] = false;
       }
    od
}

ltl mutex { [] !(in_cs[0] && in_cs[1]) }
