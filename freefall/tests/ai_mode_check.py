"""'Are you in AI mode?' answered on this PC, in either mode, naming the provider and model (2026-12-20)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
os.environ.pop("ANTHROPIC_API_KEY", None)
import common

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

class St:
    def __init__(self, cfg): self.load_settings = lambda: cfg

def ask(q, cfg):
    m = common.match(q)
    if not m or m[0] != "ai-mode": return None
    return m[2](m[1], m[4], St(cfg))["say"]

for q in ["are you in AI mode", "are you in AI modes", "are you in basic mode", "which mode are you in", "what mode are you in",
          "is AI on", "is AI mode on", "are you using AI", "what brain are you using", "which model are you using", "what AI are you using"]:
    check(f"'{q}' is answered here", ask(q, {"ai": False}) is not None)
for q in ["AI mode", "basic mode", "switch to AI mode", "what is AI mode", "turn on AI mode", "open the AI settings"]:
    m = common.match(q); check(f"'{q}' is not this question", not m or m[0] != "ai-mode", m and m[0])
basic = ask("are you in AI mode", {"ai": False})
check("basic mode says so", basic == "No, I'm in basic mode, nothing goes to AI. Say AI mode to switch.", basic)
cl = ask("are you in AI mode", {"ai": True, "claude_key": "x", "key_ok": True, "key_note": "Claude Opus 5.5"})
check("AI mode names Claude and the model", cl == "Yes, AI mode with Claude, Claude Opus 5.5.", cl)
cl2 = ask("are you in AI mode", {"ai": True, "claude_key": "x"})
check("Claude not yet checked: just Claude", cl2 == "Yes, AI mode with Claude.", cl2)
oa = ask("what brain are you using", {"ai": True, "brain_url": "https://api.openai.com/v1", "brain_model": "gpt-5"})
check("OpenAI with its model", oa == "Yes, AI mode with OpenAI, gpt-5.", oa)
lo = ask("is AI on", {"ai": True, "brain_url": "http://localhost:11434/v1", "brain_model": "llama3"})
check("a model on this PC", lo == "Yes, AI mode with a model on this PC, llama3.", lo)
nk = ask("are you using AI", {"ai": True})
check("AI on but no key: says it's working in basic mode", nk and "no AI key" in nk, nk)
check("no answer says a key or address", all("x" != w for w in (cl or "").split()))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
