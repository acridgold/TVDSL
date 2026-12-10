import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _d in ("Parser", "Lexer"):
    _p = os.path.normpath(os.path.join(_HERE, "..", _d))
    if _p not in sys.path:
        sys.path.append(_p)
