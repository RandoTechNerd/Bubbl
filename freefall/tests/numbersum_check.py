"""Sums of the numbers on screen (2026-12-20): what is asked, which numbers count, and the working shown. No screen needed."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numbersum as N
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

P = N.parse
for q, op, scope, then in [
    ("add all the numbers up", "sum", "all", []), ("add up the numbers in this line", "sum", "line", []), ("add the numbers in this column", "sum", "column", []),
    ("add the selected numbers", "sum", "selection", []), ("what's the total", "sum", "all", []), ("average these", "average", "all", []),
    ("add the numbers in this line and divide by 20", "sum", "line", [("/", 20.0)]), ("add them up and divide by the number of items", "sum", "all", [("/", "count")]),
    ("how many numbers are there", "count", "all", []), ("total the numbers in this paragraph", "sum", "paragraph", []),
    ("add up the prices and then multiply by 2", "sum", "all", [("*", 2.0)]), ("what's the average of the numbers in this line", "average", "line", []),
    ("sum this row", "sum", "line", []),
]:
    r = P(q); check(f"'{q}'", r is not None and (r["op"], r["scope"], r["then"]) == (op, scope, then), r)
for q in ["add a new page", "total war", "add milk to my to-do list", "add Sam to the email", "count to ten", "what's 3 plus 3", "add a comment"]:
    check(f"'{q}' is not a sum of the screen", P(q) is None, P(q))

V = N.numbers
v, sk = V("Coffee $4.50, bagel $3, tip 15% and a refund of -2.25")
check("currency, decimals, negatives, percent", v == [4.5, 3.0, 15.0, -2.25], v)
check("thousands separators", V("Total 1,234,567.89 and 2,000")[0] == [1234567.89, 2000.0])
check("accounting brackets are negative", V("Balance (12.50) then 20")[0] == [-12.5, 20.0])
v, sk = V("Meeting on 12/20/2026 at 3:30 pm, call 555-123-4567, then pay 40 and 2.5")
check("dates, times and phone numbers are left out, and said", v == [40.0, 2.5] and [w for _, w in sk] == ["date", "time", "phone number"], (v, sk))
check("Dec 20, 2026 is a date", V("Due Dec 20, 2026: 10 and 5")[0] == [10.0, 5.0])

val, line, say = N.work(P("add the numbers in this line and divide by 20"), [12, 4.5, 30, 10, 20, 11])
check("working shown: Added 6 numbers ... = 87.5; ÷ 20 = 4.375", val == 4.375 and line.startswith("Added 6 numbers: 12 + 4.5 + 30") and "= 87.5; ÷ 20 = 4.375" in line, line)
val, line, say = N.work(P("add them up and divide by the number of items"), [2, 4, 6])
check("divide by the number of items = the count", val == 4 and "÷ 3 (the number of items) = 4" in line, line)
val, line, say = N.work(P("average these"), [1, 2, 3, 4])
check("average", val == 2.5 and say == "The average is 2.5.", say)
val, line, say = N.work(P("how many numbers are there"), [1, 2, 3])
check("count", val == 3 and say == "There are 3 numbers.", say)
val, line, say = N.work(P("what's the total"), [], [("12/20", "date")])
check("nothing found: says so, and what was left out", val is None and "left out 1" in say, say)

text = "Groceries\n12  4.50  3\n7   1.25  9\n\nRent 900"
check("this line = the caret's line", N.pick(text, text.index("1.25"), "line")[0] == "7   1.25  9")
check("this paragraph", N.pick(text, 15, "paragraph")[0].startswith("Groceries"))
check("this column = the column under the caret", N.numbers(N.pick(text, text.index("4.50") + 1, "column")[0])[0] == [4.5, 1.25], N.pick(text, text.index("4.50") + 1, "column"))
check("the selection wins when there is one", N.pick(text, 0, "all", "3 and 4") == ("3 and 4", "the selection"))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
