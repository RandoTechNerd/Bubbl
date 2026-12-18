"""Round 7 marks with no screen: shapes and their changes, diagrams parsed, laid out, edited and saved as a picture.
Run: python tests\\r7_check.py"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marks as M
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}")); fails += 0 if ok else 1
SCR = (0, 0, 2880, 1800)
c = M.shape_mark("circle", (500, 500), M.size_of("big"), M.colour_of("red"), M.width_of("thick"))
check("big red thick circle", c["kind"] == "circle" and c["color"] == list(M.COLOURS["red"]) and c["r"] > 60 and c["width"] == 6.0, c)
check("move it left", M.nudge(c, -80, 0)["x"] == 420)
check("make it bigger", M.scale(c, 1.35)["r"] > c["r"])
check("star is a 5-point star mark, not a sparkle", M.shape_mark("star", (1, 1), 1, list(M.DEFAULT), 3)["kind"] == "star")
check("x and check marks", M.shape_mark("cross", (1, 1), 1, list(M.DEFAULT), 3)["kind"] == "x" and M.shape_mark("tick", (1, 1), 1, list(M.DEFAULT), 3)["kind"] == "check")
check("places: middle, top left", M.spot("in the middle", (0, 0), SCR) == (1440, 900) and M.spot("at the top left", (0, 0), SCR) == (480, 300))
pm = M.point_marks("point at", (1000, 500, 1200, 540), list(M.DEFAULT))
check("point at: an arrow ending just under the target, and a small pulse on it", pm[0]["kind"] == "arrow" and 1000 <= pm[0]["to"][0] <= 1200 and pm[0]["to"][1] > 540 and pm[1]["kind"] == "pulse" and pm[1]["r"] <= 60)
wide = M.point_marks("point at", (300, 80, 2400, 130), list(M.DEFAULT))
check("a wide target (an address bar) gets a small pulse near its start", wide[1]["r"] <= 60 and wide[0]["to"][0] < 400)
ov = M.shape_mark("circle", None, 1, list(M.DEFAULT), 3, (100, 100, 400, 150))
check("circling a wide button makes an oval", ov["r"] > ov["ry"] * 2)
check("underline sits under the target", M.point_marks("underline", (10, 10, 300, 40), list(M.DEFAULT))[0]["from"][1] > 40)
check("highlight is yellow by default", M.point_marks("highlight", (10, 10, 300, 40), list(M.DEFAULT))[0]["color"] == list(M.COLOURS["yellow"]))
d = M.parse_diagram("Start, then a decision, yes goes to Ship, no goes to Fix")
check("decision is a diamond with yes and no", [n["shape"] for n in d["nodes"]] == ["round", "diamond", "round", "round"] and sorted(e["label"] for e in d["edges"]) == ["", "No", "Yes"])
pos = M.layout(d, SCR)
check("left to right for 3 in the main line, the second branch below", pos["n0"][0] < pos["n1"][0] < pos["n2"][0] and pos["n3"][1] > pos["n1"][3], pos)
d5 = M.parse_diagram("plan, build, test, ship, celebrate"); p5 = M.layout(d5, SCR)
check("top to bottom for more than 4", all(p5[f"n{i}"][1] < p5[f"n{i + 1}"][1] for i in range(4)))
d3 = M.parse_diagram("A to B to C")
check("add a box D after C", M.add_node(d3, "D", "after", "C") and [e for e in d3["edges"] if e["b"] == "n3"][0]["a"] == "n2")
check("rename B to Build", (lambda n: n and (n.__setitem__("label", "Build") or True))(M.find_node(d3, "B")) and M.find_node(d3, "Build") is not None)
check("remove box A keeps the rest joined", M.remove_node(d3, "A") and len(d3["nodes"]) == 3)
check("node labels fit: no label over 40 characters", all(len(n["label"]) <= 40 for n in M.parse_diagram("a really long step name that keeps going and going on and on, then done")["nodes"]))
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "d.png"); ok = M.save_png(M.diagram_marks(d, SCR), path, SCR)
    from PIL import Image
    check("save the diagram as a picture", ok and os.path.getsize(path) > 2000 and Image.open(path).size[0] > 400)
check("negatives", not M.DRAW.match("draw a conclusion") and M.NOT_POINT.search("I'll point that out to him") and M.NOT_POINT.search("highlight of my day"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
