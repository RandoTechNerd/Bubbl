"""Steerer: marks on the screen. Pointing things out, shapes, labels and finding words on the screen."""
import os
import re
import time
import hands
import screen
import zoomer
import extras
import marks
import quicknotes
import edits
import youtube
import freefall as ff


class MarksMixin:
    """Steerer: marks on the screen. Pointing things out, shapes, labels and finding words on the screen."""

    def marks_screen(self):
        if self.args.dry_run:
            return (0, 0, 2880, 1800)
        from platforms import P
        return tuple(P.work_area(P.monitor_at(*hands.cursor())))

    def marks_show(self, state):
        if self.args.dry_run:
            return
        ms = state.get("marks", [])
        ttl = float(ff.load_settings().get("marks_ttl", 0) or 0) or 86400.0                # 0: until cleared
        if ms:
            extras.annotate(ms, ttl=ttl)
        else:
            extras.annotate_clear()

    def find_on_screen(self, what, hwnd):
        """Where a thing named aloud is: a paragraph or line by number, a control by its name (accessibility), else words
        found on the screen by text recognition. (left, top, right, bottom) in screen pixels, or None."""
        w = re.sub(r"^(?:the|my|this|that)\s+", "", what.strip(" .'\""), flags=re.I)
        m = re.match(r"^(?P<ord>" + edits._ORD + r") (?P<unit>paragraph|line|sentence|word)$", w, re.I)
        if m and hwnd:
            box = edits.window_box(hwnd)
            if box:
                text = box.text(); sp = edits.spans(text, m.group("unit").lower())
                n = edits.ORD.get(m.group("ord").lower()); i = n - 1 if n and n > 0 else len(sp) + (n or -1)
                if 0 <= i < len(sp):
                    r = edits.rect_of(box, *sp[i])
                    if r: return r
        m = re.match(r"^(?:the )?comment (?:by|from|of) (?P<who>.+)$", w, re.I)
        if m and hwnd:                                    # a YouTube comment by its author: find its words on the page
            try:
                c = youtube.by_author(youtube.comments(self.page_text(hwnd)), m.group("who"))
                if c:
                    import seek
                    doc, tp, rc = seek._doc(hwnd)
                    box = seek._find_el(doc, c["text"][:40]) if doc is not None else None
                    head = seek._find_el(doc, c["author"]) if doc is not None else None
                    if box:
                        return (min(box[0], head[0]) if head else box[0], min(box[1], head[1]) if head else box[1], box[2], box[3])
            except Exception:
                pass
        els = screen.read(hwnd) if hwnd else []
        if els:
            import brain
            got = brain.match(w, els)
            el = got[0] if isinstance(got, tuple) else got; score = got[1] if isinstance(got, tuple) else (1.0 if el else 0.0)
            if el and score >= 0.6:
                return tuple(el["rect"])
        try:
            import ocr
            if hwnd and ocr.available():
                lines = ocr.read_rect(screen._window_rect(hwnd))
                words = [x for x in re.findall(r"[a-z0-9]+", w.lower())]
                hit = next((ln for ln in lines if words and all(x in ln["text"].lower() for x in words)), None)
                if hit: return tuple(hit["rect"])
        except Exception:
            pass
        return None

    def marks_words(self, p, command, hwnd, title):
        """Marks on the screen (marks.py): draw shapes, point things out, put words up, simple diagrams, change or erase the
        last mark, clear them all. Bubbl's sketch pad keeps "draw a circle" while it is open."""
        M = marks
        if not self.args.dry_run and zoomer.showing() == "sketch":
            return False
        st = M.load(); ms = st.setdefault("marks", []); scr = self.marks_screen()
        ttl = float(ff.load_settings().get("marks_ttl", 0) or 0)
        if ttl > 0 and ms:                                     # marks past "Clear marks after" are gone, here too, not only on the screen
            now = time.time(); keep = [x for x in ms if now - float(x.get("t", now)) < ttl]
            if len(keep) != len(ms):
                ms[:] = keep
                if not any(x.get("dg") for x in keep): st["diagram"] = None
        def done(state, words, tag):
            print(f"\n> {command}   (marks: {tag})")
            for x in state.get("marks", []):
                x.setdefault("t", time.time())                 # when each mark went up
            if not self.args.dry_run:
                M.save(state); self.marks_show(state); self.acted = True
            if words: self.say(words, "happy")
            return True
        if M.CLEAR.match(p) and (ms or re.search(r"screen|marks?|drawings?|shapes|annotations|diagram|overlay", p, re.I)):
            st["marks"] = []; st["diagram"] = None
            if not self.args.dry_run: extras.annotate_clear()
            return done(st, "Cleared.", "cleared")
        m = M.ERASE_LAST.match(p)
        if m and ms and re.match(r"(?:delete|remove|get rid of) (?:that|it)$", p, re.I) and not self.args.dry_run:
            box = edits.Box.focused()
            if box is not None and box.selected():
                m = None                                       # words are selected: those are what "delete that" is about
        if m and ms:
            kind = (m.group("kind") or "").lower()
            want = {"text": ("text", "caption"), "label": ("text", "caption"), "check": ("check",)}.get(kind, (kind,)) if kind else None
            idx = next((i for i in range(len(ms) - 1, -1, -1) if not want or ms[i]["kind"] in want), None)
            if idx is None:
                return done(st, f"There's no {kind} up.", f"no {kind}")
            removed = ms.pop(idx)
            if removed["kind"] == "arrow" and idx < len(ms) and ms[idx]["kind"] == "pulse": ms.pop(idx)
            return done(st, "", f"erased the {removed['kind']}")
        last = next((x for x in reversed(ms) if not x.get("dg")), None)
        m = M.MOVE.match(p)
        if m and last:
            step = 160 if (m.group("amt") or "").strip() == "a lot" else 30 if "bit" in (m.group("amt") or "") or "little" in (m.group("amt") or "") else 80
            dx, dy = {"left": (-step, 0), "right": (step, 0), "up": (0, -step), "down": (0, step)}[m.group("d").lower()]
            ms[ms.index(last)] = M.nudge(last, dx, dy); return done(st, "", f"moved {m.group('d')}")
        m = M.RESIZE.match(p)
        if m and last:
            how = m.group("how").lower(); i = ms.index(last)
            if how in ("thicker", "thinner"): last = dict(last, width=max(1.5, min(12, last.get("width", 3.5) * (1.5 if how == "thicker" else 0.66)))); ms[i] = last
            else: ms[i] = M.scale(last, 1.35 if how in ("bigger", "larger", "wider") else 0.74)
            return done(st, "", how)
        m = M.RECOLOUR.match(p)
        if m and last:
            ms[ms.index(last)] = dict(last, color=list(M.COLOURS[m.group("col").lower()])); return done(st, "", f"now {m.group('col').lower()}")
        m = M.LABEL.match(p)
        if m and last:
            ms[ms.index(last)] = dict(last, text=m.group("t").strip()[:80]); return done(st, "", f"label {m.group('t')[:30]!r}")
        if M.SAVE_PIC.match(p) and ms:
            path = os.path.join(quicknotes.folder(), time.strftime("Diagram %Y-%m-%d %H.%M.%S.png"))
            print(f"\n> {command}   (marks: save as {path})")
            if self.args.dry_run:
                return True
            if not self.confirm(f"About to save this as a picture: {path}"):
                self.say("Not saved.", "heard"); return True
            ok = M.save_png([x for x in ms if x.get("dg")] or ms, path, scr); self.acted = True
            self.say(f"Saved it as {path}." if ok else "There was nothing to save.", "happy" if ok else "sad"); return True
        dg = st.get("diagram")
        def redraw(d):
            st["diagram"] = d; st["marks"] = [x for x in ms if not x.get("dg")] + [dict(x, dg=True) for x in M.diagram_marks(d, scr)]
        m = M.ADD_NODE.match(p)
        if m and dg:
            ok = M.add_node(dg, m.group("new"), m.group("rel").lower(), m.group("ref"))
            if not ok: return done(st, f"I can't find a box called {m.group('ref')}.", "no such box")
            redraw(dg); return done(st, "", f"added {m.group('new')!r} {m.group('rel')} {m.group('ref')!r}")
        m = M.RENAME.match(p)
        if m and dg:
            n = M.find_node(dg, m.group("old"))
            if not n: return done(st, f"I can't find a box called {m.group('old')}.", "no such box")
            n["label"] = m.group("new").strip(" .")[:40]; redraw(dg); return done(st, "", f"renamed {m.group('old')!r} to {m.group('new')!r}")
        m = M.REMOVE_NODE.match(p)
        if m and dg:
            if not M.remove_node(dg, m.group("name")): return done(st, f"I can't find a box called {m.group('name')}.", "no such box")
            redraw(dg); return done(st, "", f"removed {m.group('name')!r}")
        if re.match(r"^(?:make|draw|create|build|turn)(?: me)? (?:a |the )?(?:flow ?chart|diagram|chart)(?: out)? (?:from|of|with|for) (?:my |the )?(?:to-?do|todo|task|tasks) (?:list|items)$|^turn my (?:to-?do|todo) list into a (?:flow ?chart|diagram)$", p, re.I):
            items = [quicknotes.item_text(l) for l in quicknotes.read_todo() if not quicknotes.done(l)]
            if len(items) < 2:
                print(f"\n> {command}   (marks: to-do list too short)"); self.say("Your to-do list needs at least two things on it for a flowchart.", "heard"); return True
            redraw(M.parse_diagram(", then ".join(items))); return done(st, "", "diagram: " + " -> ".join(items))
        m = M.DIAGRAM.match(p)
        if m and not re.match(r"^(?:of )?(?:a |the )?(?:picture|image|photo|house|cat|dog)\b", m.group("body"), re.I):
            d = M.parse_diagram(m.group("body"))
            if len(d["nodes"]) >= 2:
                redraw(d); return done(st, "", "diagram: " + " -> ".join(n["label"] for n in d["nodes"]))
        if re.match(r"^(?:put|show|write) (?:that|the answer|it|the result|your answer) on (?:the|my) screen$", p, re.I):
            t = str(getattr(self, "last_said", "") or "").strip()
            if not t:
                print(f"\n> {command}   (marks: no answer yet)"); self.say("There's no answer to show yet.", "heard"); return True
            x, y = hands.cursor() if not self.args.dry_run else (100, 100)
            ms.append({"kind": "text", "x": x, "y": y, "text": t[:200]}); return done(st, "", f"text {t[:40]!r}")
        m = M.TEXT.match(p)
        if m:
            t = (m.group("t") or m.group("t2")).strip(" ."); x, y = hands.cursor() if not self.args.dry_run else (100, 100)
            ms.append({"kind": "text", "x": x, "y": y, "text": t[:200]}); return done(st, "", f"text {t[:40]!r}")
        m = M.CAPTION.match(p)
        if m and (m.group("t") or "").strip():
            l, t_, r, b = scr; y = (b - 140) if (m.group("pos") or "bottom").lower() == "bottom" else (t_ + 40)
            ms.append({"kind": "caption", "x": (l + r) // 2, "y": y, "text": m.group("t").strip(" .")[:200]}); return done(st, "", f"caption {m.group('t')[:40]!r}")
        m = M.POINT.match(p)
        if m and not M.NOT_POINT.search(p) and not re.match(r"^(?:all|everything|it|that|this|them|faces|people|the important)\b", m.group("what"), re.I) \
                and not (m.group("verb").lower() == "show me" and not re.search(r"\b(?:button|box|field|bar|menu|link|icon|tab)\b", m.group("what"), re.I)):
            what = re.sub(r"^where (?:the |my )?(.+?) is$", r"\1", m.group("what").strip(), flags=re.I); verb = m.group("verb").lower()
            if verb == "highlight" and hwnd and not m.group("col"):
                # "Highlight Save As": a control by its own name is the spotlight's (the lens lights it up, "clear the highlight"
                # puts it back). Marks keep words and things on the page ("highlight the text that says ...").
                import brain
                el, score, _ = brain.match(what, screen.read(hwnd) or []) if hwnd else (None, 0.0, 0.0)
                if el and score >= 0.8 and el.get("role") in ("button", "checkbox", "menuitem", "tab", "link", "edit", "combobox", "listitem", "radio"):
                    print(f"\n> {command}\n   spotlight on {el['name'][:30]}")
                    if not self.args.dry_run:
                        zoomer.spot([{"rect": el["rect"], "text": el["name"][:60], "n": 0}], ttl=14)
                    self.say("There.", "happy"); return True
            if self.args.dry_run:
                return done(st, "", f"{verb} {what}")
            rect = self.find_on_screen(what, hwnd)
            if not rect:
                self.say(f"I can't find {what} on the screen.", "sad"); return True
            ms.extend(M.point_marks(verb, rect, M.colour_of(m.group("col") or "")))
            return done(st, "", f"{verb} {what}")
        m = M.DRAW.match(p)
        if m and re.match(r"^(?:add|put) (?:a |another )?(?:line|x)\b", p, re.I) and m.group("label") and not m.group("where"):
            m = None                                       # "add a line that says talk soon": words for the message, not a drawn line
        if m:
            adj = m.group("adj") or ""; shape = m.group("shape").lower(); size = M.size_of(adj); col = M.colour_of(adj); wd = M.width_of(adj)
            if m.group("target"):
                if self.args.dry_run:
                    return done(st, "", f"{shape} at {m.group('target')}")
                rect = self.find_on_screen(m.group("target"), hwnd)
                if not rect:
                    self.say(f"I can't find {m.group('target')} on the screen.", "sad"); return True
                mark = M.point_marks("point at", rect, col)[0] if shape == "arrow" else M.shape_mark(shape, None, size, col, wd, rect)
            else:
                at = M.spot(m.group("where"), hands.cursor() if not self.args.dry_run else (500, 500), scr)
                mark = M.shape_mark(shape, at, size, col, wd)
            if m.group("label"): mark["text"] = m.group("label").strip()[:80]
            ms.append(mark); return done(st, "", f"{' '.join(adj.split())} {shape} {m.group('where') or 'here'}".strip())
        return False
