"""How amounts are written everywhere: Rs. 1,02,630 (Indian digit grouping)."""
import re


def rs(n) -> str:
    n = int(round(float(n or 0)))
    d = str(abs(n))
    head, last = d[:-3], d[-3:]
    return ("-" if n < 0 else "") + "Rs. " + (re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + "," if head else "") + last
