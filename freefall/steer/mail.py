"""Steerer: writing an email by voice. Composing, filling the fields, attaching and summing up before a send."""
import os
import time
import hands
import screen
from platforms import P
import mailfields
import freefall as ff


class MailMixin:
    """Steerer: writing an email by voice. Composing, filling the fields, attaching and summing up before a send."""

    def mail_part(self, hwnd, names, role=None, wait=0.0):
        """A control of the mail window by what it is called (the first of these names that is there)."""
        end = time.time() + wait
        while True:
            els = screen.read(hwnd)
            for n in names:
                e = next((e for e in els if (role is None or e["role"] in role) and (e["name"].lower() == n or e["name"].lower().startswith(n))), None)
                if e: return e, els
            if time.time() >= end: return None, els
            time.sleep(0.25)

    def compose_email(self, to, body, command, subject=""):
        """Start a new message in the mail app that is open (in Gmail, the account chosen in Settings), fill in who it is to,
        the subject and what it says by the fields' names, and stop. No AI, no mouse. Sending is its own step, after a yes."""
        acct = str(ff.load_settings().get("gmail_account") or "").strip().lower()
        hwnd = self.window(); title = screen.window_title(hwnd) if hwnd else ""
        mine = lambda t: ff.MAIL_WINDOWS.search(t) and (not acct or "gmail" not in t.lower() or acct in t.lower())
        if not (hwnd and mine(title)):
            hwnd = next((h for h, t in screen.list_windows() if mine(t)), None)
            if not hwnd and acct and any("gmail" in t.lower() for h, t in screen.list_windows()):
                if self.args.dry_run:
                    print(f"\n> {command}   (email in {acct}: to {to or '(nobody yet)'} | {subject[:40] if subject else '(no subject)'} | {body[:50] if body else '(no words yet)'})"); return True
                hwnd = self.open_url(f"https://mail.google.com/mail/?authuser={acct}#inbox")       # the right account, in a new tab
                for _ in range(40):
                    time.sleep(0.3)
                    hwnd = next((h for h, t in screen.list_windows() if mine(t)), None)
                    if hwnd: break
            if not hwnd:
                return False                                  # no mail app open: let the usual route open one
            screen.activate(hwnd); self.forced = hwnd; time.sleep(0.4)
        print(f"\n> {command}   (email: to {to or '(nobody yet)'} | {subject[:40] if subject else '(no subject)'} | {body[:50] if body else '(no words yet)'})")
        if self.args.dry_run:
            return True
        before = mailfields.Compose.find(hwnd)
        start, els = self.mail_part(hwnd, ("compose", "new mail", "new email", "new message"), ("button", "splitbutton", "menuitem", "link"), wait=3.0)
        if start is None:
            self.say("I can't find the button that starts a new email here.", "sad"); return True
        out = self.execute({"do": "click", "id": start["id"], "risky": False}, els)
        if out.startswith(("cancelled", "failed", "refused")): return True
        c = None
        for _ in range(30):
            time.sleep(0.25)
            c = mailfields.Compose.find(hwnd)
            if c and (before is None or c.body_rect != before.body_rect or not c.chips("to") and not c.value("subject")):
                break
        if c is None:
            self.say("The new message did not open.", "sad"); return True
        said = []
        if to:
            addr = mailfields.address(to, self.mail_known())
            if c.focus("to"):
                time.sleep(0.15); hands.type_text(addr); time.sleep(0.5)
                if mailfields.valid(addr):
                    time.sleep(0.3); self.commit_recipient(hwnd, "to", addr); self.mail_to = {"to": [addr]}
                said.append(f"to {addr}")
        if subject:
            t = mailfields.subject_text(subject)
            if c.focus("subject"):
                time.sleep(0.15); hands.paste_text(t); said.append(f"subject {t}")
        if body:
            t = mailfields.body_text(body, ff.spoken_marks)
            if c.focus("body"):
                time.sleep(0.15); hands.paste_text(t); said.append("the words")
        if to and not subject and not body:
            c.focus("subject")                                # ready for "subject is ..."
        self.acted = True
        self.say(("A new message, " + ", ".join(said) + ". Say send it when you're happy with it.") if said else "A new message is open. Say who it's to.", "happy")
        return True

    def mail_known(self):
        st = ff.load_settings()
        known = [a for a in [str(st.get("gmail_account") or "")] + list(st.get("mail_recipients", []))[-30:] if "@" in a]
        try:                                             # the account a mail window shows in its own title ("Inbox - name@gmail.com - Gmail")
            import re
            known += re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", screen.window_title(self.window()) or "")
        except Exception:
            pass
        return list(dict.fromkeys(a.lower() for a in known))

    def mail_fields(self, p, command, hwnd, title):
        """Filling out an email by rules (mailfields.py): fields focused by name, recipients committed with a comma and read
        back from their chips, the words put in with one paste, and Send only after a yes that names who it goes to."""
        kind, val = mailfields.parse(p, True)
        if kind == "type":                                # "type X" goes where the cursor is: a recipient only on the To, Cc or Bcc line
            if self.args.dry_run:
                return False
            try:
                f = (screen._client().GetFocusedElement().CurrentName or "").lower()
            except Exception:
                f = ""
            kind = c0.focused_line() if P.name == "mac" and (c0 := mailfields.Compose.find(hwnd)) else next((k for k in ("to", "cc", "bcc") if f.startswith(k + " recipients")), None)
            if not kind:
                return False
        if not kind or kind == "new":
            return False                                  # a new message: the compose route opens it
        c = mailfields.Compose.find(hwnd) if not self.args.dry_run else True
        if not c:
            return False                                  # no message being written: not ours
        known = self.mail_known()
        def put(which, text, whole=True):
            if not c.focus(which):
                return False
            time.sleep(0.15)
            if whole:
                hands.press("ctrl+a"); time.sleep(0.05)
            else:
                hands.press("ctrl+end"); time.sleep(0.05)
            return hands.paste_text(text)
        if kind in ("to", "cc", "bcc"):
            addr = mailfields.address(val, known)
            print(f"\n> {command}   (email {kind}: {addr})")
            if self.args.dry_run:
                return True
            if kind != "to" and c.field(kind) is None:
                link = c.button(f"add {kind} recipients", f"add {kind}") or c.button(kind, exact=True)
                if not (link is not None and c.press(link)) and "gmail" in title.lower():
                    c.focus("to"); time.sleep(0.15); hands.press("ctrl+shift+c" if kind == "cc" else "ctrl+shift+b")      # Gmail's own keys for the line
                for _ in range(10):
                    time.sleep(0.2); c = mailfields.Compose.find(hwnd)
                    if c.field(kind) is not None: break
            if not c.focus(kind):
                self.say(f"I can't find the {kind.title()} line in this message.", "sad"); return True
            before = c.chips(kind); time.sleep(0.1)
            hands.type_text(addr); time.sleep(0.8)
            if mailfields.valid(addr):
                ok = self.commit_recipient(hwnd, kind, addr) and len(mailfields.Compose.find(hwnd).chips(kind)) > len(before)
                self.mail_to = getattr(self, "mail_to", {}); self.mail_to.setdefault(kind, []).append(addr)
                if ok:
                    ff.save_settings({"mail_recipients": list(dict.fromkeys(list(ff.load_settings().get("mail_recipients", [])) + [addr]))[-50:]})
                self.say((f"{kind.title()}: {addr}." if ok else f"I typed {addr}, but it didn't become a recipient. Check the {kind.title()} line.")
                         + ("" if addr == mailfields.edits.addresses(mailfields.last_version(val)).replace(" ", "").lower() else " That's the closest address I know to what I heard."), "happy" if ok else "sad")
            else:
                self.say(f"I typed {addr}. Pick the right one from the list, or say the whole address.", "heard")
            self.acted = True; return True
        if kind in ("subject", "body", "add"):
            text = mailfields.subject_text(val) if kind == "subject" else mailfields.body_text(val, ff.spoken_marks)
            print(f"\n> {command}   (email {kind}: {text[:60]!r})")
            if self.args.dry_run:
                return True
            if kind == "add":
                old = c.value("body"); ok = c.focus("body")
                if ok:
                    time.sleep(0.15); hands.press("ctrl+end"); time.sleep(0.05)
                    ok = hands.paste_text(("\n" if old.strip() else "") + text)
            else:
                ok = put(kind, text)
            time.sleep(0.3); now = mailfields.Compose.find(hwnd).value("body" if kind == "add" else kind)
            ok = ok and " ".join(text.split()) in " ".join(now.split())
            self.acted = True
            self.say((f"Subject: {text}." if kind == "subject" else f"Added: {text[:60]}" if kind == "add" else f"The message says: {text[:80]}") if ok
                     else f"I couldn't put that in the {'subject' if kind == 'subject' else 'message'}.", "happy" if ok else "sad")
            return True
        if kind == "go":
            print(f"\n> {command}   (email: go to the {kind if kind != 'go' else val})")
            if self.args.dry_run:
                return True
            if val in ("cc", "bcc") and c.field(val) is None:
                link = c.button(f"add {val} recipients")
                if link: c.press(link); time.sleep(0.5); c = mailfields.Compose.find(hwnd)
            ok = c.focus(val)
            if ok and val == "body":
                time.sleep(0.1); hands.press("ctrl+end")
            self.acted = True; self.say({"to": "On the To line.", "cc": "On the Cc line.", "bcc": "On the Bcc line.", "subject": "In the subject.", "body": "In the message."}[val] if ok else "I can't find that part of the message.", "happy" if ok else "sad")
            return True
        if kind == "read":
            print(f"\n> {command}   (email: read it back)")
            if self.args.dry_run:
                return True
            self.say(self.mail_summary(c), "happy"); return True
        if kind == "attach":
            print(f"\n> {command}   (email: attach {val})")
            if self.args.dry_run:
                return True
            return self.mail_attach(c, hwnd, val)
        if kind == "send":
            print(f"\n> {command}   (send the email: asks first, naming who it goes to)")
            if self.args.dry_run:
                return True
            to, cc, bcc = c.chips("to"), c.chips("cc"), c.chips("bcc")
            subj = c.value("subject")
            if not to:
                self.say("There's nobody on the To line yet, so I didn't send it.", "sad"); return True
            who = ", ".join(to) + (f", copied to {', '.join(cc)}" if cc else "") + (f", blind copied to {', '.join(bcc)}" if bcc else "")
            send = c.button("send")
            if send is None:
                self.say("I can't find this message's Send button.", "sad"); return True
            if not self.confirm(f"About to send this email to {who}, subject: {subj or '(no subject)'}"):
                self.say("Not sent. It's still here as a draft.", "heard"); self.acted = True; return True
            ok = c.press(send); self.acted = True; time.sleep(1.0)
            self.say("Sent." if ok else "I couldn't press Send.", "happy" if ok else "sad"); return True
        if kind == "discard":
            print(f"\n> {command}   (email: discard the draft, asks first)")
            if self.args.dry_run:
                return True
            b = c.button("discard draft", "discard")
            if b is None:
                self.say("I can't find the Discard button.", "sad"); return True
            if not self.confirm(f"About to throw away this draft, subject: {c.value('subject') or '(no subject)'}"):
                self.say("Kept it.", "heard"); return True
            ok = c.press(b); time.sleep(0.8)
            sure = next((e for e in screen.read(hwnd) if e["role"] == "button" and e["name"] in ("OK", "Discard", "Yes")), None)
            if sure is not None:                               # Outlook asks again: the yes was already given
                self.execute({"do": "click", "id": sure["id"], "risky": False}, screen.read(hwnd))
            self.acted = True; self.say("Draft thrown away." if ok else "I couldn't throw it away.", "happy" if ok else "sad"); return True
        return False

    def commit_recipient(self, hwnd, kind, addr):
        """Make the typed address a recipient. Gmail makes one only on Enter (a typed comma stays text), and Enter takes the
        top suggestion, so it is pressed only when a suggestion under the line shows exactly this address."""
        c = None
        for _ in range(8):                                     # the list under the line takes a moment to come up
            c = mailfields.Compose.find(hwnd)
            if c and mailfields.suggestion_for(c, kind, addr):
                break
            time.sleep(0.25); c = None
        if c is None:
            return False                                       # no suggestion shows exactly this address: Enter could pick another
        hands.press("enter"); time.sleep(0.6)
        return True

    def mail_summary(self, c):
        to, cc, bcc = c.chips("to"), c.chips("cc"), c.chips("bcc")
        typed = getattr(self, "mail_to", {})
        def line(name, chips):
            mem = [a for a in typed.get(name, []) if a]
            return ", ".join(f"{x} ({a})" if a and a.split("@")[0] != x.lower() and a != x.lower() else x for x, a in zip(chips, mem[-len(chips):] + [""] * len(chips))) if chips else ""
        parts = [f"To: {line('to', to) or 'nobody yet'}."]
        if cc: parts.append(f"Cc: {line('cc', cc)}.")
        if bcc: parts.append(f"Bcc: {line('bcc', bcc)}.")
        parts.append(f"Subject: {c.value('subject') or 'none yet'}.")
        body = c.value("body")
        parts.append(f"Message: {body[:400] if body else 'empty'}")
        return " ".join(parts)

    def mail_attach(self, c, hwnd, what):
        roots = [os.path.join(os.path.expanduser("~"), d) for d in ("Desktop", "Documents", "Downloads")]
        path = mailfields.find_file(what, roots)
        if not path:
            self.say(f"I can't find a file called {what} on your Desktop, Documents or Downloads.", "sad"); return True
        b = c.button("attach files", "attach a file", "attach")
        if b is None:
            self.say("I can't find the Attach button here.", "sad"); return True
        r = b.CurrentBoundingRectangle                         # a browser opens a file window only for a real click: on the button's own spot
        hands.glide_to((r.left + r.right) // 2, (r.top + r.bottom) // 2, 0.12); hands.click()
        dlg = None
        for _ in range(30):
            time.sleep(0.25)
            dlg = next((h for h, t in screen.list_windows() if t in ("Open", "File Upload", "Choose File to Upload")), None)
            if dlg: break
        if not dlg:
            self.say("The file window didn't open.", "sad"); return True
        screen.activate(dlg); time.sleep(0.3)
        if P.name == "mac":
            hands.type_text("/"); time.sleep(0.6); hands.press("ctrl+a")         # a Mac's file window: / opens its "Go to" box
        else:
            hands.press("alt+n"); time.sleep(0.15); hands.press("ctrl+a")      # the File name box, by its own shortcut
        hands.paste_text(path); time.sleep(0.2); hands.press("enter")
        if P.name == "mac":
            time.sleep(0.8); hands.press("enter")                              # the first Return goes there, the second opens it
        name = os.path.basename(path); ok = False
        for _ in range(30):
            time.sleep(0.3)
            if not any(h == dlg for h, t in screen.list_windows()) and any(name.lower() in e["name"].lower() for e in screen.read(hwnd)):
                ok = True; break
        self.acted = True
        self.say(f"Attached {name}." if ok else f"I picked {name}, but I can't see it on the message yet. Check before sending.", "happy" if ok else "sad")
        return True
