/* HW5: two-process Peterson mutual exclusion model. */
bool want[2];
bool in_cs[2];
byte turn = 0;

active [2] proctype worker()
{
    byte id = _pid;
    byte other = 1 - id;
    do
    :: atomic {
           want[id] = true;
           turn = other;
       }
       do
       :: (want[other] == false || turn == id) -> break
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
ltl intent0 { [] (in_cs[0] -> want[0]) }
ltl turn0 { [] ((in_cs[0] && want[1]) -> (turn == 0)) }
ltl starvation0 { [] (want[0] -> <> in_cs[0]) }
ltl progress { [] <> (in_cs[0] || in_cs[1]) }
