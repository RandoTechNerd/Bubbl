"""Bubbl: talk to your PC, watch it work.

Say "Hey Bubbl, click Save". Bubbl reads the active window's controls, picks the target,
has OK Zoomer glide a lens onto it with an outline and a caption, then clicks.

    python freefall.py                 always listening, wake phrase "Hey Bubbl" (the old "Hey FreeFall" still works)
    python freefall.py --ptt           hold Right Ctrl to talk (no wake phrase)
    python freefall.py --text          type commands instead of speaking
    python freefall.py --once "click save" --window "Notepad"
"""
if __name__ == "__main__":      # run as a script: run the importable copy instead, so steer/ and this file share one module
    import freefall
    freefall.run_script()
    raise SystemExit

import argparse
import json
import os
from platforms import P
import re
import subprocess
import sys
import time

import appdir  # noqa: F401   first: moves settings from the old FreeFall folder to Bubbl's, once
import brain
import hands
import screen
import ctypes
import apps
import brepcode
import everyday
import screenrec        # screen recordings: the screen, never the camera
import topics
import selfedit
import zoomer
import extras
import clips
import textmove
import voice            # light: numpy only; the microphone and models load when listening starts
import brepbubble
import picmatch
import turbo            # an optional second, very fast model for quick requests and look-ups
import jev              # JEV mode: a System One decision model (TypeSafe Jev or Cloudflare Clef) for quick calls
import sight            # what the camera sees, and where the eyes are looking
import creator          # video notes, the prompter and OBS, for people who film or stream
import prompter
import webcam           # hats, name tags and made pictures on the live webcam, in a window of their own
import images           # pictures made on request, with a Gemini key of their own
import keyspeak         # keys said aloud ("press alt F4", "control shift T") and the everyday actions in words
import videos           # videos made on request (Gemini Omni Flash, paid tier), with the same Gemini key
import outputs          # which kind of output a request wants: a made picture, marks on the screen, a window, or an answer
import tidy             # the desktop: windows down, files into a folder and back out, again, and recorded
import helpkind         # "Should I do it, show you how, or just answer?", when a request could mean any of them
import links            # full https:// links, opened exactly as given
import settingsfile     # settings.json: one save at a time, and never half written
import mycity           # which city is the person's: told in any words, or guessed once from the internet address
import timers           # big on-screen countdowns, several at once
import pages            # windows built from HTML: any clock, timer or counter, and whatever else is asked for
import aboutme          # questions about Bubbl itself, answered from this copy: its settings, parts, changes and guide
import common           # built-in answers with no AI: the time anywhere, dates, weather, sums, conversions, chance, the FAQ
import schedule         # things to do later: "in 30 minutes, message Miriam saying ...", "when the export finishes, ..."

# Helpers that live in their own modules, imported here so freefall.find_place and the rest still work.
from findfiles import (
    HOMES, KINDS_OF_FILE, home_folder, explorer_at, _name_score, find_place, recent_file, indexed_file)
from appfind import (
    FAVOURITES, _installed, installed_apps, _APP_IDS, is_app_window, app_ids, installed_id, favourite, apps_named,
    find_app)
import heardlog          # the last hour of speech, on this PC only
from heardlog import (
    KEEP_REQUESTS, Tee, grab_screen, Filmstrip, log_utterance, files_of, voice_words, log_flag, HEARD, KEEP_HEARD,
    note_heard, mark_heard, heard_unused, heard_block, log_note)
from onscreen import (
    _SEEN_WORDS, words_on_screen, _ORDINAL, _COUNT, REGION_ASK, region_on_screen, text_on_screen)
from usage import (
    PRICES, load_usage, _clip_image, add_usage, money, usual_seconds, note_seconds, eta_words)
from brainlink import (
    host_exists, known_hosts, fix_host, remember_site, other_brain, check_brain, BRAIN_TINT, brain_kind,
    announce_brain, presence, look_again, offer_newer)

# Written by the bubble menu (double-click the bubble). Shared with OK Zoomer.
SETTINGS_FILE = os.path.join(P.data_root(), "Bubbl", "settings.json")
OUR_SETTINGS = re.compile(r"^(?:open |show |go to )?(?:the )?(?:free ?fall|bubbl|bubble) (?:settings|menu)$|^settings$", re.I)
OUR_PERMISSIONS = re.compile(r"^(?:(?:open|show|check|fix|see)(?: me)? )?(?:the |my |your |(?:free ?fall|bubbl|bubble)(?:'?s)? )?(?:mac(?:'?s| ?os)? )?permissions(?: page| card)?$|^what permissions do you (?:need|have)$", re.I)
OUR_FAQ = re.compile(r"^(?:open |show )?(?:the )?(?:(?:free ?fall|bubbl|bubble) )?(?:faq|faqs|f a q|help)$|^what can (?:you|i) (?:do|say)$", re.I)
# "Bubbl auto improve: that took too long" / "...: you should have clicked Save, not Save As" (2026-12-20). Everything after it is
# feedback on the request just before, which goes with it to the coding agent. Its own words, so "Bubbl fix the font" stays a request.
OUR_AUTOIMPROVE = re.compile(r"^(?:(?:hey|ok|okay)[,\s]+)?(?:bubb?(?:le|l)[,.]?\s+)?auto[\s-]?improve(?:ment|ments)?(?:\s+yourself)?\b[\s,:;.!-]*(?P<fb>.*?)[.!?]*$", re.I | re.S)
OUR_SELF = re.compile(r"^(?:please )?(?:improve|update|change|teach|upgrade|fix|modify) yourself\b[\s,:]*(?:to |so (?:that )?)?(.*)$", re.I)
# Feedback and feature requests said the way people say them ("I wish you could...", "you should be able to...") are requests to improve too.
OUR_WISH = re.compile(r"^(?:i wish (?:you|it) (?:could|would|did)|you should (?:be able to|learn (?:how )?to)|(?:can|could) you learn (?:how )?to|learn (?:how )?to|"
                      r"teach yourself (?:how )?to|(?:please )?add (?:a |an |the )?(?:feature|ability|command|skill|function)(?: (?:to|for|that|so (?:that )?you can))?|"
                      r"(?:i have |here is |here's )?(?:some |a )?(?:feature request|feedback|suggestion)(?: for you)?)\b[\s,:]*(.*)$", re.I)
OUR_PENDING = re.compile(r"^(?:work on|do|start on|pick up|what (?:is|was)|read(?: me)?) (?:my|the|that) (?:saved |last |pending )?(?:feedback|request|suggestion|improvement)s?$", re.I)
OUR_SOURCE = re.compile(r"^(?:(?:help me |walk me through |show me how to |how do i |how can i )?(?:get|getting|set ?up|setting up|install|installing|run|running(?: from)?) (?:the |your |freefall(?:'s)? )?source(?: code| version)?"
                        r"|(?:how do i|how can i|help me) (?:improve|change|teach) you)$", re.I)
OUR_UNDO = re.compile(r"^undo (?:that|your|the) (?:last )?(?:change|update|improvement|edit)?\s*$|^undo your last change$", re.I)
OUR_REMEMBER = re.compile(r"^(?:please )?remember (?:that )?(.+)$", re.I)
OUR_FORGET = re.compile(r"^(?:forget|clear|erase) (?:everything you remember(?:ed)?|your notes|what i told you)$", re.I)
NOTES_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "notes.md")     # things you have told it about your apps
OUR_READBACK = re.compile(r"^read (?:that|it|this|what i (?:wrote|typed|said)|my (?:message|draft|text))(?: back)?(?: to me)?$|^read (?:that |it )?back$", re.I)
# Headphone mode: for when you can't (or won't) look at the screen. Bubbl still does the work on the PC, but it always
# speaks, says what it is doing as it does it, says where you have landed, and reads results out.
OUR_HEADPHONES = re.compile(r"^(?:turn |switch |put |go )?(?:on |off |into |in |to )?(?:the )?(?:headphones?|headset|ear ?buds?|eyes[- ]free|audio[- ]only|voice[- ]only|listen[- ]only|blind)(?: only)? mode(?: on| off)?$"
                            r"|^(?:i'?m|i am) (?:on|wearing|using) (?:my |the )?(?:headphones?|headset|ear ?buds?)(?: now)?$|^i (?:can'?t|cannot) see the screen(?: right now)?$"
                            r"|^(?:talk me through (?:it|everything|what you'?re doing)|explain (?:everything|what you'?re doing) as you go)$"
                            r"|^(?:i can see (?:the screen|it) (?:again|now)|stop (?:talking me through|explaining) everything|(?:turn )?(?:off|stop|end|exit|leave) (?:the )?(?:headphones?|headset|eyes[- ]free|audio[- ]only|voice[- ]only) mode)$", re.I)
# Never click these unless the request itself is about them: a browser's profile and account controls ("Open A profile.
# Google membership" was clicked once, 2026-12-17, while a flight question was being typed into Chrome's profile picker).
ACCOUNTISH = re.compile(r"\b(?:profile|account|sign[ -]?in|sign[ -]?out|log ?in|log ?out|google membership|switch (?:user|account)|add (?:a )?person|guest mode|manage your google|passwords?)\b", re.I)
PICKER = re.compile(r"who'?s using|profile[- ]picker|choose (?:a |your )?profile|pick (?:a |your )?profile", re.I)
OUR_HOME_AIRPORT = re.compile(r"^(?:my (?:home )?airport is|i (?:usually )?fly (?:out of|from)|i live (?:in|near)|my home city is) (?P<x>.+)$", re.I)
# "Use that picture to make a model in BREPcode": Bubbl looks at the picture with its main AI and puts the model in the editor.
OUR_PIC_TO_BREP = re.compile(r"^(?:(?:can you|could you|please|now)\s+)*(?:use (?:that|this|the|my) (?:picture|image|photo|drawing) to (?:make|build|create|model) (?:a |the |it as a |it )?(?:3d )?(?:model|part|print|it|that|one)?(?: of it)?(?: in| with| for) brep ?code"
                             r"|turn (?:that|this|it|the (?:picture|image|photo)) into (?:a )?brep ?code(?: model)?|(?:make|model|build) (?:that|this|it|the (?:picture|image|photo)) (?:in|with) brep ?code"
                             r"|(?:make|build) (?:a )?(?:3d )?model (?:of|from) (?:that|this|it|the (?:picture|image|photo))(?: in brep ?code)?)"
                             r"(?P<web> (?:on the web(?:site)?|on brep ?code\.com|in (?:the|my) browser|online))?$", re.I)
_LEADIN = r"^(?:(?:ok|okay|great|alright|so|now|actually|yes|yeah|please|can you|could you|will you|would you|and|then)[,.!]?\s+)*"
# What "paste" is said with, all meaning the clipboard: "paste it", "paste text", "paste the following text", "paste all the text" (2026-12-20).
_PASTE_OBJ = (r"(?:it|that|this|them|text|everything|all(?: of)? (?:it|that|the text)|the (?:following )?(?:comment|text|paragraph|sentence|words|link|clip|clipboard)"
              r"|the following|what i (?:just )?copied|the copied text)")
OUR_PASTE_HERE = re.compile(_LEADIN + r"paste(?: in)? " + _PASTE_OBJ + r"?(?: (?:here|in here|in|there))?$|" + _LEADIN + r"paste$", re.I)
OUR_NEW_NOTE = re.compile(_LEADIN + r"(?:do|open|make|start|get|create|give me)(?: like)? (?:a |an )?(?:entirely |brand |completely )?new (?P<app>notepad|note|text file|word document|document|doc|tab|window|browser tab|chrome tab)"
                          r"(?: (?:in|on|of) (?P<in>notepad|chrome|the browser|word|edge))?(?:,? (?:and )?(?:then )?(?P<paste>paste " + _PASTE_OBJ + r"(?: in| there| into it)?))?(?: please)?$", re.I)
OUR_SAVE_DESKTOP = re.compile(r"^(?:(?:can you|could you|please|now|and)\s+)*(?:save|put|copy|drop|export)(?: a copy of)? (?P<what>it|that|this|them|both|the picture|the image|the photo|the video|the clip|the model|the picture and (?:the )?video|the video and (?:the )?picture|both of them)"
                              r" (?:to|on|onto) (?:my |the )?desktop$", re.I)
OUR_WHERE = re.compile(r"^(?:where am i|what(?:'s| is) (?:in front|on (?:my |the )?screen|open)(?: (?:right )?now)?|what am i looking at|what window is (?:this|open|in front))$", re.I)
OUR_SIMPLE = re.compile(r"^(?:turn |switch )?(?:on |off )?(?:the )?simple (?:replies|answers|mode|response mode|responses)(?: mode)?(?: on| off)?$"
                        r"|^(?:keep it short|keep (?:your )?(?:answers|replies) short|shorter (?:answers|replies)|be brief|less talking)$"
                        r"|^(?:give me )?(?:full|longer|normal|detailed) (?:answers|replies)(?: again)?$|^(?:stop|turn off) (?:the )?simple (?:replies|answers|mode)$", re.I)
OUR_OPEN_LOOKUP = re.compile(r"^(?:open|show me|go to|read) (?:that|it|the source|the page|the article|more|the link)(?: page| article)?$|^(?:tell me |show me )?more$", re.I)
OUR_WINDOW = re.compile(r"^(minimi[sz]e|maximi[sz]e|restore|close) (?:the |my |this )?(.*?)(?: window| app)?$", re.I)
OUR_SEARCH = re.compile(r"^(?:search|google|look up)(?: the web| online| (?:on )?google)?(?: for)? (?!(?:my |the |this |that )?(?:inbox|mail|e-?mail|mailbox|computer|pc|files|c drive|hard drive|laptop|page|document|doc|file|folder)\b)(.+)$", re.I)
# "minimize Claude and search for bubble tea": split where the next words start a new instruction
AND_SPLIT = re.compile(r"\s*(?:,\s*)?\b(?:and then|and also|then|and)\s+(?=(?:click|press|hit|type|write|scroll|open|close|switch|go to|select|"
                       r"minimi[sz]e|maximi[sz]e|restore|search|google|look up|read|tell|ask|show|save|copy|paste)\b)", re.I)
OUR_BUBBLE = re.compile(r"^(?:make|turn|change|set|switch) (?:the |your |my )?bubble(?: colou?r)?(?: to| into)? (?:be )?(?:a )?(dark|clear|light|normal|see.?through|"
                        r"blue|pink|purple|green|red|orange|yellow|gold|teal|white)(?: mode| colou?red?)?$|^(dark|light|clear) (?:mode )?bubble$|^bubble (dark|light|clear) mode$", re.I)
# The bubble's size (60 to 200 percent, 100 normal) and its place: "make the bubble bigger", "bubble size 150",
# "reset bubble size", "put the bubble back".
OUR_BUBBLE_SIZE = re.compile(r"^(?:(?:make|set|turn|change) )?(?:the |your |my )?bubble(?: size)? (?P<much>a (?:lot|bit|little|tad) )?(?P<dir>bigger|larger|smaller|tinier|less big)$"
                             r"|^(?P<much2>a (?:lot|bit|little) )?(?P<dir2>bigger|larger|smaller) bubble(?: please)?$"
                             r"|^(?:(?:make|set|change) )?(?:the |your |my )?bubble(?:'s)?(?: size)? (?:to |at )?(?P<pct>\d{2,3})(?: ?%| percent)(?: size| big)?$"   # "make the bubble 150 percent"
                             r"|^(?:(?:make|set|change) )?(?:the |your |my )?bubble(?:'s)? size (?:to |at )?(?P<pct3>\d{2,3})$"
                             r"|^(?P<reset>reset (?:the |your )?bubble(?:'s)? size|(?:make )?(?:the |your )?bubble (?:back to )?(?:normal|regular|default) size|normal size bubble)$", re.I)
OUR_BUBBLE_HOME = re.compile(r"^(?:put|move|bring|send) (?:the |your |my )?bubble back(?: home| where it (?:was|goes|belongs)| to (?:its|the|your) (?:usual |normal )?(?:spot|place))?$"
                             r"|^reset (?:the |your )?bubble(?:'s)? (?:position|place|spot)$|^(?:the )?bubble,? (?:go )?(?:back )?home$|^where(?:'s| is) (?:the |my )?bubble$", re.I)
_SIZE_STEPS = (60, 80, 100, 125, 150, 175, 200)


def bubble_size_wanted(plain, now):
    """The bubble size asked for (60 to 200), or None if this is not about its size."""
    m = OUR_BUBBLE_SIZE.match(plain.strip())
    if not m:
        return None
    if m.group("reset"):
        return 100
    if m.group("pct") or m.group("pct3"):
        return max(60, min(200, int(m.group("pct") or m.group("pct3"))))
    up = (m.group("dir") or m.group("dir2") or "").lower() in ("bigger", "larger")
    hops = 2 if "lot" in (m.group("much") or m.group("much2") or "") else 1
    steps = list(_SIZE_STEPS); i = min(range(len(steps)), key=lambda j: abs(steps[j] - now))
    return steps[max(0, min(len(steps) - 1, i + (hops if up else -hops)))]


_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4}
OUR_PRESENCE = re.compile(r"^(?:set |turn |change |put )?(?:your |the |my )?(?:visibility|presence)(?: level| slider)?(?: up| down)? (?:to |at )?(?:level )?([0-4]|zero|one|two|three|four)$"
                          r"|^(?P<bg>work (?:in the background|out of sight|quietly in the background)|background mode|(?:go|stay) (?:in the )?background|stay out of (?:my|the) way|out of sight)$"
                          r"|^(?P<quiet>quiet mode|be quiet(?:er)? about it|stay quiet)$"
                          r"|^(?P<normal>normal visibility|normal presence|back to normal visibility)$"
                          r"|^(?P<show>show me mode on|show me everything|show me what you(?: are|'re) doing)$"
                          r"|^(?P<face>(?:get |be )?in my face|front and cent(?:er|re)|(?:full|maximum|max) visibility|make it (?:big|obvious))$"
                          r"|^(?P<more>(?:be )?more visible|(?:turn )?(?:the )?visibility up|show me more)$"
                          r"|^(?P<less>(?:be )?less visible|(?:turn )?(?:the )?visibility down|less in my face|tone it down)$", re.I)
OUR_PACE = re.compile(r"^(?:(fast|turbo|quick|speed)(?: mode)?(?: on)?|go faster|speed up|hurry up)$|^(?:(slow|normal|careful|show me)(?: mode)?(?: on)?|slow down|fast mode off)$", re.I)
OUR_LOG = re.compile(r"^(?:open|show|show me|pull up) (?:the |my |your |today'?s )?(?:log|logs|recordings|session log)$", re.I)
OUR_SHOT = re.compile(r"^(?:take|grab|capture|save|snap) (?:a |an )?(?:screen ?shot|screen capture|picture of (?:the |my )?screen)(?: of (?:this|the|that|my) (window|screen|app))?$"
                      r"|^screen ?shot(?: (?:this|the|that) (window|screen|app))?$", re.I)
OUR_READ_SCREEN = re.compile(r"^(?:read|read out|read me) (?:the |my |this |what'?s on (?:the |my )?)?(?:screen|window|page|article|document|doc|pdf|file|paper|email|message)(?: out| aloud| to me| out loud)?$"
                             r"|^what(?: does|'s| is) (?:on )?(?:the |my |this )?(?:screen|window|page)(?: say)?$", re.I)
OUR_OPEN = re.compile(r"^(open|launch|start|run|go to|browse to|visit|pull up|bring up) (?:up )?(?:the |my |a )?(.+?)(?: app| website| site| page)?$", re.I)
SITES = {"youtube": "https://www.youtube.com", "youtube music": "https://music.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
         "google drive": "https://drive.google.com", "drive": "https://drive.google.com", "google maps": "https://maps.google.com", "maps": "https://maps.google.com",
         "google calendar": "https://calendar.google.com", "calendar": "https://calendar.google.com", "github": "https://github.com", "reddit": "https://www.reddit.com",
         "amazon": "https://www.amazon.com", "netflix": "https://www.netflix.com", "spotify": "https://open.spotify.com", "wikipedia": "https://www.wikipedia.org",
         "claude": "https://claude.ai", "chatgpt": "https://chatgpt.com", "outlook": "https://outlook.live.com", "google docs": "https://docs.google.com",
         "browser": "https://www.google.com", "web browser": "https://www.google.com", "internet": "https://www.google.com", "the web": "https://www.google.com"}
OUR_SPOT = re.compile(r"^(?:highlight|spotlight|point (?:to|at|out)|show me(?: where)?|where(?: is|'s| are)|find) (?:the |my )?(.+?)(?: buttons?| tabs?| menu| links?| box| is| are)?$", re.I)
# Dictation: after "type into Claude", every phrase is typed as it is heard until one of these.
# ---------------------------------------------------------------- the setup chat
SETUP = "\x02setup"
NAMEJOB = "\x02name"
# Running a presentation by voice. (pattern, keys). "go to slide 7" is handled separately.
SHOWS = re.compile(r"powerpoint|slide ?show|google slides|keynote|presentation|instapresentation|\.pptx|impress|canva|prezi|pitch|reveal|deck", re.I)
_GO = r"(?:go (?:on )?to |move (?:on )?to |show (?:me )?|on to |skip to )?(?:the )?"
_SLIDES = [(r"(?:add|make|insert|create|give me)(?: a| another)? (?:new )?slide|new slide", "ctrl+m"),                  # while editing: a slide, then its title
           (r"(?:edit|type|write|change|click|select|go to)(?: in| on)?(?: the| a)? (?:slide )?title|title", "ctrl+enter"),
           (_GO + r"next(?: slide| one| page)?|forward|advance|go on|continue|keep going|move on|next please", "right"),
           (_GO + r"(?:previous|prior)(?: slide| one| page)?|back(?: a slide| one)?|go back(?: a slide| one)?|(?:the )?one before", "left"),
           (r"(?:start|begin|play|run|present)(?: the| my| this)?(?: presentation| slide ?show| slides| show| deck)?(?: from the (?:start|beginning|top))?|present", "f5"),
           (r"(?:start|present|play)(?: the (?:presentation|show))? from (?:here|this slide|the current slide)", "shift+f5"),
           (r"(?:open|put|turn|switch|change|go|start|run|enter|go into|launch)(?: up)?(?: this| the| my| it)?(?: powerpoint| presentation| deck| pptx)?(?: (?:into|in|to))?(?: the)? (?:slide ?show|presentation|presenting|present|full ?screen)(?: mode| view)?"
            r"(?: or (?:the )?(?:slide ?show|presentation|presenter)(?: mode| view)?)?(?: (?:in|on|for|of) (?:the |this |my )?(?:powerpoint|presentation|deck|slides)(?: that'?s open)?)?|(?:slide ?show|presentation|presenter) mode(?: please)?", "f5"),
           # zooming in a slide show: PowerPoint's own + and -. Asked in words, a model once pressed Win+plus and started Windows Magnifier.
           (r"zoom(?: (?:that|it|this|the slide|in on (?:that|it|this)))?(?: in)?(?: (?:a )?(?:little|bit|little bit|tad))?(?: more| further| again)?|zoom (?:in )?more", "add"),
           (r"(?:zoom (?:back )?out(?: a (?:little|bit))?|(?:close|exit|escape|end|stop|leave|undo)(?: the| that)? zoom(?:ing)?(?: window)?|unzoom|full slide|whole slide)", "esc"),
           (r"(?:end|stop|exit|close|finish|leave)(?: the| my| this)? (?:presentation|slide ?show|show|slides)", "escape"),
           (r"(?:first|opening) slide|(?:go |back |go back |skip |jump |take me )?to the (?:very )?(?:start|beginning|first slide)(?: of (?:the|this|my) (?:presentation|slide ?show|deck|slides|show))?", "home"), (r"last slide|(?:go |skip |jump |take me )?to the (?:very )?(?:end|last slide|final slide)(?: of (?:the|this|my) (?:presentation|slide ?show|deck|slides|show))?|(?:the )?(?:last one|final slide)", "end"),
           (r"(?:black|blank)(?: the)? screen|black out|go black|hide the slide", "b"), (r"white(?: the)? screen|go white", "w")]
OUR_SLIDES = [(re.compile(r"^(?:" + pattern + r")$", re.I), keys) for pattern, keys in _SLIDES]
OUR_SLIDE_N = re.compile(r"^(?:go to |jump to |show |open )?slide (?:number )?(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)$", re.I)
SHAPES = ("square", "rectangle", "box", "circle", "oval", "triangle", "star", "arrow", "line", "diamond", "heart", "hexagon")
COLOURS = {"red": (248, 113, 113), "blue": (96, 165, 250), "green": (74, 222, 128), "yellow": (250, 204, 21), "orange": (251, 146, 60), "purple": (167, 139, 250),
           "pink": (244, 114, 182), "teal": (45, 212, 191), "white": (240, 244, 255), "black": (40, 46, 60), "gold": (234, 179, 8), "grey": (150, 158, 176), "gray": (150, 158, 176)}
OUR_DRAW = re.compile(r"^(?:draw|sketch|add|make)(?: me)? (.*?)(" + "|".join(SHAPES) + r")(?:e?s)?(?: (?:labell?ed|called|named|that says|saying|with the (?:word|words|label)) (.+))?$", re.I)
OUR_DRAW_OPEN = re.compile(r"^(?:open|start|show)(?: me)?(?: a| the| my)? (?:drawing|sketch|sketch ?pad|drawing (?:pad|board|bubble)|whiteboard|canvas)$|^(?:let'?s |i want to )?draw(?: something)?$", re.I)
OUR_DRAW_TEXT = re.compile(r"^(?:write|label(?: it)?|add (?:the )?(?:text|words?|label)|caption(?: it)?) (.+)$", re.I)
OUR_DRAW_CHAIN = re.compile(r"^(?:draw|sketch|make)(?: me)? (?:a |an )?(?:diagram|flow ?chart|flow|chart|boxes|steps|process)(?: (?:of|with|for|showing|that shows|from))? (.+)$", re.I)
OUR_DRAW_UNDO = re.compile(r"^(?:undo(?: that| it)?|remove (?:that|the last one)|take that (?:off|away)|erase (?:that|the last one))$", re.I)
OUR_DRAW_CLEAR = re.compile(r"^(?:clear|erase|wipe)(?: the| my)? (?:drawing|sketch|canvas|board|whiteboard|everything)$|^start (?:the drawing )?over$", re.I)
OUR_DRAW_CLOSE = re.compile(r"^(?:close|hide|put away|done with|finish|get rid of|remove|dismiss|clear)(?: the| my| your| that| this)? (?:drawing|sketch|sketch ?pad|canvas|board|whiteboard|diagram|chart|shape|model|picture|image|card|bubble window|freefall window|overlay|zoom|close-? ?up|magnified (?:view|bit|part)|magnifier|lens)(?: .*)?$"
                            r"|^(?:close|hide|put away|get rid of|dismiss)(?: your| the| that| this)? (?:window|thing|card|box) (?:that has|with|showing|that shows) .+$|^close your (?:window|drawing|diagram|shape)s?$|^(?:done|finished) drawing$", re.I)
OUR_MODELS_LIST = re.compile(r"^(?:(?:list|show|what are|read)(?: me)?(?: the| all(?: the)?| your)? (?:brep ?code )?(?:models?|designs?|catalog(?:ue)?|things)(?: (?:you|it|brep ?code) (?:can make|ha(?:s|ve)|know))?(?: in brep ?code)?"
                             r"|what can (?:you|brep ?code|it) (?:make|model|build|design)(?: in brep ?code)?|what models (?:do you|does (?:it|brep ?code)) have|(?:brep ?code )?model list)$", re.I)
OUR_SHAPE_SHOW = re.compile(r"^(?:show|preview|spin|picture|visuali[sz]e|what does)(?: me)?(?: what)? (?:a |an |the )?(.*\b(?:" + brepcode.SHAPES + r")\b.*?)(?: looks? like| would look like)?$", re.I)
OUR_MODEL = re.compile(r"^(?:(?:find|get|show|pull up|give|load|open)(?: me)? (?:a |an |the )?(?:3d )?model (?:of|for) (?:a |an |the )?(.+?)(?: in brep ?code)?"
                       r"|(?:make|model|design|build|create|print|generate)(?: me)? (?:a |an |the |some )?(?:3d |three d )?(?:model (?:of |for )?)?(?:a |an )?(.+?) (?:in|with|on|using) brep ?code"
                       r"|(?:brep ?code|3d model|three d model|model me|3d print)(?: of| for|,)? (?:a |an |the )?(.+)|(?:make|design|model)(?: me)? (?:a |an )?3d (?:model of |print of )?(?:a |an )?(.+))$", re.I)
OUR_REOPEN = re.compile(r"^(?:(?:open|bring|pull|get|put)(?: up| back)?(?: the| my| that)? (?:browser|chrome|edge|window|it|that|that window|browser window)(?: up)? (?:back|again)(?: up| again)?|re-?open(?: the| that| my)? (?:browser|browser window|window|it|that)"
                        r"|(?:go|take me) back to (?:that|the) (?:window|browser window))(?:,? (?:and|then) (?:go |take me )?back to (?:that|the) (?:window|page|site|tab|one))?$", re.I)
OUR_OTHER_MODEL = re.compile(r"^(?:open|show|pull up|bring up|load|give|get|make|try|find|pick)(?: up)?(?: me)? (?:a |an |some )?(?:different|new|other|another|random|surprise)(?: one| 3d)? ?(?:model|design|thing|part|print)?(?: (?:in|from|on) (?:the )?brep ?code(?: catalog(?:ue)?)?)?(?: instead| please)?$", re.I)
CATALOG_PICKS = ["phone stand", "hinged coat hook", "cable clip", "headphone hook", "planter", "drawer organizer bin", "yoga mat hook", "test tube rack", "desk tray", "key hook"]
# Buttons that only ever put a pop-up away. Nothing that agrees to, saves, discards or installs anything is in this list.
DISMISS = re.compile(r"^(?:close|not now|no,? thanks?|no thank you|dismiss|skip|skip for now|maybe later|later|got it|remind me later|cancel|ask me later|continue without signing in)$", re.I)
# See-and-click mode: work from the picture alone (remote desktops, drawn interfaces). By voice, or --vision, or the setting.
OUR_VISION = re.compile(r"^(?:(?:turn |switch )?(?:on |to |into |enter |use |start )?(?:the )?(?:vision|see and click|sight|picture|ocr)(?: only)? mode(?: on)?|(?:turn on|enable|use) (?:vision|see and click)(?: only)?|just (?:look|see) and click)$", re.I)
OUR_VISION_OFF = re.compile(r"^(?:(?:turn |switch )?(?:off |leave |exit |stop )(?:the )?(?:vision|see and click|sight|picture|ocr)(?: only)? mode|(?:vision|see and click)(?: only)? mode off|(?:turn off|disable) (?:vision|see and click)(?: only)?(?: mode)?|normal mode|back to normal)$", re.I)
OUR_MAPDOC = re.compile(r"^(?:save|put|write|turn|make|export|open|show)(?: me)?(?: that| this| it| the map| the screenshots?| them)?(?: (?:in)?to| as| in)? (?:a |the )?(?:word )?(?:document|doc|docx|report|write[- ]?up)(?: of (?:that|it|the map))?$", re.I)

# Heard without the wake phrase, with the microphone left open: is it even a request? Talk in the room, a film, a phone call
# are not, and each one sent to a model costs seconds and money. Only what starts like an instruction or a question goes on.
COMMANDISH = re.compile(r"^(?:(?:can|could|would|will) you\b|(?:please )?(?:highlight|magnify|enlarge|spotlight|pull|bring|give|display|let'?s|present|snap|shrink|type|dictate|open|close|click|press|type|write|go|show|find|search|look|scroll|switch|move|drag|put|start|stop|next|previous|back|play|pause|turn|set|make|"
                        r"create|add|delete|remove|read|send|reply|take|map|mute|unmute|tell me|what|where|how|which|who|when|why|summari[sz]e|explain|save|copy|paste|select|undo|redo|zoom|minimi[sz]e|maximi[sz]e|"
                        r"restore|run|check|watch|help|email|compose|draw|list|flag|vision|drag|snap|new|edit|fit|compare|translate|draft|fix|rename|sort|filter|print|download|upload|share|call|book|schedule)\b)", re.I)
FRAGMENT = re.compile(r"^(?:(?:can|could|would|will) you|please|hey|ok(?:ay)?|so|um+|uh+|and|the|i|you|make|do|go|can|what|a|an|to)(?: (?:can|could|you|please|the|a|to|make|do))?$", re.I)

# More everyday jobs with no AI: a search on a named site, a new document, a reply.
SITE_SEARCH = {"youtube": "https://www.youtube.com/results?search_query={q}", "amazon": "https://www.amazon.com/s?k={q}", "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
               "maps": "https://www.google.com/maps/search/{q}", "google maps": "https://www.google.com/maps/search/{q}", "github": "https://github.com/search?q={q}", "reddit": "https://www.reddit.com/search/?q={q}",
               "images": "https://www.google.com/search?tbm=isch&q={q}", "google images": "https://www.google.com/search?tbm=isch&q={q}", "ebay": "https://www.ebay.com/sch/i.html?_nkw={q}",
               "printables": "https://www.printables.com/search/models?q={q}", "bing": "https://www.bing.com/search?q={q}", "duckduckgo": "https://duckduckgo.com/?q={q}", "news": "https://news.google.com/search?q={q}"}
OUR_SITE_SEARCH = re.compile(r"^(?:search|look|find|check)(?: up| on| in)? (" + "|".join(sorted(SITE_SEARCH, key=len, reverse=True)) + r")(?: for)? (.+)$|^(?:search|look up|find)(?: for)? (.+?) (?:on|in) (" + "|".join(sorted(SITE_SEARCH, key=len, reverse=True)) + r")$", re.I)
NEW_DOCS = {"doc": "https://docs.new", "document": "https://docs.new", "sheet": "https://sheets.new", "spreadsheet": "https://sheets.new", "slides": "https://slides.new", "presentation": "https://slides.new",
            "slide deck": "https://slides.new", "form": "https://forms.new", "meeting": "https://meet.new"}
OUR_NEW_DOC = re.compile(r"^(?:make|create|start|open|new)(?: me)?(?: a| an)?(?: new)? google (" + "|".join(sorted(NEW_DOCS, key=len, reverse=True)) + r")$|^new google (" + "|".join(sorted(NEW_DOCS, key=len, reverse=True)) + r")$", re.I)
OUR_REPLY = re.compile(r"^reply(?: to (?:this|that|it|him|her|them))?(?:[\s,]+(?:and |with )?(?:say(?:ing)?|tell(?:ing)? (?:him|her|them)(?: that)?|that)[\s,:]+(?P<body>.+))?$", re.I)

# Keeping an eye on something: "check Claude every 30 minutes, and if it is stuck ask for an ETA". No AI: Bubbl looks at the
# window on a timer and compares what it says with what it said last time. Nothing changed means stuck.
_EVERY = r"(\d+|a|an|one|two|three|five|ten|fifteen|twenty|thirty|forty five|sixty|half an?)"
OUR_WATCH = re.compile(r"^(?:check|watch|monitor|keep an eye on|look at|keep checking)(?: on| in on)? (?P<what>.+?) every " + _EVERY + r" ?(?P<unit>seconds?|secs?|minutes?|mins?|hours?|hrs?)"
                       r"(?:[\s,]+(?:and )?(?:if|when) (?:it|he|she|they|that|claude|chat ?gpt)?(?:'s| is| are| gets| seems| looks| has)? ?(?:stuck|idle|stopped|not moving|not (?:making )?progress(?:ing)?|frozen|quiet|hung|stalled|gone quiet)"
                       r"[\s,]*(?:then )?(?P<act>.+))?$", re.I)
OUR_UNWATCH = re.compile(r"^(?:stop|quit|cancel|end) (?:watching|checking|monitoring)(?: on)?(?: (?P<what>.+))?$|^(?:stop|cancel)(?: all)?(?: the| my)? (?:watch(?:es)?|monitor(?:s|ing)?|checks?)$", re.I)
OUR_WATCHES = re.compile(r"^(?:what are you (?:watching|checking|monitoring)|list (?:the |my )?(?:watches|monitors|checks)|are you (?:watching|checking) anything)$", re.I)
_COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "sixty": 60, "half a": 0.5, "half an": 0.5}


def watch_message(act):
    """What to type when a watched window has gone quiet, from how it was asked for: "prompt eta" -> "ETA?". None means just tell me."""
    a = (act or "").strip().strip(".")
    if not a or re.match(r"^(?:tell|let|notify|alert|warn|ping) me\b|^(?:just )?(?:say so|speak up)$", a, re.I):
        return None
    a = re.sub(r"^(?:prompt|ask|type|say|send|write|nudge|message|give)(?: it| them| him| her| claude)?(?: with\b| for\b| to give(?: me)?\b| to say\b)?(?: an\b| a\b| the\b)?\s*", "", a, flags=re.I).strip()
    if re.fullmatch(r"(?:e\.?t\.?a\.?|estimate|update|status|progress)(?: update)?\??", a, re.I):
        return {"eta": "ETA?", "e.t.a": "ETA?", "e.t.a.": "ETA?", "estimate": "ETA?"}.get(a.lower().rstrip("?"), "Status update?")
    return (a[:1].upper() + a[1:])[:200] if a else None


def idle_seconds():
    """How long since the person last touched the mouse or keyboard."""
    return P.idle_seconds()


# A new email, by voice, with no AI: "compose an email to sam@example.com and say I'm running late". The words are put in
# and it stops there. Sending is always a separate, confirmed step.
OUR_EMAIL = re.compile(r"^(?:(?:compose|write|send|start|draft|create|make|open)(?: me)?(?: a| an)?(?: new| quick)? (?:e-?mail|mail|message)|e-?mail|new (?:e-?mail|mail))"
                       r"(?: (?:to|for) (?P<to>.+?)| (?P<to2>(?!to |for |and |that |saying |say )\S.*?))??"
                       r"(?:[\s,]+(?:and |that |which )?(?:just )?(?:say(?:s|ing)?|tell(?:s|ing)? (?:him|her|them)(?: that)?|with the message|ask(?:s|ing)? (?:him|her|them)?)[\s,:]+(?P<body>.+))?$", re.I)
MAIL_WINDOWS = re.compile(r"gmail|outlook|\bmail\b|proton|yahoo mail|thunderbird", re.I)
OUR_SENDIT = re.compile(r"^(?:send it|send that|send the (?:e-?mail|message|mail)|go ahead and send(?: it)?|hit send|press send)$", re.I)


_STEP_VERBS = ("click press hit type write scroll open close switch go select minimize minimise maximize maximise restore search google look read tell ask show save copy paste cut snap move drag put play pause mute "
               "lower raise turn set start create make add delete remove rename zoom print bold forward reply attach archive mark sort send join find take enable disable connect rotate center centre undo redo bookmark "
               "highlight launch run hover double-click right-click compress download check").split()
# A new step begins only where the next words are an instruction. "milk, eggs, and bread" and "it's frozen" are not steps.
CLAUSE = re.compile(r"(?:\s*,\s*(?:and\s+)?(?:then\s+)?|\s+and then\s+|\s+then\s+|\s+and\s+)(?=(?:" + "|".join(sorted(_STEP_VERBS, key=len, reverse=True)) + r")\b)", re.I)


def clauses(text):
    """The separate steps of one spoken sentence: "open Chrome, search for X, and open the first link" -> three. Words inside
    quotation marks are kept whole, commas and all, and so is a list or a reason that follows a step."""
    held = []
    def hold(m): held.append(m.group(0)); return f"\x00{len(held) - 1}\x00"
    masked = re.sub(r"'[^']{0,200}'(?![a-z])|\"[^\"]{0,200}\"|\u201c[^\u201d]{0,200}\u201d", hold, text)
    out = [re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], c).strip(" ,.") for c in CLAUSE.split(masked)]
    out = [c for c in out if c]
    if len(out) > 1 and re.match(r"^(?:(?:over )?in|on|inside|using|with) (?:the |my )?[\w .-]{2,30}$", out[0], re.I):
        out = [out[0] + ", " + out[1]] + out[2:]             # "In BREPcode, make a rocket": where, then what. One step.
    for i in range(len(out) - 1):
        if re.match(r"^(?:please )?(?:close|quit|exit|shut)\b", out[i], re.I) and re.match(r"^(?:and |then )?(?:please )?save(?: it| that| this| the (?:file|document|presentation|changes|work)| (?:my )?changes| everything)?$", out[i + 1], re.I):
            out[i], out[i + 1] = out[i + 1], out[i]          # "close PowerPoint and save it": saving has to come first, or there is nothing left to save
    return out


def app_key(title):
    """The app a window belongs to, from its title: "Inbox - Mail - Outlook" -> "Outlook"."""
    return (title.split(" - ")[-1] if " - " in title else title.split(" | ")[0]).strip()[:40] or "app"


def spoken_address(text):
    """An email address as it was said and heard: "sam at example dot com", "randotechnerd.gmail.com", "sam@example.com"."""
    t = text.strip().strip(".,").lower()
    t = re.sub(r"\s+at\s+", "@", t); t = re.sub(r"\s+dot\s+", ".", t)
    if "@" not in t:
        m = re.match(r"^(.+?)[\s.]+(gmail|googlemail|yahoo|outlook|hotmail|icloud|proton|protonmail|live|aol|msn)[\s.]+(com|me|net|co\.uk|org)$", t)
        if m: t = f"{m.group(1)}@{m.group(2)}.{m.group(3)}"
    if "@" in t:
        return re.sub(r"\s+", "", t)
    return text.strip().strip(".,")                        # a name: the mail app's own contact list finishes it


# BREPcode, by voice, through the app's own local bridge: the camera, the parameters, and what the model is. No AI needed.
OUR_BREP_VIEW = re.compile(r"^(?:show|go to|switch to|look (?:at|from)|give me|turn to)?(?: the| a)? ?(home|top|front|right|left|bottom|back|under|opposite|rear)(?: side)? view$|^(?:view|look) from (?:the )?(top|front|right|left|bottom|back|above|below)$", re.I)
OUR_BREP_FIT = re.compile(r"^(?:fit|frame|centre|center|show me)(?: the| my)? (?:model|part|whole thing|whole model)(?: (?:in|on|to) (?:the )?(?:view|screen|window))?$|^(?:zoom to fit|fit to (?:screen|view|window)|where(?: is|'s) (?:the|my) model|i can(?:'t|not) see (?:the|my) (?:model|part))$", re.I)
OUR_BREP_PARAMS = re.compile(r"^(?:show|list|what are|pull up|open|bring up|read)(?: me)?(?: the| my| its)? (?:parameters?|params?|dials?|sliders?|dimensions?|sizes?)$", re.I)
OUR_BREP_SET = re.compile(r"^(?:set|change|make|turn|put|open)(?: the| my)? (.+?) (?:(?:to|at|=|equal to|be) )?(-?\d+(?:\.\d+)?)(?: ?(?:mm|millimet(?:er|re)s?|degrees?|deg))?$|^(.+?) (?:should be|equals|is) (-?\d+(?:\.\d+)?)(?: ?(?:mm|millimet(?:er|re)s?|degrees?|deg))?$", re.I)
OUR_BREP_BY = re.compile(r"^(?:make|turn)(?: the| my)? (.+?) (bigger|smaller|larger|wider|narrower|taller|shorter|thicker|thinner|longer|more|less|up|down)(?: by (\d+(?:\.\d+)?))?$", re.I)
VIEW_WORDS = {"bottom": "down", "under": "down", "below": "down", "above": "top", "back": "opposite", "rear": "opposite"}

# Windows are picked up and put somewhere by name: "drag this window to the left half", "move PowerPoint to the top right".
_SPOT = r"(left|right|top|bottom|upper|lower|middle|centre|center)(?: (left|right|middle|centre|center))?"
OUR_MOVE = re.compile(r"^(?:drag|move|put|slide|place|send|snap) (?:the |my |this |that )?(.*?)(?: ?window| ?app)? (?:over )?(?:to|on|onto|in|into|at) (?:the )?" + _SPOT + r"(?: (?:half|side|corner|quarter|edge|part))?(?: of (?:the |my )?screen)?$", re.I)
OUR_HOME = re.compile(r"^(?:open|show|go to|go into|browse(?: to)?)(?: up)? (?:the |my )?(documents?|docs|music|videos?|pictures|photos|downloads)(?: folder)?$"
                      r"|^(?:open|show|go to|go into|browse(?: to)?) (?:the |my )?(desktop) folder$|^(?:open|go to|go into|browse(?: to)?) (?:the |my )(desktop)$", re.I)
OUR_FOLDER = re.compile(r"^(?:open|show|go to|go into|go in|go inside|browse(?: to)?|look in)(?: up)? (?:the |my )?(.+?) folder$|^go (?:into|in|inside) (?:the |my )?(.+)$", re.I)
OUR_UP = re.compile(r"^(?:go )?(?:up|back)(?: a| one)? (?:folder|level)$|^go up$", re.I)
OUR_FILE = re.compile(r"^(?:open|open up|pull up|bring up|find|show me|launch|load|locate|where(?:'s| is)) (?:the |my |that )?(.+?) (" + "|".join(sorted(KINDS_OF_FILE, key=len, reverse=True)) + r")(?: (?:file|one))?(?: (?:that(?:'s| is|s) )?(?:on|in|from) (?:my |the )?(?:desktop|documents|downloads|computer|pc|recents?|recent (?:files|things|documents)))?$", re.I)


# "How do I get an API key?" is answered on the spot, in basic mode too: it is the one thing a new user cannot ask the AI yet.
OUR_KEYHELP = re.compile(r"\b(?:how|where)\b.{0,40}\b(?:get(?:ting)?|mak(?:e|ing)|creat(?:e|ing)|find|buy|set(?:ting)? ?up)\b.{0,30}\b(?:api )?key\b|\b(?:get(?:ting)?|mak(?:e|ing)|creat(?:e|ing)|set(?:ting)? ?up|need)\b.{0,20}\b(?:an? |my |the |your )?(?:new )?(?:api|claude|anthropic|ai) key\b|^(?:api )?key help$|how to get an api key", re.I)
# Tutor mode: "show me how" means do it in front of me, a step at a time, lighting up each place first. Unless told not to click.
TUTOR = re.compile(r"\b(?:show me how|show me the way|walk me through|teach me|guide me through|take me through|how do i|how can i|how would i|how to|step by step|tutorial|tutor mode)\b", re.I)
NO_CLICK = re.compile(r"\b(?:don'?t|do not|dont|without|no|never) (?:\w+ )?(?:click\w*|touch\w*|press\w*|doing it|do it|chang\w*)\b|\b(?:just|only) (?:show|point|highlight)\b|\bhands off\b|\bi(?:'ll| will) (?:do|click) it(?: myself)?\b|\bshow(?: me)? only\b", re.I)
KEY_PAGE = "https://platform.claude.com/settings/keys"
KEY_STEPS = ("Here is how to get a key. One: sign in, or make an account, on the page I just opened. "
             "Two: under Billing, add a little credit. It is pay as you go, and a few dollars goes a long way here. "
             "Three: press Create Key, call it Bubbl, and copy it. "
             "Four: right-click my bubble, choose Settings, and paste it in the key box. An orange tick shows it is in. "
             "Never say the key out loud or paste it into a chat. I will not type it for you.")
OUR_POPUP = re.compile(r"^(?:close|dismiss|get rid of|clear|cancel|hide)(?: that| this| the| any)? (?:pop ?ups?|dialogs?|prompts?|messages?|boxe?s?|notifications?|window that popped up)$|^(?:dismiss|get rid of) (?:that|this|it)$", re.I)
OUR_BRIGHT = re.compile(r"^(?:(dim|darken|lower|turn down|reduce|decrease)|(brighten|raise|turn up|increase|lighten))(?: the| my| this)? (?:computer |laptop )?(?:screen|display|monitor|brightness|computer)(?: brightness)?(?: (?:a (?:bit|little|lot)|more|some|down|up))?"
                        r"(?: (?:to|at) (\d{1,3})(?: ?%| percent)?)?$"
                        r"|^(?:set |make |turn |put )?(?:the |my )?(?:screen |display )?brightness (?:to |at )?(?:(\d{1,3})(?: ?%| percent)?|(up|down|max(?:imum)?|full|min(?:imum)?|low|high|half))$"
                        r"|^(dimmer|brighter|full brightness|max(?:imum)? brightness|(?:it'?s |too )?too bright|(?:it'?s |too )?too dark|make (?:it|the screen) (?:dimmer|darker|brighter|lighter))$", re.I)
OUR_MICS = re.compile(r"^(?:list|show|what are|which are)(?: me)?(?: the| my| all the)? (?:microphones|mics)$|^(?:which|what) (?:microphone|mic) (?:are you|am i|is it) (?:using|on|listening (?:to|on))$"
                      r"|^do you have a (?:mic|microphone) picker$|^(?:choose|pick|change|switch|select)(?: the| my| a)? (?:microphone|mic)$|^(?:microphone|mic) (?:picker|options|settings)$", re.I)
OUR_MIC = re.compile(r"^(?:use|switch to|change to|choose|pick|select|listen (?:on|with|through)|set (?:the |my )?(?:microphone|mic) to)(?: the| my)? (?:(?:microphone|mic)(?: number)? (.+)|(.+?) (?:microphone|mic))$", re.I)
NUMS = {"one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


# Everything a request can reach, loaded once at startup in the background, so no request ever reads a module from disk.
# (2026-12-20: "close this window" sat 30 s inside an import, reading a .py file; by then other windows were in front.)
WARM_MODULES = ("aboutme", "aisetups", "selfagent", "appdir", "appfind", "apps", "bluetooth", "brain", "brainlink", "brepbubble", "brepcode", "brepedit", "brepshelf", "brepshine", "clips", "common", "edits",
                "everyday", "extras", "eyes", "fileops", "findfiles", "hands", "heardlog", "images", "jev", "keyspeak", "knowme",
                "lensshape", "livefacts", "lookup", "mailfields", "mapper", "marks", "numbersum", "ocr", "onscreen", "outputs", "picmatch", "picmatch_fit", "quicknotes",
                "readalong", "screen", "screenrec", "seek", "selfedit", "sight", "source", "sysctl", "textedit", "textmove", "tidy", "timers", "topics",
                "turbo", "tutorial", "usage", "videos", "vision", "voice", "youtube", "zoomer", "timing",
                "webcam", "webcam_words",
                "page_looks", "page_words", "pages",
                "webcam_looks",
                "steer.brep", "steer.dictation", "steer.editing", "steer.improve", "steer.local", "steer.mail", "steer.marking",
                "steer.models", "steer.numbers", "steer.routes", "steer.setup", "steer.speech", "steer.watching", "steer.windows", "steer.tabs", "tabs",
                "anthropic", "zoneinfo", "urllib.parse", "urllib.request", "webbrowser", "difflib", "queue", "ssl", "struct", "winsound",
                "psutil", "win32clipboard", "win32api", "win32gui", "pythoncom", "win32com.client", "PIL.Image", "PIL.ImageGrab",
                "aimodels", "sounddevice", "traceback", "py_compile", "shutil")
WARM_MODULES += ("schedule", "schedule_do", "schedule_words", "mycity", "helpkind", "links", "settingsfile", "sending")
WARM_MODULES += ("creator", "creator_files", "creator_words", "obslink", "prompter", "prompter_text", "videonotes")


def warm_imports(names=WARM_MODULES):
    """Import them all now (missing optional ones are skipped). Returns (seconds, [names that failed])."""
    import importlib
    t0 = time.perf_counter(); failed = []
    for n in names:
        try:
            importlib.import_module(n)
        except Exception:
            failed.append(n)
    return time.perf_counter() - t0, failed


def check_permissions():
    """A Mac has to allow Bubbl to hear, see and press keys. Say plainly what is still off, and for which app, and show the
    card with a button for each (Windows asks for none of these, so nothing happens there)."""
    try:
        perms = P.permissions()
    except Exception as e:
        print(f"   (could not check permissions: {type(e).__name__})"); return
    missing = [p for p in perms if p["ok"] is not True]
    if not missing:
        return
    app = missing[0]["app"]
    print(f"\nmacOS has not allowed everything Bubbl needs yet. In System Settings > Privacy & Security, turn on {app} for:")
    for p in missing:
        print(f"   - {p['name']}: {p['why']}" + ("  (it will ask the first time)" if p["ok"] is None else ""))
    print(f"The card on screen has a button for each. Some only count after {app} is quit and opened again.\n")
    zoomer.permissions()


def mic_index(name):
    """The sound device number for a microphone chosen by name, or None for the Windows default (or if it is gone)."""
    if not name:
        return None
    try:
        import sounddevice as sd
        api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
        return next((i for i, dev in enumerate(sd.query_devices()) if dev["name"] == name and dev.get("max_input_channels", 0) > 0 and dev.get("hostapi") == api), None)
    except Exception:
        return None


def microphones():
    """The microphones Windows offers, each once: [name]."""
    try:
        import sounddevice as sd
        api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
        out = []
        for dev in sd.query_devices():
            if dev.get("max_input_channels", 0) > 0 and dev.get("hostapi") == api and dev["name"] not in out and not re.search(r"sound mapper|primary sound", dev["name"], re.I):
                out.append(dev["name"])
        return out
    except Exception:
        return []


def brightness(set_to=None, step=None):
    """Read, set or nudge the screen's brightness (0 to 100). Returns the level it ends at, or None if this screen cannot be
    dimmed from the PC. A laptop's own screen is asked through Windows; a separate monitor is asked directly (DDC/CI)."""
    if P.name == "mac":
        from platforms.mac import sysctl as _mac
        level = _mac.brightness()
        if level is None or (set_to is None and step is None):
            return level
        want = max(0, min(100, set_to if set_to is not None else level + step))
        if os.environ.get("BUBBL_TEST_SYSTEM_OFF") == "1":
            print(f"   (test: brightness {want} not set)"); return want
        return want if _mac.set_brightness(want) else None

    def ps(script):
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return r.stdout.strip()
        except Exception:
            return ""
    now = ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1).CurrentBrightness")
    if now.isdigit():
        level = int(now)
        if set_to is None and step is None:
            return level
        want = max(0, min(100, set_to if set_to is not None else level + step))
        if os.environ.get("BUBBL_TEST_SYSTEM_OFF") == "1":
            print(f"   (test: brightness {want} not set)"); return want      # live tests never change the PC's own settings
        ps(f"Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={want}}} | Out-Null")
        return want
    if os.environ.get("BUBBL_TEST_SYSTEM_OFF") == "1" and (set_to is not None or step is not None):
        print("   (test: brightness not set)"); return None
    try:                                             # a separate monitor: ask it directly
        import ctypes
        from ctypes import wintypes

        class PHYS(ctypes.Structure):
            _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]
        u, d = ctypes.windll.user32, ctypes.windll.dxva2
        mon = u.MonitorFromWindow(u.GetForegroundWindow(), 2)
        count = wintypes.DWORD()
        if not d.GetNumberOfPhysicalMonitorsFromHMONITOR(mon, ctypes.byref(count)) or not count.value:
            return None
        arr = (PHYS * count.value)()
        if not d.GetPhysicalMonitorsFromHMONITOR(mon, count.value, arr):
            return None
        lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        try:
            if not d.GetMonitorBrightness(arr[0].handle, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) or hi.value <= lo.value:
                return None
            level = round((cur.value - lo.value) * 100 / (hi.value - lo.value))
            if set_to is None and step is None:
                return level
            want = max(0, min(100, set_to if set_to is not None else level + step))
            d.SetMonitorBrightness(arr[0].handle, int(lo.value + (hi.value - lo.value) * want / 100))
            return want
        finally:
            d.DestroyPhysicalMonitors(count.value, arr)
    except Exception:
        return None


_INTO = r"(?:go (?:in)?to |go |switch (?:in)?to |switch (?:over )?to |change (?:in)?to |enter |use |turn on |start |activate |enable |be in |put (?:it|me|yourself|this) in(?:to)? |set (?:it )?to |go back to |back to )?(?:the )?"
OUR_BASIC = re.compile(r"^(?:" + _INTO + r"basic(?: mode)?|(?:turn|switch) (?:the )?a ?i off|(?:turn|switch) off (?:the )?a ?i|no a ?i|a ?i off|free mode|local(?: only)? mode|"
                       r"stop using (?:the )?(?:a ?i|api|key|model)|(?:disable|deactivate) (?:the )?a ?i(?: mode)?|(?:turn|switch) (?:the )?(?:api|key|model) off|(?:turn|switch) off (?:the )?(?:api|key|model))$", re.I)
OUR_AI = re.compile(r"^(?:" + _INTO + r"(?:a ?i|paid|smart|full|pro|claude) mode|(?:turn|switch) (?:the )?(?:a ?i|api|key|model) (?:back )?on|(?:turn|switch) on (?:the )?(?:a ?i|api|key|model)|"
                    r"a ?i on|use (?:the )?(?:a ?i|api|key|model)(?: again)?|(?:enable|activate) (?:the )?a ?i|(?:leave|exit|turn off) basic(?: mode)?)$", re.I)
# How it listens, by voice (2026-12-20): "switch to wake phrase", "push to talk mode".
OUR_WAKEMODE = re.compile(r"^(?:switch (?:back )?to |go (?:back )?to |use (?:the )?|change to |back to )?(?:the )?(?:wake (?:phrase|word)|hands[ -]?free|always listening)(?: mode)?(?: please)?$", re.I)
OUR_PTTMODE = re.compile(r"^(?:switch (?:back )?to |go (?:back )?to |use |change to |back to )?(?:the )?(?:push[ -]to[ -]talk|walkie[ -]talkie)(?: mode)?(?: please)?$", re.I)
OUR_BOTHMODE = re.compile(r"^(?:switch (?:back )?to |go (?:back )?to |use |change to |back to )?(?:the )?(?:both(?: modes?)?|(?:hey )?bubb?(?:le|l)? or (?:hold(?:ing)? )?(?:control|ctrl)|"
                          r"wake (?:phrase|word) (?:or|and) (?:push to talk|(?:hold(?:ing)? )?(?:control|ctrl)))(?: mode)?(?: please)?$", re.I)
# Keys that can be held to talk: the same list as the lens's (mag/ctrltap.py PTT_KEYS).
PTT_KEYS = {"either": ((0xA2, 0xA3), "Ctrl"), "lctrl": ((0xA2,), "Left Ctrl"), "rctrl": ((0xA3,), "Right Ctrl"), "rshift": ((0xA1,), "Right Shift"),
            "ralt": ((0xA5,), "Right Alt"), "scroll": ((0x91,), "Scroll Lock"), "xbutton1": ((0x05,), "the mouse back button"),
            "xbutton2": ((0x06,), "the mouse forward button")}


def listen_mode(cfg):
    """How it listens: "wake" (Hey Bubbl only), "ptt" (only while the key is held) or "both" (Hey Bubbl, or hold the key and
    talk: the default since 2026-12-20, "it can be hey bubble but that can be skipped if holding CTRL")."""
    m = (cfg or {}).get("mode")
    return m if m in ("wake", "ptt", "both") else "both"


def listen_label(cfg):
    m = listen_mode(cfg); key = ptt_key(cfg)[1]
    return {"wake": "Wake phrase", "ptt": f"Push to talk (hold {key})", "both": f"Hey Bubbl or hold {key}"}[m]


def ptt_key(cfg):
    """(the keys held to talk, their name). Either Ctrl unless chosen: some keyboards have no Right Ctrl (2026-12-20).
    "vk:A1" is a key pressed in Settings."""
    k = cfg.get("ptt_key") or "either"
    if isinstance(k, str) and k.startswith("vk:"):
        try: return (int(k[3:], 16),), cfg.get("ptt_key_name") or k[3:]
        except ValueError: pass
    return PTT_KEYS.get(k, PTT_KEYS["either"])


OUR_MUTE = re.compile(r"^(?:mute(?: yourself| (?:free ?fall|bubbl|bubble)| the mic(?:rophone)?| your mic(?:rophone)?| listening| for now)?|stop listening|go to sleep|sleep|be quiet|go quiet|"
                      r"don'?t listen|pause listening|take a break)$", re.I)
OUR_UNMUTE = re.compile(r"^(?:(?:un|on|and|a)[ -]?mute[ds]?(?: yourself| (?:free ?fall|bubbl|bubble)| the mic(?:rophone)?| now| please)?|wake up|start listening|listen(?: again| up)?|i'?m back|come back|you can listen(?: again)?)$", re.I)
# A name of their own: "call yourself Gerald", "your name is Jarvis", "go back to Bubbl", "what's your name". No AI.
OUR_NAME = re.compile(r"^(?:(?:please |can you |could you )?(?:change|set|switch) your name to|call yourself|(?:from now on,? )?(?:your name is|you(?:'re| are) (?:now )?called|i(?:'ll| will| want to| wanna) call you|i'?m going to call you|rename yourself(?: to)?|be called)) (?P<name>[a-z][a-z'-]{1,20}(?: [a-z][a-z'-]{1,20})?)$", re.I)
OUR_NAME_RESET = re.compile(r"^(?:go back to|change your name back to|reset your name|use your old name|(?:go back to being|be) (?:called )?)(?: to)?(?: (?:bubbl|bubble|your old name))?$", re.I)
OUR_WHATNAME = re.compile(r"^(?:what'?s|what is|what are you called|tell me) your name\??$|^what (?:do|should) i call you\??$|^who are you\??$", re.I)
NOT_A_NAME = re.compile(r"^(?:stop|cancel|wait|open|close|click|type|yes|no|okay|ok|hey|hi|mute|unmute|help|it|that|this|something else|whatever|google|alexa|siri|cortana|copilot)$", re.I)
OUR_SETUP = re.compile(r"^(?:run |start |do |redo |begin |open |let'?s do )?(?:the |my |a )?(?:quick |one.minute |voice |speech |voice recognition |speech recognition )?"
                       r"(?:set ?up|calibration|optimi[sz]ation|tuning|tune ?up|training|calibrate(?: (?:my |the )?(?:mic|microphone|voice))?|optimi[sz]e(?: (?:my |the )?(?:mic|microphone|voice|speech)(?: recognition)?)?|"
                       r"tune (?:my |the |to my )?(?:mic|microphone|voice|speech)(?: recognition)?|learn my voice|voice chat)(?: again| chat)?$|^set me up$", re.I)
OUR_MINE = re.compile(r"^(?:open|show|go to|check|pull up|bring up|get) (?:me )?my (e-?mail|mail|inbox|browser|calendar|music|chat)$", re.I)
SKIPS = re.compile(r"^\W*(?:skip|skip (?:it|that|this)|next|pass|none|neither|no|nope|i don'?t (?:know|have one))\W*$", re.I)
QUITS = re.compile(r"^\W*(?:stop|cancel|quit|exit|stop (?:the )?set ?up|cancel (?:the )?set ?up|never ?mind|that'?s enough)\W*$", re.I)


def speech_level(audio, rate=16000):
    """How loud someone's actual speech is in a clip: the middle of its loudest third, a thirtieth of a second at a time."""
    import numpy as np
    n = int(rate * 0.03); frames = [float(np.sqrt(np.mean(audio[i:i + n] ** 2))) for i in range(0, len(audio) - n, n)]
    top = sorted(frames)[int(len(frames) * 0.67):]
    return top[len(top) // 2] if top else 0.0


def longest_pause(audio, gate, rate=16000):
    """The longest silence in the middle of a clip, in seconds."""
    import numpy as np
    n = int(rate * 0.03); loud = [float(np.sqrt(np.mean(audio[i:i + n] ** 2))) > gate for i in range(0, len(audio) - n, n)]
    if True not in loud:
        return 0.0
    first, last = loud.index(True), len(loud) - 1 - loud[::-1].index(True)
    best = run = 0
    for flag in loud[first:last + 1]:
        run = 0 if flag else run + 1; best = max(best, run)
    return best * 0.03


def pick_gate(noise, speech):
    """Where to draw the line between the room and the voice: well above the room, well below the voice."""
    if speech <= 0:
        return 0.012
    return round(max(0.006, min(speech * 0.45, max(noise * 4.0, speech * 0.16))), 4)


def pick_patience(pause):
    """How long a silence means "finished": comfortably longer than this person's own pause mid-sentence."""
    return round(max(0.9, min(2.2, pause * 1.35 + 0.35)), 2)


def alias_for(heard, name):
    """What the recogniser wrote when the person said an app's name, if it is something else ("clod" for Claude). Else None."""
    said = " ".join("".join(ch if ch.isalnum() else " " for ch in heard.lower()).split())
    said = re.sub(r"^(?:say |the |um |uh )+", "", said).strip()
    if not said or name.lower() in said or not 2 <= len(said) <= 24 or len(said.split()) > 3:
        return None
    import difflib
    a, b = screen._bones(said.split()[0]), screen._bones(name.split()[0])
    alike = max(difflib.SequenceMatcher(None, said, name.lower()).ratio(), difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0)
    other = any(said == n.lower() for _, group in KINDS for n in group)        # they said a different app altogether: not a mishearing of this one
    return said if alike >= 0.5 and not other else None


# ---------------------------------------------------------------- the local layer
# Everyday requests Bubbl carries out by itself, at once, with no AI. A model is only asked when nothing here fits.
UNSURE = "\x01"       # put in front of something heard without the wake phrase: it may not have been meant for Bubbl at all
_PRE = re.compile(r"^(?:(?:hey|hi|ok(?:ay)?|so|um+|uh+|well|alright|all right|right(?![\s-]?(?:click|view|side|half|arrow|tab|window|corner|edge|hand|one|button|pane|panel|column|key|mouse|align|margin|bracket|answer|way))|now|then|and|also|please|just|quickly|go ahead and|can you|could you|would you|will you|"
                  r"i (?:want|need)(?: you)? to|i(?:'d| would) like(?: you)? to|let'?s|let me|you can|try to)[\s,]+)+", re.I)
_POST = re.compile(r"(?:[\s,]+(?:for me|please|now|right now|real quick|quickly|thanks|thank you|if you (?:can|could)|ok(?:ay)?|will you|would you))+$", re.I)


_VERBS = r"(?:copy|cut|delete|remove|select|highlight|paste|open|close|click|double click|right click|circle|draw|type|press|go|scroll|replace|take|add|put|show|find|save|send|undo|redo|underline|box|point|play|pause|mute|turn|switch|search|read|move|zoom|start|stop|make a|make the|write|compose|attach)"


@links.whole
def untangle(text):
    """Speech as people say it: "delete the, no, copy the last sentence" -> "copy the last sentence"; "circle the, um, save
    button" -> "circle the save button". A false start is dropped only when the words after the correction are a command of
    their own (so "subject is lunch, no wait, make it dinner" keeps both parts for the email rule)."""
    t = re.sub(r"\s*,?\s*\b(?:uh+|um+|erm|uhm|er)\b[,.]?\s*", " ", text, flags=re.I).strip()       # the filler and the commas round it
    t = re.sub(r"\s*,\s*,", ",", t)
    t = re.sub(r"\b(the|a|an|to|of|what'?s|is|are|my|your|how do i|can you|please|press|control|alt|shift)\s*,\s+", r"\1 ", t, flags=re.I)
    m = re.match(r"^(?:\w+[ ,]+){0,3}?\w+,?\s*(?:no|nope|sorry|i mean|actually|wait|scratch that)[,.]?\s+(?P<rest>" + _VERBS + r"\b.+)$", t.strip(), re.I)
    if m and not re.match(r"^make (?:it|that)\b", m.group("rest"), re.I):
        t = m.group("rest")
    return re.sub(r"\s{2,}", " ", t).strip()


def normalize(text):
    """What was asked, without the politeness round it: "can you minimise this for me please" -> "minimise this"."""
    out = _POST.sub("", _PRE.sub("", text.strip().rstrip(".!?").strip())).strip(" ,")
    return out or text.strip().rstrip(".!?").strip()


# Keys that start something that cannot be taken back. Asked for in plain words ("print it"), they wait for a yes first.
RISKY_KEYS = {"ctrl+p": "About to print", "win+l": "About to lock the computer"}

# Keys that close a tab or window. On a mail draft or a file with unsaved changes they throw work away, so they wait for a yes there.
CLOSING_KEYS = {"ctrl+w", "ctrl+f4", "alt+f4", "ctrl+shift+w"}
UNSENT = re.compile(r"^\*|\b(?:compose|draft|new message|reply|forward|unsaved)\b|^(?:re|fwd?):", re.I)


def closes_unsent(combo, title=None):
    """'Compose Mail' if pressing this combo now would close a mail draft or an unsaved file, else ''. Checked at the moment of
    pressing: a model that clicks a Compose tab and then presses Ctrl+W is caught here (23:50 on 2026-12-16 it was not)."""
    if combo.lower().replace(" ", "") not in CLOSING_KEYS:
        return ""
    try:
        title = title if title is not None else screen.window_title(screen.foreground_window())
    except Exception:
        return ""
    return title.split(" - ")[0].strip(" *")[:60] or title[:60] if title and UNSENT.search(title) else ""

# Things Windows and most apps already have a key for. Said in plain words, they are just that key. (pattern, keys, how many times)
_KEYS = [
    (r"(?:turn (?:the |it )?)?(?:volume|sound) up|(?:turn (?:it |that )?up)|louder|make it louder", "volumeup", 4),
    (r"(?:turn (?:the |it )?)?(?:volume|sound) down|(?:turn (?:it |that )?down)|quieter|make it quieter", "volumedown", 4),
    (r"(?:mute|unmute) (?:the |my |this )?(?:sound|volume|audio|speakers?|computer|pc|music|video)|volume mute", "volumemute", 1),     # a bare "mute" mutes Bubbl itself
    (r"(?:play|pause|resume|stop)(?: the| my)?(?: music| song| video| it| that| playback)?|play pause", "playpause", 1),
    (r"(?:next|skip)(?: the| this)?(?: song| track| one)?|skip (?:it|that)", "nexttrack", 1),
    (r"(?:previous|last|go back a) (?:song|track)", "prevtrack", 1),
    (r"go back|back|go back a page|previous page", "alt+left", 1), (r"go forward|forward|next page", "alt+right", 1),
    (r"(?:refresh|reload)(?: the| this)?(?: page| tab)?", "f5", 1),
    (r"(?:open |make |start |give me )?(?:a |another |me a )?new (?:browser |chrome |edge |firefox |web )?tab(?: in (?:the |my )?(?:browser|chrome|edge|firefox))?", "ctrl+t", 1), (r"close (?:this |the |that )?tab", "ctrl+w", 1), (r"reopen (?:that |the |the closed |closed )?tab|bring (?:that|the) tab back", "ctrl+shift+t", 1),
    (r"next tab", "ctrl+tab", 1), (r"(?:previous|last) tab", "ctrl+shift+tab", 1), (r"(?:open (?:a )?)?new window", "ctrl+n", 1),
    (r"copy(?: that| this| it)?", "ctrl+c", 1), (r"paste(?: that| this| it)?(?: in| here)?", "ctrl+v", 1), (r"cut(?: that| this| it)?", "ctrl+x", 1),
    (r"undo(?: that| it)?", "ctrl+z", 1), (r"redo(?: that| it)?", "ctrl+y", 1), (r"select (?:all|everything)", "ctrl+a", 1),
    (r"save(?: it| this| that| the file| my work)?", "ctrl+s", 1), (r"find|find on (?:this |the )?page|search (?:this|the) page", "ctrl+f", 1),
    (r"print(?: this| it| that| the page)?", "ctrl+p", 1),
    (r"zoom in|make (?:it|this|the text) bigger", "ctrl+plus", 1), (r"zoom out|make (?:it|this|the text) smaller", "ctrl+minus", 1),
    (r"(?:scroll |go )(?:to (?:the )?)?(?:top|beginning|start)(?: of (?:the |this )?page)?", "ctrl+home", 1),
    (r"(?:scroll |go )(?:to (?:the )?)?(?:bottom|end)(?: of (?:the |this )?page)?", "ctrl+end", 1),
    (r"page down", "pagedown", 1), (r"page up", "pageup", 1),
    (r"(?:show|go to)(?: the| my)? desktop|hide (?:everything|all(?: the)? windows)", "win+d", 1),
    (r"(?:show|see) (?:all |my )?(?:open )?windows|task view|switch windows?", "win+tab", 1), (r"alt tab|(?:the )?last window|previous window|switch back", "alt+tab", 1),
    (r"snap (?:it |this |that )?(?:to the )?left|(?:put|move) (?:it|this|that) on the left", "win+left", 1),
    (r"snap (?:it |this |that )?(?:to the )?right|(?:put|move) (?:it|this|that) on the right", "win+right", 1),
    (r"(?:open )?(?:the )?start menu", "win", 1), (r"(?:open )?(?:the )?file explorer|(?:open )?my files", "win+e", 1), (r"(?:open )?windows settings", "win+i", 1),
    (r"lock (?:the |my |this )?(?:computer|pc|screen|laptop)", "win+l", 1), (r"escape|close (?:that|this) (?:menu|pop ?up|dialog)|cancel that", "escape", 1),
    (r"(?:full ?screen|exit full ?screen)", "f11", 1), (r"enter|press enter|hit enter|new line", "enter", 1),
]
OUR_KEYS = [(re.compile(r"^(?:" + pattern + r")$", re.I), combo, times) for pattern, combo, times in _KEYS]


_GLUED = re.compile(r"\b(Open|Close|Click|Press|Type|Scroll|Show|Find|Start|Stop|Go|Switch|Minimize|Maximize)(?=[A-Z][a-z])")


def unglue(text):
    """The recogniser sometimes runs a verb into the app name: "OpenNotepad", "CloseChrome". Pull them apart."""
    return _GLUED.sub(r"\1 ", text)


def known_whole(text):
    """Is this, as heard so far, already a whole request Bubbl carries out by itself? Used at the first short pause, to act
    straight away rather than wait to be sure the person has finished. Cheap: patterns only, no screen reading."""
    import voice
    words, woke = voice.strip_wake(text or "")
    if not woke or not words or voice.UNFINISHED.search(words.strip().rstrip(".!?")):
        return False                                       # only a request with the wake phrase, and never one that trails off
    plain = normalize(trim_chatter(tidy_heard(words)))
    if tidy.sure(plain):
        return False                                       # "clean up my desktop": more often follows ("...and put everything into a folder")
    if len(plain.split()) > 12 or len(clauses(plain)) > 1:
        return False                                       # long or several steps: give them the full pause
    return bool(local_key(plain) or everyday.whole(plain) or OUR_SLIDE_N.match(plain) or any(rx.match(plain) for rx, _ in OUR_SLIDES)
                or OUR_SLIDE_DEL.match(plain) or OUR_SHOW_BACK.match(plain) or OUR_SLIDE_READ.match(plain) or OUR_READ_SCROLL.match(plain)
                or OUR_SCROLL_PACE.match(plain) or jiggle_wanted(plain)[0] or OUR_JIGGLE_OFF.match(plain) or OUR_EYES_ON.match(plain) or OUR_EYES_OFF.match(plain) or DICT_ASK.match(plain)
                or (OUR_OPEN.match(plain) and apps.find(OUR_OPEN.match(plain).group(2))) or SHORT_QUESTION.match(plain)
                or OUR_BUBBLE_SIZE.match(plain) or OUR_BUBBLE_HOME.match(plain))


# Paused or muted, the one thing it listens for: come back. Said with the name, or on its own (it is specific enough).
_BACK = re.compile(r"^(?:please )?(?:(?:un|on|and|a|i'?m|im)[ -]?(?:mute[ds]?|pause[ds]?)|resume|carry on|keep going|go on|continue|wake up|start (?:again|listening)|"
                   r"listen(?: again| up)?|you can (?:go|listen|go again|listen again|start again)|i'?m back|come back|(?:turn|switch|put) (?:the |your )?(?:mic|microphone)(?: back)? on|"
                   r"(?:turn|switch) (?:the |your )?(?:mic|microphone) on again|(?:un|on)[ -]?mute (?:the )?(?:mic|microphone))"
                   r"(?: (?:yourself|now|please|bubbl|bubble|bubbles|free ?fall))*$", re.I)
_NAME_ONLY = re.compile(r"^\W*(?:(?:hey|he|hi|a|ok|okay|o\.k\.)[,.!]?\s+)?(?:bubbl|bubble|bubbles|bubba|free ?fall)\b[,.!?]*\s*", re.I)


def wake_back(heard):
    """While paused or muted: is this "come back" ("Hey Bubbl, unmute", "He bubbles. Unpause.", "resume", "turn the mic
    back on")? Returns "back" or None. Everything else stays unheard (2026-12-18: paused could not be undone by voice)."""
    import voice
    t = (heard or "").strip()
    said, woke = voice.strip_wake(t)
    if not woke:
        m = _NAME_ONLY.match(t)
        said = t[m.end():] if m else t
    said = said.strip().rstrip(".!?, ").lower()                   # not normalize(): it turns "you can go" into "go"
    said = re.sub(r"\s+", " ", re.sub(r"[,.!?]", " ", said)).strip()
    return "back" if said and _BACK.match(said) else None


def mine_unnamed(heard):
    """Said without the name, but plainly about Bubbl's own things ("open your test pad", "open the settings"): worth a
    quiet "Did you mean me? Say yes." It is never done without the yes (2026-12-18: "Open your test pad." went unheard)."""
    t = normalize(tidy_heard(heard or "")).strip().rstrip(".!?").strip()
    return t if t and len(t.split()) <= 8 and any(rx.match(t) for rx in (OUR_TESTPAD_OPEN, OUR_TESTPAD_CLOSE, OUR_SETTINGS, OUR_FAQ, OUR_BUBBLE_SIZE, OUR_BUBBLE_HOME)) else ""


# Everyday questions it answers on this PC: worth the same quiet hint when said without the name (2026-12-20: "what's three
# plus three", asked three times after the awake window had closed, got nothing at all).
QUICK_RULES = {"time", "time-in", "date", "month", "year", "tomorrow", "days-until", "day-of-date", "weather", "weather-city", "tip",
               "percent", "convert", "square-root", "calc"}
_QUICK_Q = re.compile(r"^(?:what(?:'s| is| are)|who(?:'s| is| was)|how (?:tall|far|old|big|many|much|long)|when (?:is|was|did)|where is)\b", re.I)


def addressed(heard, ptt=False, name_known=False):
    """(the request, said to Bubbl?) for something heard. Push to talk: all of it. Otherwise the wake phrase decides, except that
    with "Hey Bubbl or hold Ctrl" anything said with the key held is for Bubbl too, no name needed (2026-12-20)."""
    import voice
    keyed = bool(getattr(heard, "keyed", False))
    heard = unglue(heard)
    if ptt:
        return heard, True
    cmd, woke = voice.strip_wake(heard, name=name_known)
    if keyed and not woke:
        return (voice.strip_wake(heard, name=True)[0] or heard), True
    return cmd, woke


def quick_unnamed(heard):
    """Said without the name: a short everyday question Bubbl answers by itself (a sum, the time, the weather, a quick
    look-up). Returns the request, or ''. Only ever a hint; nothing is done without a yes."""
    t = tidy_heard(heard or "").strip().rstrip(".!?").strip()
    if not t or not (2 <= len(t.split()) <= 10):
        return ""
    # "So it's three plus three": "what's" said quickly comes out as "so it's" or "let's" (the 2026-12-20 recording). Only for the
    # hint, which then offers the request as "what's ..."; nothing is done without the yes.
    alt = re.sub(r"^(?:(?:so|and|okay|ok|um|uh|well)[,\s]+)*(?:it'?s|it is|let'?s)\s+", "what's ", t, flags=re.I)
    try:
        for c in ((t, alt) if alt != t else (t,)):
            m = common.match(c)
            if m and m[0] in QUICK_RULES:
                return c
        import lookup
        if len(t.split()) <= 8 and _QUICK_Q.match(t) and lookup.wants(t):
            return t
    except Exception:
        pass
    return ""


def heard_as_request(heard):
    """Said without the name while the conversation is open: is it a real request Bubbl does by itself (a command, a
    built-in question, a note, an edit)? Room chatter is not (2026-12-18 hand test)."""
    import voice, quicknotes, edits
    t = tidy_heard(heard or "").strip()
    plain = t.rstrip(".!?")
    if not plain:
        return False
    try:
        return bool(voice.COMMANDISH.match(t) or schedule.mine(t) or tidy.sure(t) or known_whole("hey bubbl " + t) or mycity.said(t)[1] == "sure" or (helpkind.default_in(t) and re.search(r"\bdefault\b", t, re.I)) or quicknotes.parse(plain)[0] or edits.parse(plain)[0] or OUR_NEW_NOTE.match(plain)
                    or (time.time() - common.YT_JOKE[0] < 120 and common.REALLY.fullmatch(plain)))      # "no really", right after the YouTuber joke
    except Exception:
        return bool(voice.COMMANDISH.match(t))


def sounds_finished(text, late=False):
    """Heard so far, at the first short pause: is it a finished request? Either one Bubbl knows by heart (known_whole), or
    a short one with the wake phrase that the recogniser closed with a full stop or question mark and that does not trail
    off ("Hey Bubbl, compose a new message."). Then it is acted on after a third of a second instead of the full pause.
    Measured on his recordings (2026-12-18): the full pause was 1.2-1.5 s of every request's wait."""
    if known_whole(text):
        return True
    import voice
    words, woke = voice.strip_wake(text or "")
    w = words.strip()
    # "Hey Bubbl" on its own is NOT finished: people pause after the name ("Hey bubble, ... open my email"), and ending
    # there split his recorded requests in two (2026-12-18 replay). It waits the usual pause for the rest.
    if not woke or not w or not w.endswith((".", "?", "!")) or voice.UNFINISHED.search(w.rstrip(".!?")):
        return False
    n = len(w.rstrip(".!?").split()); sentences = len(re.findall(r"[.?!](?=\s|$)", w))
    if late:      # 0.6 s of quiet after a closed sentence: a longer request is finished too (up to 30 words, three sentences)
        return 2 <= n <= 30 and 1 <= sentences <= 3
    return 2 <= n <= 10 and sentences == 1     # one whole sentence: "Okay, bubble. What time?" yes, "Open Notepad. And then" no


# A short whole question ("what time is it", "how's the weather"): nothing more is coming, so no need to wait out the pause.
SHORT_QUESTION = re.compile(r"^(?:what|what's|whats|how|how's|who|who's|when|where|where's|which|is|are|do|does|can|could|will|should)\b(?:\s+\S+){2,7}$", re.I)


def local_key(plain):
    """(keys, times) for a request that is really just a key press, or None. "page down three times" is the key, three times."""
    hit = next(((combo, times) for rx, combo, times in OUR_KEYS if rx.match(plain)), None)
    if hit:
        return hit
    m = re.match(r"^(.+?),? (\d+|once|twice|two|three|four|five|six|seven|eight|nine|ten) (?:more )?times?$", plain, re.I)
    if m:
        base = next(((combo, times) for rx, combo, times in OUR_KEYS if rx.match(m.group(1))), None)
        if base:
            n = int(m.group(2)) if m.group(2).isdigit() else {"once": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}[m.group(2).lower()]
            return base[0], min(30, base[1] * n)
    return None


OUR_MAP = re.compile(r"^(?:map|survey|catalog(?:ue)?|document|inventory)(?: out)? (?:all (?:of )?)?(?:the |this |my )?(.*?)(?: app| window| program| screens?)?$"
                     r"|^(?:click|go) through (?:all |every |each (?:of )?)?(?:the |this |its )?(?:windows|tabs|tiles|screens|pages)(?: (?:in|of|on) (?:the |this |my )?(.+?))?(?: app| window)?(?: and .*)?$", re.I)
DICT = "\x00dictate:"
# A request to start dictating, with or without an app named. Group 1 is whatever follows "in / into / to".
_LEAD = r"(?:(?:can|could|would|will) you |please |i(?: would|'d)? (?:want|like|need)(?: you)? to |let me |let'?s |go ahead and |just |start |now )*"
_WHAT = r"(?: (?:something|some text|some words|this|that|it|the following(?: text)?|a (?:message|note|prompt)|what(?:ever)? i(?:'m| am)? say(?:ing)?|what i say|my words|for me|directly|straight|right))*"
DICT_ASK = re.compile(r"^" + _LEAD + r"(?:type|typing|write|dictate|dictation|transcribe|enter|put|take (?:down|dictation)|jot down)" + _WHAT +
                      r"(?: (?:in|into|to|on|inside|at) (?:the |my |a )?(.{2,40}?))?" + r"(?: for me| please| now)*$", re.I)
DICT_TRIM = re.compile(r"(?:'s)?\s*\b(?:chat ?box|prompt ?box|text ?box|message ?box|search ?box|input ?box|prompt|chat|box|window|app|field|input|for me|please|now)\b", re.I)
_SEND = (r"(?:(?:ok(?:ay)?,? |and |then |now |go ahead and |please |just )*(?:send(?: it| that| this| now| the (?:message|text|prompt|e-?mail|reply|note))?(?: now| please| off)?"
         r"|hit send|press send|submit(?: it| that)?|hit enter|press enter))")
DICT_SEND = re.compile(r"^" + _SEND + r"(?:[\s.,!?]+" + _SEND + r")*$", re.I)
# The same, said at the end of what was dictated, as its own sentence: "...two great additions. Send. Send the message."
DICT_TAIL = re.compile(r"^(.*?[.!?])\s+(" + _SEND + r"(?:[\s.,!?]+" + _SEND + r")*)[\s.!?]*$", re.I | re.S)
# Said at the very end of what was dictated into a chat box (or on its own just after), these send it, no wake phrase and no
# punctuation needed: "send message", "end of message", "prompt now", "Bubbl enter", "Bubbl send", "Bubbl click send" (2026-12-20).
_SAYSEND = r"(?:send (?:the |my |this )?message|end of (?:the )?message|prompt now|(?:hey,? )?bubb?(?:le|l)[,.]? (?:enter|send|click send|press send|press enter|hit send|hit enter))"
DICT_SAYSEND_ALONE = re.compile(r"^(?:" + _SAYSEND + r"|enter|click send)[\s.!?]*$", re.I)       # "Bubbl, enter" arrives as "enter" once the name is taken off
DICT_SAYSEND_TAIL = re.compile(r"^(.*?\S)[\s,.!?]+" + _SAYSEND + r"[\s.!?]*$", re.I | re.S)
DICT_HOLD = re.compile(r"^(?:wait|hold on|hang on|not yet|don'?t send(?: it| yet)?|one sec(?:ond)?|give me a (?:sec(?:ond)?|minute))$", re.I)
AUTO_SEND = "\x03auto-send"
# Places where a message costs money or goes to someone's inbox. Here nothing is ever sent without a spoken yes.
CAREFUL_PLACES = re.compile(r"outlook|gmail|thunderbird|\bmail\b|e-?mail|inbox|compose|new message|checkout|\bcart\b|basket|payment|\bpay\b|purchase|place (?:your )?order|"
                            r"amazon|ebay|etsy|paypal|venmo|\bbank|invoice|billing", re.I)
CHAT_PLACES = re.compile(r"claude|chatgpt|copilot|gemini|slack|teams|discord|whatsapp|messenger|telegram|signal|\bchat\b|prompt|message|reply|ask ", re.I)
# Punctuation said out loud while dictating, the way Windows' own dictation takes it: "Hi Sam comma see you at three period".
_MARKS = [(r"new paragraph", "\n\n"), (r"new line|next line|line break", "\n"), (r"question mark", "?"), (r"exclamation (?:mark|point)", "!"),
          (r"(?:full stop|period)(?=[ .,]*$|[ .,]+(?:new line|new paragraph|next line)\b)", "."), (r"comma", ","), (r"semi-? ?colon", ";"), (r"colon", ":"), (r"open (?:quote|quotes|quotation marks?)", " \u201c"),
          (r"(?:close|end) (?:quote|quotes|quotation marks?)", "\u201d"), (r"open (?:bracket|paren(?:thesis)?)", " ("), (r"close (?:bracket|paren(?:thesis)?)", ")"),
          (r"em dash", "\u2014"), (r"en dash", "\u2013"), (r"dash", " -"), (r"hyphen", "-"), (r"ellipsis|dot dot dot", "..."), (r"apostrophe", "'")]
_MARK_RX = re.compile(r"[ ,.]*\b(" + "|".join(p for p, _ in _MARKS) + r")\b[.,!?]?", re.I)

def spoken_marks(text):
    """"Hi Sam comma see you at three period" -> "Hi Sam, see you at three." Leaves alone text with no spoken marks in it."""
    if not _MARK_RX.search(text or ""):
        return text
    def one(m):
        word = m.group(1).lower()
        return next(mark for p, mark in _MARKS if re.fullmatch(p, word, re.I))
    out = _MARK_RX.sub(one, text)
    out = re.sub(r"[ \t]+([,.;:!?)\u201d])", r"\1", out)                       # no space before a mark
    out = re.sub(r"([,;:])(?=[^\s\d])", r"\1 ", out)                            # one after a comma
    out = re.sub(r"([.!?])[ \t]*(?=[A-Za-z])", r"\1 ", out)
    out = re.sub(r"([.!?]\s+|\n\s*)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)   # a capital after a full stop or a new line
    out = re.sub(r"[ \t]*\n[ \t]*", "\n", out)
    out = re.sub(r"([\u201c(])[ \t]+", r"\1", out)                              # no space just inside an opening quote or bracket
    out = re.sub(r"([.?!,;:])\1+", r"\1", out)
    return out.strip(" ")

DICT_HINT = 'Dictating.  Say "Hey Bubbl" or press X to stop.'
# "Open Notepad, I want to dictate something": do the first part, then listen. Words after "so type, ..." are the first thing typed.
DICT_WISH = re.compile(r"^(.+?)[\s,.;?!]+(?:and |then |so |because |cause )*(?:i(?:'d| would)? (?:want|like|need)(?: you)? to|let me|i'?m (?:going to|gonna)|i am going to|i wanna|i want to"
                       r"|so (?:that )?i (?:can|could)|(?:so )?(?:that )?i can|for me to|to let me) (?:start |begin |go ahead and )?"
                       r"(?:dictate|dictating|transcribe|transcribing|type|typing|write|writing|talk|talking)(?: down| out)?(?: and (?:talk|talking|type|typing|dictate|dictating|speak|speaking))?"
                       r"(?: (?:something|some (?:text|notes|ideas|things|stuff)|a (?:new )?(?:note|message|letter|script)|it|this|that))?(?: (?:in|into|to) (?:it|there|that|this|the notepad|notepad))?(?: (?:in|on) (?:the |my )?(?:notepad|word|wordpad|docs|google docs|it|there))?"
                       r"(?:[\s,.;?!]+(?:so |and |now )*(?:write|type|jot|note)(?: down| out)?[\s,:]+(.+))?[.!?]*$", re.I)
DICT_AND = re.compile(r"^(.+?)[\s,]+(?:and |then )+(?:let me |start |begin |go ahead and )?(?:dictate|dictating|take (?:a )?dictation|transcribe)(?: (?:a |an |some )?(?:new )?(?:note|message|letter|something|text|notes|stuff))?"
                      r"(?: (?:in|into|on) (?:it|there|that|this|the notepad|notepad|word|the document))?()[.!?]*$", re.I)      # "open Notepad and dictate a new note"
DICT_DONE = re.compile(r"^(?:done|i'?m done|that'?s (?:all|it)|(?:stop|end|finish) (?:typing|dictating|dictation)|dictation off|never ?mind|cancel)$", re.I)
DICT_SCRATCH = re.compile(r"^(?:scratch that|undo that|delete that|take that back|not that|no,? wait)$", re.I)
DICT_CLEAR = re.compile(r"^(?:clear (?:it|that|the box|everything)|start over|delete (?:it all|everything))$", re.I)
DICT_FIX = re.compile(r"^(?:fix (?:that|it|this|the (?:typos?|wording|mistakes?))|clean (?:that|it) up|correct (?:that|it|this))$", re.I)
OUR_USAGE = re.compile(r"^(?:show (?:me )?(?:my |the )?(?:token )?(?:usage|use)|(?:token|tokens) (?:usage|use|used)|how many tokens (?:have i used|did (?:that|you) use|have you used)(?: today)?"
                       r"|how much (?:have i spent|did that cost|has (?:this|that) cost)(?: today)?|what(?: did|'s| has) (?:that|this|it) cost)$", re.I)
OUR_LINK = re.compile(r"^(?:are you connected|test (?:the |your |my )?(?:connection|key|model|brain|a ?i)|check (?:the |your |my )?(?:connection|key|model)|which model are you using"
                      r"|is (?:the |your |my )?(?:key|model|a ?i|brain) (?:working|connected|on board))$", re.I)
OUR_SPOT_CLEAR = re.compile(r"^(?:clear|remove|hide|close|stop|dismiss|turn off) (?:the |that |this )?(?:highlight\w*|spotlight|diagram|callouts?|explanation|pointers?)$|^clear that$", re.I)
# Things Windows already has a key for. Said in plain words, they are just that key.
OUR_SCREENS = ((re.compile(r"^(?:cast|open cast|cast (?:my |the |this )?screen|cast to .+|connect to (?:a |the |my )?(?:wireless )?(?:display|tv|screen|projector))$", re.I), "win+k", "Cast is open. Pick a screen."),
               (re.compile(r"^(?:project|open project|projection (?:menu|settings)|(?:extend|duplicate|mirror) (?:my |the |this )?(?:display|screen)s?|second screen(?: only)?|pc screen only)$", re.I), "win+p", "Projection choices are open."),
               (re.compile(r"^(?:move|send|put|throw) (?:this|it|that|the window|this window)(?: over)? (?:to|on|onto) (?:the |my )?(?:other|next|second|right) (?:screen|monitor|display)$", re.I), "win+shift+right", "Moved to the other screen."),
               (re.compile(r"^(?:move|send|put|throw) (?:this|it|that|the window|this window)(?: over)? (?:to|on|onto) (?:the |my )?(?:previous|first|left|main) (?:screen|monitor|display)$", re.I), "win+shift+left", "Moved it back."))
READISH = re.compile(r"\b(?:read (?:me |out |this|that|the)|summar\w*|what does (?:this|that|it) say|explain (?:this|that)|gist|tldr|key points?|main points?)", re.I)   # asks for the words on the page
QUESTION = re.compile(r"^(?:what|which|who|how many|how much|is there|are there|do i|did i|list|read|tell me|show me what)\b", re.I)
VERB = r"(?:click|press|hit|tap|type|write|scroll|open|close|select|choose|find|read|list|tell|what|which|how|is|are|do)"
OUR_CLOSE = re.compile(r"^close (?:the |that )?(?:menu|bubble|settings|faq|help)$", re.I)
# Bubbl's own practice window (tests/test_pad.py): a safe place to try clicking, typing and the lens.
_PAD = r"(?:the |your |my |bubbl'?s |bubble'?s |a )?(?:test|practi[cs]e) ?pad(?: window)?"
OUR_TESTPAD_OPEN = re.compile(r"^(?:open|bring up|show(?: me)?|launch|start|pull up|get|give me|put up)(?: up)? " + _PAD + r"$", re.I)
OUR_TESTPAD_CLOSE = re.compile(r"^(?:close|hide|shut|get rid of|put away|dismiss) " + _PAD + r"$", re.I)

# Said when you grab the mouse mid-task and Bubbl backs off.
YIELD_LINES = ["Do your thang.", "All yours, captain.", "You drive, I'll float.", "Hands off. Got it.", "Your mouse, your rules.",
               "Take the wheel.", "Backing off the bubble way.", "I'll just float over here.", "Tag, you're it.", "Carry on, I'm only a bubble.", "Bubble out."]


def unprotect(hexed):
    """Read back a secret the bubble menu stored (Windows DPAPI: only this Windows account can)."""
    try:
        return P.unprotect_secret(hexed)
    except (ValueError, OSError, NotImplementedError):
        return ""


SETTINGS_FROZEN = False   # a dry run (tests, the request batteries) changes nothing on disk, settings included

def same_thing(a, b):
    """Could these two names be one app said two ways? ("Bamboo Labs Studio", "Bambu Studio"). A shared long word, or close spelling."""
    import difflib
    wa = {w for w in re.findall(r"[a-z0-9]{4,}", a.lower())}; wb = {w for w in re.findall(r"[a-z0-9]{4,}", b.lower())}
    return bool(wa & wb) or difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.6


def learn_name(heard, works):
    """Remember that this person calls an app by another name, for good (settings: learned_names)."""
    key = " ".join("".join(ch if ch.isalnum() or ch in "+." else " " for ch in heard.lower()).split())
    if not key or len(key) > 40:
        return
    apps.LEARNED[key] = works
    names = dict(load_settings().get("learned_names", {})); names[key] = works
    save_settings({"learned_names": dict(list(names.items())[-200:])})
    print(f"   (learned: '{key}' means {works})")


def save_settings(changes):
    if SETTINGS_FROZEN:
        return
    settingsfile.update(SETTINGS_FILE, changes)

creator.save = prompter.save = save_settings; creator.load = prompter.load = lambda: load_settings()       # video notes and the prompter
sight.save = save_settings          # the seeing commands remember the camera answer and the eye map
pages.load = lambda: load_settings(); pages.save = save_settings; timers.ELSEWHERE = pages.on_timer
webcam.save = save_settings         # and so does the webcam window


USAGE_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "usage.json")


TIMING_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "timing.json")


def load_settings():
    return settingsfile.load(SETTINGS_FILE)


FOLLOW_UP = 10.0   # seconds after a command during which a follow-up that sounds like a command needs no wake phrase
OPEN_FOR = 60.0    # with "stay open" on, seconds after each exchange during which anything said is taken as meant for Bubbl
DWELL = 0.6   # seconds the lens sits on a target before the click, so you can say "stop" or move the mouse
# Awake and asleep (2026-12-19): after the wake phrase Bubbl stays awake for a few minutes and takes real requests
# without it; then it sleeps until it hears its name. "stay awake for 20 minutes", "go to sleep".
AWAKE_DEFAULT = 5
_NUMS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "sixty": 60, "half an": 30}
OUR_AWAKE = re.compile(r"^(?:please )?(?:(?:stay|keep|be) (?:awake|listening|on|open)|wake(?: up)?|are you (?:awake|there|up|listening))(?: for (?P<n>\d{1,2}|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty(?: five)?|fifty|sixty|half an) ?(?P<u>minutes?|mins?|hours?|hour))?(?: please)?$", re.I)
OUR_SLEEP = re.compile(r"^(?:please )?(?:go to sleep|go back to sleep|sleep|time to sleep|you can (?:go to )?sleep|stop listening(?: for now)?|nap)(?: now| please)?$", re.I)


def awake_minutes(cfg=None):
    """Minutes Bubbl stays awake after the wake phrase (0 = always say it). "Stay open for follow-ups" off means 0."""
    cfg = cfg if cfg is not None else load_settings()
    if "awake_minutes" not in cfg:
        return AWAKE_DEFAULT if cfg.get("stay_open", True) else 0
    try:
        return max(0, min(60, int(cfg.get("awake_minutes"))))
    except (TypeError, ValueError):
        return AWAKE_DEFAULT


def awake_for_said(text):
    """"stay awake for 20 minutes" -> 20; "stay awake" -> None (the usual time); not that -> False."""
    m = OUR_AWAKE.match((text or "").strip().rstrip(".!?"))
    if not m:
        return False
    if not m.group("n"):
        return None
    n = m.group("n").lower(); k = int(n) if n.isdigit() else _NUMS.get(n, 5)
    if n == "half an":
        return 30
    return max(1, min(60, k * (60 if (m.group("u") or "").lower().startswith("h") else 1)))


OUR_HUSH = re.compile(r"^(?:that'?s all|that is all|never ?mind|thanks?(?: you)?,? that'?s all|stop listening|go to sleep|i'?m done|we'?re done)$", re.I)
# What this PC already has open for the common kinds of job, so a model does not go hunting or start a second mail app.
KINDS = (("Email", ("outlook", "gmail", "thunderbird", "proton mail", "yahoo mail")), ("Browser", ("chrome", "edge", "firefox", "brave", "opera")),
         ("Chat", ("claude", "chatgpt", "slack", "teams", "discord", "whatsapp", "messenger")), ("Music", ("spotify", "youtube music", "apple music")),
         ("Documents", ("word", "google docs", "notepad", "excel", "sheets", "powerpoint", "onenote")), ("3D and printing", ("brepcode", "bambu", "blender", "orca", "fusion")),
         ("Calendar", ("calendar",)), ("Files", ("file explorer",)))


HERE = os.path.dirname(os.path.abspath(__file__))
SESSIONS = os.path.join(HERE, "sessions")      # where request recordings go (never committed)


# "Flag that": the person marks the last thing as wrong, in a word or two, without leaving what they are doing.
OUR_FLAG = re.compile(r"^(?:flag|mark|log|note|report)(?: that| this| it| a| the)?(?: (?:as )?(?:a |an )?(?:problem|bug|issue|mistake|wrong))?(?:[\s,:.]+(.*))?$|^that(?: was|'s| is) (?:wrong|not right|a (?:bug|mistake|problem))(?:[\s,:.]+(.*))?$", re.I)


SAID_IT = re.compile(r"^(?:(?:you|it) (?:missed|skipped|left out|dropped|didn'?t (?:get|type|catch))\b.*|"
                     r"(?:(?:can|could) you )?(?:please )?(?:type|write|add|put|enter|fill in|paste)(?: out| in| down)? (?:(?:all|everything|the rest|the part|the bit)(?: of)? )?(?:what|that|which) (?:i|you)(?:'ve| have)?(?: just| already)? (?:said|missed|told you|dictated|skipped)(?: (?:before|earlier|just now|a (?:second|minute|moment) ago))?(?: (?:in|into|to|on) (?:the |my |this |that )?(.+?))?|"
                     r"(?:(?:can|could) you )?(?:please )?(?:type|write|add|put)(?: in| out)? (?:the rest|the last thing i said|the last part|what you missed|the part you missed|the missing part)(?: of (?:it|that|what i said))?(?: (?:in|into|to|on) (?:the |my |this |that )?(.+?))?|"
                     r"(?:type|write|add|put) that(?: out| in| down| too| as well)?)$", re.I)
ORDER = re.compile(r"^(?:(?:hey|ok(?:ay)?),? ?(?:free ?fall|bubbl|bubble)|(?:can|could|would|will) you|please|open|close|click|press|scroll|switch|delete|undo|stop|send|save|select|copy|paste|minimi[sz]e|maximi[sz]e|new line|flag|mute|go to|show me|what|where|how)\b", re.I)

# ---- cleaning up what was heard, before anything tries to act on it
_JUNK_TAIL = re.compile(r"(?:\s+\d{1,2}){2,}[.\s]*$"                                                                  # "scroll down a bit. 8 9 8": numbers the recogniser makes of silence
                        r"|(?<=[.?!])\s+(?:no|green|yeah|okay|please|stop|go ahead|thank you(?: very much)?|thanks|bye|you)[.!]*\s*$"   # a stray word after the sentence was over
                        r"|\b(\w+)[.!?,]\s+\1[.!?]*\s*$", re.I)                                                         # the last word said twice: "on screen. screen."
# What the recogniser keeps getting wrong, heard live (sessions 2026-12-16 and 12-17). Word for word, so nothing else is touched.
MISHEARD = [(re.compile(r"\b(?:b?rep|prep|brap|bret|brett|bread) ?code\b", re.I), "BREPcode"),
            (re.compile(r"\bbamboo labs? studio\b|\bbambu labs studio\b", re.I), "Bambu Studio"),
            (re.compile(r"^(?:pace|paced|paste|pays|pastes?) clips? (?:too|to|two)\b", re.I), "paste clip 2"),            # "paste clip 2", heard as "Pace Clip too"
            (re.compile(r"^(?:pace|paced|pays) clip\b", re.I), "paste clip"),
            (re.compile(r"\bpass(?: the|a)? timer\b", re.I), "pasta timer"),                                           # "pasta timer", heard as "pass the timer"
            (re.compile(r"^(?:okay,? )?(?:free free fault|free fault|re-?fault|default)(?=,)", re.I), "FreeFall")]     # the name at the start, misheard
# Glue at the start of a request, carried over from the last one: "then click Save", "and open Notepad", "okay, so close it" (2026-12-18 hand test)
_GLUE = re.compile(r"^(?:(?:and then|and|then|so|okay|ok|alright|all right|also|well|um+|uh+|uhm|erm)[,.]?\s+)+(?=\w)", re.I)
# "close" heard as "closed" / "closes" / "clothes": "closed notepad" (2026-12-18 hand test). Not "closed captions".
_CLOSED = re.compile(r"^(?:closed|closes|clothes|clothe)\b(?!\s+caption)", re.I)
_UMS = re.compile(r"(?:,\s*|(?<=\s))(?:um+|uh+|uhm|erm)[,.]?\s+", re.I)       # "open up um Bamboo Studio": a filler in the middle, not only at the start


def simple_words(text):
    """Simple replies: the first sentence of a reply, plus the question at the end if it asks one."""
    parts = [p for p in split_sentences(text.strip()) if p.strip()]
    if len(parts) <= 1:
        return text
    out = parts[0]
    if parts[-1].rstrip().endswith("?") and parts[-1] != parts[0]:
        out += " " + parts[-1]
    return out


def split_sentences(text):
    """Sentences, without breaking after "vs." or "e.g.": "open the Brep vs. SDF Shaders PowerPoint" is one request."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = []
    for p in parts:
        if out and re.search(r"\b(?:vs|v|e\.g|i\.e|etc|mr|mrs|ms|dr|st|no|ver|approx)\.$", out[-1], re.I):
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def brep_in_front():
    """Is BREPcode the window in front? Some words mean something else there ("make the tip a cone" is a model edit)."""
    try:
        return "brepcode" in screen.window_title(screen.foreground_window()).lower().replace(" ", "")
    except Exception:
        return False


_DOT_EXT = re.compile(r"\b(\w[\w-]*) dot (bat|cmd|exe|ps1|py|txt|md|pdf|png|jpe?g|gif|docx?|xlsx?|pptx?|csv|json|html?|zip|stl|3mf|mp4|mp3|wav)\b", re.I)


def _save_recording(reloading):
    """A screen recording that would end with this copy of Bubbl is saved first (screenrec.py). Never stops a reload or a quit."""
    try:
        return screenrec.before_exit(reloading)
    except Exception as e:
        return f"could not be saved ({e})"


@links.whole
def tidy_heard(text):
    """What was heard without the bits the recogniser invents over the silence at the end, the ums in the middle,
    and the names it keeps mishearing."""
    text = (text or "").strip()
    text = re.sub(r"\s{2,}", " ", _UMS.sub(" ", text))
    text = _CLOSED.sub("close", _GLUE.sub("", text))
    for rx, right in MISHEARD:
        text = rx.sub(right, text)
    text = _DOT_EXT.sub(r"\1.\2", text)                   # "stage dot bat" -> "stage.bat" (2026-12-20)
    if re.search(r"\b[\w-]{3,}\.(?:com|org|net|io|dev|app|ai|co|me|us)\b", text):
        try:                    # "go to randotechner.com": put a misheard address right before anything, a model included, sees it (2026-12-17)
            text = re.sub(r"\b[\w-]{3,}\.(?:com|org|net|io|dev|app|ai|co|me|us)\b", lambda m: fix_host(m.group(0).lower()), text)
        except Exception:
            pass
    for _ in range(4):
        new = _JUNK_TAIL.sub(lambda m: (m.group(1) + ".") if m.group(1) else "", text).strip()
        if new == text or len(new.split()) < 2:
            break
        text = new
    return text

_ASK = re.compile(r"^(?:(?:so|and|now|ok(?:ay)?|then|but|well)[, ]+)*(?:(?:can|could|would|will) you\b|please\b|i (?:want|need) you to\b|i(?:'d| would) like you to\b)", re.I)
_PRAISE = re.compile(r"^(?:(?:oh[, ]+)?(?:ok(?:ay)?|great|wonderful|perfect|awesome|cool|nice|good|excellent|thanks|thank you|all ?right|hm+|that(?:'s| is| looks)(?: really| pretty)? (?:great|good|cool|nice))[,.!]*\s+)+(?=\S)", re.I)
def trim_chatter(text):
    """People talk round a request: "Great, that looks good. Can you go to the last slide?" The request is the part that matters."""
    text = text.strip()
    parts = split_sentences(text)
    if len(parts) > 1 and not _ASK.match(parts[0]):
        for i in range(1, len(parts)):
            if _ASK.match(parts[i]):
                text = " ".join(parts[i:]); break
    text = _PRAISE.sub("", text)
    m = re.match(r"^(?:i (?:don'?t|do not|really|just|hate|can'?t|cannot|never)|this (?:is|looks)|that (?:is|looks)|it(?:'s| is| looks))\b[^,.;]*[,;]\s+(.+)$", text, re.I)
    if m and (COMMANDISH.match(m.group(1)) or _ASK.match(m.group(1))):          # "I don't like this slide, delete it": the reason, then the request
        text = m.group(1)
    m = re.match(r"^((?:[\w'-]+[,]?\s+){1,4}?)((?:can|could|would|will) you\b.*)$", text, re.I)        # "Rigcad, can you bring up the Rigcad page"
    if m and not COMMANDISH.match(m.group(1)) and not voice_commandish(m.group(1)):
        text = m.group(2)
    return text

def voice_commandish(text):
    import voice
    return bool(voice.COMMANDISH.match(text))

# ---- things said in front of a presentation, a page or a shape, all done on the PC
SLIDE_SAID = re.compile(r"\b(?:end|start|beginning) of (?:the|this|my) (?:presentation|slide ?show|deck|slides)\b|\b(?:next|previous|last|first) slide\b|\bback a slide\b|^\W*(?:next|back|go back|previous|go on|continue)\W*$|\bslide (?:number )?\d{1,3}\b", re.I)
OUR_SLIDE_DEL = re.compile(r"^(?:(?:exit|leave|close|end|stop|get out of)(?: the| this)? (?:presentation|slide ?show|show|presenter)(?: mode| view)?,? (?:and |then )+)?(?:delete|remove|get rid of|cut|drop|take out|lose)(?: this| that| the| the current| it)(?: (?:slide|one|page))?(?: (?:from|out of|in) (?:the |this |my )?(?:slide ?show|presentation|deck|powerpoint))?$", re.I)
OUR_SHOW_BACK = re.compile(r"^(?:(?:go|get|switch|head|take me|bring me)(?: right)? )?back to (?:the |my )?(?:presentation|slide ?show|slides|deck|powerpoint)$"
                           r"|^(?:pull|bring|put|get|show)(?: me)?(?: back)?(?: up)? (?:the |my )?(?:presentation|slide ?show|powerpoint|slides|deck)(?: back)?(?: up)?(?: (?:again|(?:to fill|filling|full|on) (?:the |my )?screen|full ?screen))*$", re.I)
OUR_SLIDE_READ = re.compile(r"^read(?: me)?(?: out(?: ?loud)?| aloud)?(?: to me)?(?: what)? (?:this|the|that) (?:slide|page|screen)(?: says| has(?: on it)?)?(?: out(?: ?loud)?| aloud)?(?: to me)?$|^what does (?:this|the) slide say$", re.I)
OUR_POINT = re.compile(r"^(highlight|magnify|enlarge|blow up|zoom in on|zoom into|zoom in to|zoom on|close-? ?up (?:on|of)|spotlight|point (?:at|to|out)|show me where(?: it says)?|show me a close-? ?up of)(?: on)?(?: the| that| this)?(?: (?:section|part|bit|line|text|words?|box|area|place|button|heading|bullet|paragraph))?"
                       r"(?: (?:that says|that reads|which says|saying|called|labell?ed|named|about|with|for|of|where it says))?[\s,:]+['\"]?(.+?)['\"]?(?: (?:text|section|part|box|line|button|heading|bullet))?$", re.I)
_SOLID = r"(?:" + brepcode.SHAPES + r")"
OUR_SHAPE_PUT = re.compile(r"^(?:(?:put|display|pull up|bring up|give me|get me|draw|show|show me|i want to see|make (?:it|that)|change (?:it|that) to|switch (?:it|that) to|turn (?:it|that) into)(?: me)? )?(?:just |up |like )*(?:the shape of |a shape of |the shape |a 3d shape (?:of|like) |a 3d |3d shape (?:of|like) )?(?:a |an |the )?(.*?\b" + _SOLID + r"\b.*?)"
                           r"(?: shape| model)?(?: up)?(?: on(?: the| my)? screen)?(?: instead)?(?: for me)?$", re.I)


def window_words(hwnd):
    """Every line of text on the window as it looks right now, each with its words and where they are. Read once, reused until something changes."""
    import ocr
    w = _SEEN_WORDS.get(hwnd)
    if w and time.time() - w[0] < 8 and w[1] == hands.ACTS[0]:
        return w[2]
    acts = hands.ACTS[0]
    try:
        lines = ocr.read_rect(screen._window_rect(hwnd), max_lines=400)
    except Exception:
        lines = []
    _SEEN_WORDS[hwnd] = (time.time(), acts, lines)
    return lines


OUR_READ_SCROLL = re.compile(r"^(?:(?:slowly|gently|keep|start|auto(?:matically)?|just|continue|please|go on|carry on)(?: on)? )*(?:scroll|scrolling|move)(?: the (?:page|screen|text|document|window))?(?: (?P<d>down|up))?"
                             r"(?: the (?:page|screen|text|document|window))?(?: (?:slowly|gently|very slowly|nice and slow|bit by bit|a line at a time|as i read|while i read|so (?:that )?i can (?:continue to |keep )?read(?:ing)?(?: (?:it|along|this|what'?s on (?:the|this) (?:page|screen)))?|for me to read|"
                             r"(?:and )?keep (?:going|scrolling)(?: (?:down|up))?|(?:un)?til\b.*|all the way(?: (?:down|up|through))?|through (?:it|the page|this)))*$"
                             r"|^(?:auto ?scroll|read along|scroll(?: it)? for me to read|let me read(?: this| it)?(?: as you scroll)?|scroll (?:it )?so i can read(?: it| this| along)?)$", re.I)
OUR_SCROLL_PACE = re.compile(r"^(?:(?:scroll )?(?P<f>faster|quicker|speed up|a bit faster)|(?:scroll )?(?P<s>slower|slow down|a bit slower)|(?P<p>stop scrolling|pause|hold on|wait|stop|that'?s (?:good|enough)))$", re.I)


# Scroll with your eyes: opt-in, the camera is used only while it is on, nothing is kept or sent (eyes.py).
_EYE = r"(?:eye ?(?:scroll(?:ing)?|track(?:ing|er)?|reading|control)|scroll(?:ing)? (?:with|by) (?:my )?eyes?|reading mode with (?:my )?eyes|(?:the )?camera scroll(?:ing)?)"
OUR_EYES_ON = re.compile(r"^(?:(?:can you |please |let'?s )*(?:turn on|switch on|start|enable|use|begin|activate|try)(?: the| my)? )?" + _EYE + r"(?: mode)?(?: on)?$|^(?:watch|use) my eyes(?: to scroll| for scrolling| and scroll)?$|^follow my eyes (?:to scroll|for scrolling|and scroll)$", re.I)       # plain "follow my eyes" is the lens following them (sight.py)
OUR_EYES_OFF = re.compile(r"^(?:(?:please )?(?:turn off|switch off|stop|disable|end|quit)(?: the| my)? )" + _EYE + r"(?: mode)?$|^" + _EYE + r"(?: mode)? off$|^stop (?:watching|following) my eyes$|^(?:turn off|switch off) (?:the |my )?camera$", re.I)
OUR_EYES_CAL = re.compile(r"^(?:re-? ?)?calibrat(?:e|ion)(?: (?:my |the )?(?:eyes|eye ?(?:scroll(?:ing)?|tracking)|camera))?(?: again)?$", re.I)
OUR_JIGGLE_ON = re.compile(r"^(?:(?:start|turn on|switch on|enable|begin|activate|go into|enter|use|do)(?: the| a| my)? )?(?:digital )?mouse ?jiggl(?:er|ing|e)(?: mode)?(?: on)?$"
                           r"|^(?:jiggle|wiggle) (?:the |my )?mouse(?: for me)?$|^keep (?:me|my status|my (?:slack|teams)|slack|teams)(?: status)? (?:green|active|available|online|awake)$"
                           r"|^(?:don'?t let|stop) (?:my )?(?:slack|teams|status|computer|pc|screen) (?:go(?:ing)? )?(?:idle|away|yellow|to sleep|asleep)$", re.I)
OUR_JIGGLE_OFF = re.compile(r"^(?:(?:stop|turn off|switch off|end|disable|exit|quit|leave|cancel)(?: the| my)? (?:digital )?(?:mouse ?jiggl(?:er|ing|e)(?: mode)?|jiggling|wiggling)|mouse ?jiggl(?:er|ing)(?: mode)? off|i'?m back)$", re.I)

_JIG_WORD = re.compile(r"\b(?:digital )?mouse ?jiggl(?:er|ing|e)\b|\b(?:jiggl|wiggl)\w* (?:the |my )?(?:mouse|pointer|cursor)\b|\bkeep (?:me|my status|my (?:slack|teams)(?: status)?|slack|teams)(?: status)? (?:green|active|available|online|awake)\b"
                       r"|\b(?:don'?t|do not) let (?:my )?(?:slack|teams|status|computer|pc|screen) go (?:idle|away|yellow|to sleep|asleep)\b", re.I)
_SPAN = re.compile(r"\bfor (?:the next |another |about |around )?(?P<n>\d+(?:\.\d+)?|an?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty five|forty-five|half an?)"
                   r"(?: and a half)? ?(?P<u>hours?|hrs?|minutes?|mins?)\b(?P<half> and a half)?", re.I)
_WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
            "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "forty-five": 45, "half a": 0.5, "half an": 0.5}


def jiggle_wanted(plain):
    """Is this a request to start mouse jiggler mode, said any way? (yes, minutes or None). "Open mouse jiggler mode and keep
    jiggling for the next two hours" -> (True, 120). Turning it off is OUR_JIGGLE_OFF's job and wins."""
    if OUR_JIGGLE_OFF.match(plain) or re.search(r"\b(?:stop|turn off|switch off|end|disable|cancel|quit)\b[^.?!]{0,20}\bjiggl", plain, re.I):
        return False, None
    if not (OUR_JIGGLE_ON.match(plain) or _JIG_WORD.search(plain)):
        return False, None
    if re.match(r"^\W*(?:what|how|why|does|do you|is|are|explain|tell me about|what'?s)\b", plain, re.I) and not re.search(r"\b(?:start|turn on|switch on|open|enable|keep|use|go into|put on|begin|activate|run)\b", plain, re.I):
        return False, None                                       # a question about the jiggler, not a request to run it
    m = _SPAN.search(plain)
    if not m:
        return True, None
    n = m.group("n").lower(); n = float(n) if n[0].isdigit() else _WORDNUM.get(n, 1)
    if m.group("half") or re.search(r" and a half", m.group(0), re.I):
        n += 0.5
    return True, n * (60 if m.group("u").lower().startswith("h") else 1)

JIGGLE_EVERY = 45.0     # seconds with nobody at the mouse before it is nudged: well inside the few minutes Slack and Teams wait before "away"


def slide_text():
    """The words on the slide being shown, straight from PowerPoint: title first, then each line. [] if it cannot be asked."""
    try:
        import pythoncom, win32com.client
        pythoncom.CoInitialize()
        app = win32com.client.GetActiveObject("PowerPoint.Application")
        slide = app.SlideShowWindows(1).View.Slide if app.SlideShowWindows.Count else app.ActiveWindow.View.Slide
        out = []
        for shape in slide.Shapes:
            if shape.HasTextFrame and shape.TextFrame.HasText:
                out += [line.strip() for line in re.split(r"[\r\n\x0b]+", shape.TextFrame.TextRange.Text) if line.strip()]
        return out
    except Exception:
        return []


def slide_delete():
    """Delete the slide being shown. In a running slide show that means leaving the show first, as a person would. Returns (ok, words to say)."""
    try:
        import pythoncom, win32com.client
        pythoncom.CoInitialize()
        app = win32com.client.GetActiveObject("PowerPoint.Application")
        if app.SlideShowWindows.Count:
            show = app.SlideShowWindows(1); pres = show.Presentation; n = show.View.Slide.SlideIndex
            show.View.Exit(); time.sleep(0.5)
        else:
            pres = app.ActivePresentation; n = app.ActiveWindow.View.Slide.SlideIndex
        total = pres.Slides.Count
        if total <= 1:
            return False, "That is the only slide, so I left it."
        pres.Slides(n).Delete(); time.sleep(0.2)
        try:
            app.ActiveWindow.View.GotoSlide(min(n, total - 1))
        except Exception:
            pass
        return True, f"Deleted slide {n}. {total - 1} left. Say undo to bring it back."
    except Exception as e:
        return False, f"I couldn't delete it: {str(e)[:80]}"


def watched_files():
    """The source files that make up Bubbl. If one changes while it is running in dev mode, it reloads."""
    files = [os.path.join(HERE, n) for n in os.listdir(HERE) if n.endswith(".py")]
    files.append(os.path.join(os.path.dirname(HERE), "magnifier.py"))
    for d in (os.path.join(HERE, "steer"), os.path.join(os.path.dirname(HERE), "mag")):     # the Steerer's parts, the lens windows
        files += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".py")] if os.path.isdir(d) else []
    return {f: os.path.getmtime(f) for f in files if os.path.exists(f)}


NOT_MINE = object()          # a stage of Steerer.handle passes a request on with this

from steer.speech import SpeechMixin
from steer.setup import SetupMixin
from steer.windows import WindowsMixin
from steer.numbers import NumbersMixin
from steer.mail import MailMixin
from steer.local import LocalMixin
from steer.tabs import TabsMixin
from steer.marking import MarksMixin
from steer.editing import EditingMixin
from steer.brep import BrepMixin
from steer.watching import WatchMixin
from steer.dictation import DictationMixin
from steer.models import ModelMixin
from steer.improve import ImproveMixin
from steer.routes import RoutesMixin


class Steerer(SpeechMixin, SetupMixin, WindowsMixin, MailMixin, TabsMixin, LocalMixin, MarksMixin, EditingMixin, BrepMixin, NumbersMixin,
              WatchMixin, DictationMixin, ModelMixin, ImproveMixin, RoutesMixin):
    """Bubbl's steerer: hears a request, works out where it goes (handle), and does it. Its parts are in steer/."""
    def __init__(self, args, listener=None, mouth=None):
        try:
            apps.LEARNED.update(load_settings().get("learned_names", {}))
        except Exception:
            pass
        self.args, self.listener, self.mouth = args, listener, mouth
        hands.DRY[0] = bool(getattr(args, "dry_run", False))     # practice mode: the hands themselves refuse to act (the net under every path)
        if getattr(args, "dry_run", False):
            global SETTINGS_FROZEN
            SETTINGS_FROZEN = True
        self.acted = False
        self.yielded = False
        self.forced = None       # window a command named, for the length of that command
        self.answer = None       # set while a yes/no is being waited for
        self.expect = None; self.read_prefix = ""      # a sentence asked for (setup): the read-along in the bubble
        self.setup_card = None                          # during setup: {"mic": ..., "title": ...}, so every answer shows in a card with the mic and a Skip button
        self.setup_skipped = False; self.voice_at = 0.0
        self.restart = False     # set after a kept self-improvement
        import collections
        self.history = collections.deque(maxlen=8)    # the last few things said and what was answered: the context a piece of feedback needs
        self.text_until = 0.0    # the bubble is showing words until this moment
        self.dictating = None    # set while every phrase heard is being typed into a box ("type into Claude")
        import threading
        self.type_lock = threading.Lock()
        self.points = []         # things being pointed out for the current command
        self.page_note = False   # the next look at the screen should include the page's own text
        self.last_click = 0.0    # when the last click happened, so a run of clicks goes quickly

    def handle(self, command, keep_app=False):
        if command.startswith(DICT):
            try:
                return self.dictate(command[len(DICT):])
            finally:
                if self.dictating is not None:
                    self.dictating["pending"] = max(0, self.dictating["pending"] - 1)
        t0 = time.perf_counter()
        self.unsure = command.startswith(UNSURE)          # heard without the wake phrase: perhaps not meant for Bubbl
        raw = tidy_heard(command.lstrip(UNSURE))
        link = links.wanted(raw)                          # "open https://...": a whole link, before anything can read words into it
        if link and not (self.unsure and not COMMANDISH.match(raw)):
            self.as_heard = raw; self._acts = []
            print(f"\n> {raw}   (open the link {link})")
            self.open_link(link); return
        self.as_heard = raw                               # as heard: the built-in answers read it too ("good morning" is not "morning")
        if command.startswith(schedule.MARK):
            return schedule.run_due(self, command[len(schedule.MARK):])          # its time has come (the clock queued it)
        if helpkind.handle(self, raw, command, save_settings, load_settings):      # the answer to "Should I do it, show you how, or just answer?", or a default for it
            return
        if schedule.handle(self, raw, command):           # "in 30 minutes, ...", and the answers to what those jobs ask
            return
        if creator.handle(self, raw, command):            # "start video notes", "when I say banana split, save a highlight", "pull up the Word document ..."
            return
        self._acts = []; self._local_type = False                                  # this request's actions (the repeat guard in execute)
        cmp = outputs.compare_request(raw)               # "compare Jev and Clef. Can you draw a sunset": first, before anything can turn it into a picture
        if cmp:
            return self.compare_models(cmp[1] or getattr(self, "_last_routed", "") or "draw an arrow on that button", raw)
        brep = re.match(r"^(?:(?:ok(?:ay)?,? |so,? |now,? )?(?:(?:can you|could you|please|will you) )*(?:open|start|launch|go to|pull up|bring up)(?: up)?(?: the)? brep ?code(?: app)?,? (?:and |then )+|in brep ?code,? )"
                        r"(?:(?:can you|could you|please|will you|go ahead and) )*(?:make|model|design|build|create|draw|generate)(?: me)? (.+?)[.!?]*$", raw.strip(), re.I)
        command = f"make {brep.group(1)} in brepcode" if brep else trim_chatter(raw)      # one step: BREPcode's own rule opens the app and asks its catalogue first
        solid = re.search(r"\b(?:show|draw|display|put up|bring up|give|make)(?: me)?(?: (?:an?|the|some))? ?(?:image|picture|pic|shape|drawing|model|3d model|3d shape|render)? ?(?:of )?(?:an? |the )?(" + _SOLID + r")s?\b(?![^.?!]*\b(?:diagram|chart|steps|brep ?code)\b)", command, re.I)
        if solid and re.search(r"\b(?:window|bubble|card|screen|(?:freefall|bubbl) window)\b", command, re.I) and not re.search(r"\b(?:brep ?code|diagram|chart)\b", command, re.I):
            command = f"show me a {solid.group(1).lower()}"           # "bring up a window, like a Bubbl window, and show me an image of a cone": the cone is the request
        command = untangle(command)
        plain = normalize(command)
        if mycity.handle(self, raw, command, save_settings, load_settings, is_command=lambda t: bool(COMMANDISH.match(t) or voice_commandish(t))):      # "default to Seattle being your city", "no, Tacoma": before any of it is taken for a window or a note
            return
        if tidy.handle(self, plain, command, raw):        # "start recording, minimize all the windows, bring everything out...": the whole sentence, before anything takes a part of it
            return
        if webcam.wanted(plain) and webcam.cmd(self, plain, command):      # "put a wizard hat on me", "take it off": before "put ... on it" can mean anything else
            return
        if pages.handle(self, plain, command, to_model=lambda c, p: self.build_page(c, p, t0, keep_app)):      # a window of our own: "make my timer a sand timer", "build me a ..."
            return
        both = re.match(r"^(.+?),?\s+(?:and then|and|then)\s+(.+)$", plain.strip(" .?!"), re.I)
        first_bit = both.group(1) if both else plain.strip(" .?!")
        mag = next((h for h, t in screen.list_windows() if t.strip() == "Magnifier"), None) if re.match(
            r"^(?:close|exit|quit|turn off|stop|shut|get rid of|end)(?: the| windows| that| this)? (?:magnifier|magnifying glass|zoom window|zoom|windows zoom)(?: window| app| thing)?(?: please)?$", first_bit, re.I) else None
        cut = getattr(self, "cut_off", None); self.cut_off = None
        if cut and time.time() - cut[0] < 12 and len(plain.split()) <= 6 and not COMMANDISH.match(plain) and not _ASK.match(command):
            print(f"   (finishing '{cut[1]}' with '{plain}')")          # "Go to the" ... "next slide"
            return self.handle(f"{cut[1]} {plain}", keep_app)
        if re.match(r"^(?:[\w'-]+ ){0,4}(?:the|a|an|to|and|of|my|into|for|with|then)$", plain.strip(" .?!,"), re.I) and len(plain.split()) <= 6 \
                and COMMANDISH.match(plain) and not common.match(plain) and not keyspeak.spoken_keys(plain) \
                and not aboutme.topic(plain) and not self.named_on_screen(plain):          # "who am I talking to" is a whole question; "press control A" is a key; "click A" with a tile called A is whole
            self.cut_off = (time.time(), plain.strip(" .?!,"))          # cut off mid-sentence: ask locally, no model (it took 9 s on 2026-12-16)
            print(f"\n> {command}   (cut off: waiting for the rest)")
            self.say(f"{plain.strip(' .?!,')[:1].upper() + plain.strip(' .?!,')[1:]}... what?", "heard")
            return
        # Numbers, without AI (2026-12-20): the sum of what's on screen, Windows Calculator, and typing the answer when asked.
        import numbersum
        from steer.numbers import CALCULATOR, TYPE_RESULT
        nreq = numbersum.parse(command) or numbersum.parse(plain)
        if nreq:
            return self.sum_on_screen(nreq, command)
        cm = CALCULATOR.match(command.strip())
        if cm and (cm.group("expr") or cm.group("expr2") or "").strip():
            return self.on_calculator((cm.group("expr") or cm.group("expr2")).strip(), command)
        if TYPE_RESULT.match(plain.strip()) and self.type_result(command):
            return
        if OUR_REOPEN.match(plain.strip(" .?!")):
            shut = [c for c in screen.RECENTLY_CLOSED if time.time() - c[0] < 600]
            if not shut and re.search(r"\b(?:browser|chrome|edge|window)\b", plain, re.I):
                shut = [(time.time(), "browser", True)]                # nothing closed by me: the browser still remembers its last closed window
            if shut:                                                    # "open the browser up again and go back to that window": what I just closed
                when, title, was_browser = shut[-1]
                print(f"\n> {command}   (reopen: {title[:40]})")
                if was_browser:
                    if not self.args.dry_run:
                        self.handle("open the browser", keep_app); time.sleep(1.5); hands.press("ctrl+shift+t"); self.acted = True
                    self.say("Brought back the browser window I closed.", "happy")
                    return
                app = title.split(" - ")[-1].strip()
                return self.handle(f"open {app}", keep_app)
        if mag:                                                         # Windows Magnifier is up: Win+Esc closes it. "Close the zoom window" once clicked Close on its updates pop-up
            print(f"\n> {command}   (Windows Magnifier: win+escape)")
            if not self.args.dry_run:
                hands.press("win+escape"); self.acted = True
            if both:
                return self.handle(both.group(2), keep_app)
            self.say("Magnifier closed.", "happy")
            return
        if both and OUR_DRAW_CLOSE.match(both.group(1)) and not OUR_DRAW_CLOSE.match(both.group(2)) and zoomer.showing() not in ("", "cover", None):
            print(f"\n> {command}   (put away what I was showing, then: {both.group(2)})"); zoomer.spot_clear(); zoomer.media("clear"); zoomer.bubble("", "happy", ttl=15); self.last_shape = None
            return self.handle(both.group(2), keep_app)                 # "close the drawing and close BREPcode" did only the first half on 2026-12-16
        if OUR_DRAW_CLOSE.match(plain.strip(" .?!")) and zoomer.showing() not in ("", "cover", None):
            print(f"\n> {command}   (put away what I was showing)"); zoomer.spot_clear(); zoomer.media("clear"); zoomer.bubble("", "happy", ttl=15); self.last_shape = None
            return                                                      # "close the zoom" while a close-up is up: ours, not the Zoom app
        if brepbubble.quick(self, plain, command, zoomer, write=self.cad_writer):      # a BREPcode model on screen, or one made before: turn it, change it, pull it back up
            return
        # "Can you magnify the step files text? I can't read it." The request is the first sentence; the rest is why, and only a model needs that.
        first = split_sentences(command)[0]
        rest_ = command[len(first):].strip()
        if re.match(r"^(?:actually|no|nope|sorry|i mean|instead|rather|wait|scratch that)\b", rest_, re.I) or re.search(r"[.!?]\s+(?:actually|no|sorry|i mean|instead|rather)\b", rest_, re.I):
            first = command                                         # "highlight this... actually just copy the text that says...": the correction wins, so keep it all
        if first != command and (_ASK.match(first) or COMMANDISH.match(normalize(first))) and not _ASK.match(command[len(first):].strip()) \
                and not COMMANDISH.match(normalize(command[len(first):].strip())) and not re.search(r"\b(?:type|write|say|dictate|search|google|email|message|tell)\b", first, re.I):
            plain = normalize(first)
        plain = re.sub(r"\b(and|then),? (?:let'?s|can you|could you|will you|please|i want you to) ", r"\1 ", plain, flags=re.I)
        plain = re.sub(r"\s+so (?:that )?(?:i|we|you) (?:can|could|may|might|don'?t|won'?t) .*$", "", plain, flags=re.I) if re.match(r"^(?:scroll|zoom|go|move|open|close|maximi[sz]e|minimi[sz]e|make|put|snap)\b", plain, re.I) else plain
        # Sticky notes, window spots, screen notes and arrows, Visio, and BREPcode models in a bubble
        if picmatch.handle(self, plain, command, zoomer):   # a picture, screenshot or the screen matched in BREPcode and Blender
            return
        if self.local_intents(plain, command):            # YouTube, paste here, a new note or tab: decided here, not by a model
            return
        if textmove.handle(self, plain, command):        # cut / copy / summarize, and paste into Gmail or any app
            return
        if clips.handle(self, plain, command, save_settings=save_settings):
            return
        # ---- which kind of output (rules in outputs.py): a made picture, marks on the screen, a window of its own, or a plain
        # answer. Rules first; a decision model (Jev or Clef, Settings > AI and API keys) only for the requests the rules can't call.
        mpb = OUR_PIC_TO_BREP.match(plain.strip(" .!?"))
        if mpb:
            pic = images.latest()
            if pic and os.path.exists(pic):
                return self.brep_from_picture(pic, command, web=bool(mpb.group("web")))
            print(f"\n> {command}   (BREPcode model from the picture: no picture yet)")
            self.say("There's no picture yet. Make one first, like: make a picture of a cactus planter. Then say: use that picture to make a model in BREPcode.", "heard")
            return
        m = OUR_SAVE_DESKTOP.match(plain.strip(" .!?"))
        if m:
            return self.save_to_desktop(m.group("what") or "it", command)
        self._last_routed = plain
        plain = re.sub(r"\b(sticky(?: note)?|post-?it(?: note)?) (?:up )?on (?:the|my) (?:screen|desktop) (?=(?:that says|which says|saying)\b)", r"\1 ", plain, flags=re.I)      # a note of its own, not a mark on something
        routed = outputs.decide(plain, model=not self.args.dry_run and jev.config() is not None)
        if routed["kind"] == "window":
            rest = routed["rest"]
            if not rest or outputs.THAT.match(rest):
                print(f"\n> {command}   (output: a window, with the last thing shown)")
                if self.args.dry_run:
                    return
                got = zoomer.window_last()
                self.say("Here it is, in its own window." if got else "There's nothing to open yet. Ask me something first.", "happy" if got else "heard")
                return
            print(f"   (output: a window, for: {rest})")
            if not self.args.dry_run:
                zoomer.want_window(45)
            plain = rest
            routed = dict(routed, kind=routed.get("inner", "answer"), by="rule: inside a window request")
        if routed["kind"] == "overlay":
            canon = outputs.to_overlay(plain)
            if canon:
                print(f"   (output: marks on the screen, as: {canon})")
                plain = canon
        elif routed["kind"] == "video" and routed["by"].startswith("model") and not videos.wanted(plain):
            print(f"   (output: a made video, {routed['by']} at {routed['conf']:.2f})")
            plain = "make a video of " + re.sub(r"^(?:draw|paint|sketch|illustrate|render|doodle|imagine|show)(?: me)?\s+", "", plain, flags=re.I)
        elif routed["kind"] == "image" and routed["by"].startswith("model") and not images.wanted(plain) and not images.editing(plain):
            print(f"   (output: a made picture, {routed['by']} at {routed['conf']:.2f})")
            plain = "make a picture of " + re.sub(r"^(?:draw|paint|sketch|illustrate|render|doodle|imagine|show)(?: me)?\s+", "", plain, flags=re.I)
        if extras.handle(self, plain, command, save_settings=save_settings, model_ask=self.model_ask(), page_text=self.page_text):
            return
        app_first = brep_in_front() or bool(re.search(r"\b(?:in|open|with|using) brep ?code\b", plain, re.I) and not re.search(r"\bbubble\b", plain, re.I))
        if brepbubble.handle(self, plain, command, zoomer, app_first=app_first, write=self.cad_writer()):
            return
        if self.showtime(plain, command):
            return
        if self.said_more(command, plain) or self.said_it(command, plain):
            return
        m = (DICT_WISH.match(command.strip()) or DICT_AND.match(command.strip())) if not getattr(self, "_wishing", False) else None
        if m and self.listener is not None and not DICT_ASK.match(plain):
            # "Open Notepad, I want to dictate something": get there first, then take dictation. No model has to work out what "dictate" means.
            self._wishing = True
            try:
                self.handle(m.group(1).strip(" ,.?!"), keep_app=keep_app)
            finally:
                self._wishing = False
            time.sleep(0.9)
            hwnd = screen.foreground_window()
            if hwnd and self.dictating is None:
                print("   (and they want to dictate: listening)")
                self.forced = hwnd; self.start_dictation(hwnd, first=(m.group(2) or "").strip())
            return
        if re.search(r"\b(?:write|jot|note|type) down\b", plain, re.I):          # "write down call Mom" is "type call Mom"
            plain = re.sub(r"\b(?:write|jot|note|type) down\b", "type", plain, flags=re.I); command = re.sub(r"\b(?:write|jot|note|type) down\b", "type", command, flags=re.I)
        m = OUR_FLAG.match(plain)
        if m and re.match(r"^(?:flag|that|mark (?:that|this|it)|log (?:that|this|it|a )|report|note (?:that|this))", plain, re.I):
            note = (m.group(1) or m.group(2) or "").strip(" .")
            print(f"\n> {command}   (flagged: {note})")
            ok = log_flag(note, getattr(self, "last_command", ""), getattr(self, "last_said", ""))
            zoomer.bubble("Flagged." if ok else "I couldn't write the flag.", "happy" if ok else "sad", ttl=6)
            return
        self.last_command = command
        late = getattr(self, "pending_click", None)
        self.pending_click = None
        which = getattr(self, "which", None); self.which = None
        wm = re.match(r"^\W*(?:(?:the|number|it'?s|its|click|pick)\s+)*(one|two|three|four|five|first|second|third|fourth|fifth|last|[1-5])(?:\s+one)?\W*$", plain, re.I) if which else None
        if which and wm and time.monotonic() - which[0] < 45:
            idx = brain._ORD.get(wm.group(1).lower()); dups, els = which[1], which[2]
            if len(which) > 3 and which[3] and screen.foreground_window() != which[3]:
                self.say("That window changed while I was busy, so I left it. Say it again.", "heard"); return
            if idx and (idx == -1 or idx <= len(dups)):
                pick = dups[idx - 1] if idx > 0 else dups[-1]
                print(f"\n> {command}   (number {dups.index(pick) + 1}: {pick['name'][:40]!r})")
                zoomer.spot([], ttl=0.1)
                result = self.execute({"do": "click", "id": pick["id"], "risky": bool(brain.RISKY.search(pick["name"]))}, els)
                if not result.startswith(("cancelled", "failed")): zoomer.bubble("", "happy", ttl=15)
                return
        if late and time.monotonic() - late[0] < 30 and re.match(r"^\W*(?:yes|yeah|yep|yup|confirm|do it|go ahead|sure)(?:[\s,.!]+(?:yes|yeah|yep|please|do it|go ahead|send it|send))*\W*$", plain, re.I):
            print(f"\n> {command}   (a late yes: clicking {late[3]})")
            self.approval = {"req": getattr(self, "req_id", 0), "hwnd": screen.foreground_window(), "what": "late yes", "until": time.monotonic() + 10}
            result = self.execute(late[1], late[2])
            self.say("Done." if not result.startswith(("cancelled", "failed")) else "That didn't work.", "happy" if not result.startswith(("cancelled", "failed")) else "sad")
            return
        if not keep_app:
            self.approved_until = 0.0; self.approval = None
        self.said_send = bool(re.search(r"\b(?:send|submit|post)\b|\b(?:ask|tell|have|get|give|pass|paste|put|pull|copy)\b.{0,80}\b(?:claude|chat ?gpt|gemini|copilot|chat|assistant|prompt)\b", plain, re.I))     # "...and hit send" is itself the go-ahead (except mail and buying)
        self.tutor = ("show" if NO_CLICK.search(plain) else "do") if TUTOR.search(plain) else None; self.step = 0; self.pointed = None
        about = topics.topic_for(plain)                    # the bubble goes dark and shows what this is about
        zoomer.topic = os.path.splitext(os.path.basename(about[1]))[0] if about else None
        plain = re.sub(r"^(?:(?:and|then|also|now|next(?=,)|please|okay|ok)[\s,]+)+", "", plain, flags=re.I)   # "and then click..." is just "click..."
        self.yielded = False
        zoomer.presence = presence()
        if getattr(self, "parked", False) and "brepcode" not in screen.window_title(screen.foreground_window() or 0).lower() and "brep" not in plain.lower():
            self.parked = False; zoomer.bubble_home()       # work has moved on from BREPcode: the bubble goes back where it lives
        if not self.unsure and not keep_app and not self.args.quiet and zoomer.presence >= 1:
            zoomer.bubble("", "working", ttl=30, heard=plain[:240])      # it heard you and is on it: your words on the grey microphone line, the working dots, at once
        if not keep_app:
            self.forced = None      # each new command starts from whatever window is in front...
        if OUR_PERMISSIONS.match(plain) and P.permissions():
            print(f"\n> {command}   (permissions)"); zoomer.permissions(); return
        for pattern, act in ((OUR_SETTINGS, lambda: zoomer.panel("settings")), (OUR_FAQ, lambda: zoomer.panel("faq")), (OUR_CLOSE, self.close_menu),
                             (OUR_TESTPAD_OPEN, lambda: self.test_pad(True)), (OUR_TESTPAD_CLOSE, lambda: self.test_pad(False))):
            if pattern.match(plain):
                print(f"\n> {command}")
                act()
                return
        self.turn = None
        if self.improve_setup(plain):
            return                                              # which AI makes changes to Bubbl itself, or a change that waits for a yes
        if aboutme.answer(self, plain, command):
            return                                              # a question about Bubbl: answered from this copy, not guessed
        m = OUR_AUTOIMPROVE.match(plain)
        if m:
            print(f"\n> {command}   (auto improve)")
            fb = m.group("fb").strip(" ,:;-")
            if not fb:
                self.say("Tell me what to improve, after auto improve. For example: Bubbl auto improve, that took too long.", "heard")
                return
            self.improve(fb, context=getattr(self, "last_req", None))
            return
        m = OUR_SELF.match(plain) or OUR_WISH.match(plain)
        if m:
            print(f"\n> {command}")
            self.improve(m.group(1).strip())
            return
        if OUR_PENDING.match(plain):
            print(f"\n> {command}")
            self.improve(selfedit.pending(), saved=True)
            return
        if OUR_SOURCE.match(plain):
            print(f"\n> {command}")
            self.source_walk()
            return
        self.turn = [plain, []]                   # (requests about Bubbl itself are left out: they are not what feedback is about)
        self.history.append(self.turn)
        if OUR_UNDO.match(plain):
            print(f"\n> {command}")
            self.undo_improvement()
            return
        slide_word = bool(self.show_window()) and bool(OUR_SLIDE_N.match(plain) or any(rx.match(plain) for rx, _ in OUR_SLIDES))
        if not slide_word and timers.wanted(plain) and timers.cmd(self, plain, command):
            return                                              # timers: start, several at once, pause, add, how long, cancel, hush
        if not slide_word and everyday.handle(self, plain, command):
            return                                              # one of the everyday things, said one of the many ways people say it
        parts = [p.strip() for p in AND_SPLIT.split(plain) if p.strip()]
        steps = clauses(plain)
        if len(steps) > 1:
            if self.all_simple(steps):
                parts = steps                                   # every step is something done by rote: carried out in order, below
            elif not everyday.whole(plain):
                # Several steps, and not all of them plain: the whole sentence goes to a model, which can plan it. Doing only
                # the first step and dropping the rest would be worse than doing nothing.
                print(f"\n> {command}   ({len(steps)} steps: one for a model to plan)")
                self.page_note = False; self.page_given = None; self.tutor = None; self.step = 0; self.pointed = None
                return self.think(command, plain, t0, keep_app)
        if len(parts) > 1 and self.all_simple(parts):
            # Several plain instructions joined by "and": do them in order. (Anything subtler goes to the model whole.)
            print(f"\n> {command}   ({len(parts)} parts)")
            for n, part in enumerate(parts):
                self.handle(part, keep_app=n > 0)   # ...but the parts of one sentence stay in the app the first one named
                if self.yielded or self.stopped():
                    break
                time.sleep(0.4)
            return
        m = OUR_WINDOW.match(plain)
        many = re.match(r"^(close|minimi[sz]e) (?:all|every)(?: of)? (?:the |my )?([\w .+-]{2,30}?) windows$", plain, re.I)
        if many and not re.search(r"\b(?:tabs?|other|others)\b", many.group(2), re.I):
            # "close all the Chrome windows": every window of that app, by the program behind it, not a guess at one title
            import psutil
            want = many.group(2).lower().replace(" ", "")
            hits = []
            for h, t in screen.list_windows():
                try: exe = psutil.Process(screen._pid(h)).name().lower().removesuffix(".exe")
                except Exception: exe = ""
                if want in exe or exe and exe in want or want in t.lower().replace(" ", "") or want in P.window_app(h).lower().replace(" ", ""):
                    hits.append(h)
            hits = screen.twins(hits)
            if hits:
                what = "minimize" if many.group(1).lower().startswith("minimi") else "close"
                print(f"\n> {command}   ({what} {len(hits)} window(s))")
                if not self.args.dry_run:
                    for n, h in enumerate(hits):
                        if n and what == "minimize": time.sleep(0.4)         # one after the other, so each can be seen going down
                        if self.stopped(): break
                        screen.window_action(h, what)
                    self.acted = True
                self.say(f"{'Closed' if what == 'close' else 'Minimized'} {len(hits)} {many.group(2)} window{'s' if len(hits) != 1 else ''}.", "happy")
                return
        if m and re.search(r"\b(?:tabs?|everything|all|other|others)\b", m.group(2) or "", re.I):
            m = None                                       # "close all other tabs", "close everything": not a window by that name, and never guessed at
        if m and not OUR_POPUP.match(plain):                   # "close the pop-up" is about a pop-up, not a window called that
            what = m.group(1).lower().replace("s", "z") if m.group(1).lower().startswith(("minimi", "maximi")) else m.group(1).lower()
            name = m.group(2).strip()
            every = []
            if name.lower() in ("browser", "the browser", "my browser", "this browser", "chrome", "the chrome browser"):
                every = [h for h, _ in screen.list_windows() if screen.is_browser(h)] if what == "close" else []
                hwnd = every[0] if every else next((h for h, _ in screen.list_windows() if screen.is_browser(h)), None)
            else:
                hwnd = self.window() if name.lower() in ("", "it", "this", "that", "this one", "that one", "the", "window", "the window", "current", "the current", "everything here") else find_app(name)
            if hwnd:
                print(f"\n> {command}")
                title = screen.window_title(hwnd)[:30]
                targets = every or [hwnd]                      # "close the browser" means all of it: once it took two asks (2026-12-16)
                if not self.args.dry_run:
                    for h in targets: screen.window_action(h, what)
                    if what == "close":                          # say it is closed only once it is gone
                        for _ in range(15):
                            if not any(screen.still_open(h) for h in targets): break
                            time.sleep(0.1)
                        left = [h for h in targets if screen.still_open(h)]
                        if left:
                            self.say(f"{screen.window_title(left[0])[:30]} is still open. It may be asking you something.", "heard"); return
                if len(targets) > 1:
                    self.say(f"Closed {len(targets)} browser windows.", "happy"); return
                self.say(f"{what.capitalize()}d {title}." if what.endswith("e") else f"{what.capitalize()}ed {title}.", "happy")
                return
            if what == "close" and name and apps.find(name):
                print(f"\n> {command}"); self.say(f"{name[:1].upper() + name[1:]} isn't open.", "heard")       # nothing to close: say so, no model needed
                return
        last = getattr(self, "last_lookup", None)
        if last and last.get("url") and time.monotonic() - last.get("at", 0) < 180 and OUR_OPEN_LOOKUP.match(plain):
            print(f"\n> {command}   (the look-up's source)")
            self.open_url(last["url"]); zoomer.answer_clear()
            self.say(f"Opening {last.get('source') or 'the page'}.", "happy")
            return
        m = None if OUR_SITE_SEARCH.match(plain) else OUR_SEARCH.match(plain)        # "search YouTube for..." goes to YouTube, further down
        if m and re.match(r"^(?:quick(?:ly)? )?look ?up\b", plain, re.I) and self.quick_answer(m.group(1).strip(), command):
            return                                                         # "look up X" answers in a card; "search for X" opens the browser
        if m:
            import urllib.parse
            print(f"\n> {command}")
            self.open_url("https://www.google.com/search?q=" + urllib.parse.quote_plus(m.group(1).strip()))
            self.say(f"Searching for {m.group(1).strip()[:60]}.", "happy")
            return
        for stage in (self._route_which_model, self._route_slides, self._route_lookups, self._route_headphones, self._route_lens,
                      self._route_drawing, self._route_models, self._route_brightness_mics,
                      self._route_watches_docs_mail, self._route_files):
            out = stage(command, plain)          # each stage does one kind of request, or passes it on
            if out is not NOT_MINE:
                return out
        if OUR_KEYHELP.search(plain):
            print(f"\n> {command}   (how to get a key)")
            if not self.args.dry_run:
                import webbrowser
                webbrowser.open(KEY_PAGE); time.sleep(1.2)
            cfg = load_settings()
            can_think = (not self.args.no_llm) and cfg.get("ai", True) and (bool(cfg.get("brain_url")) or (bool(cfg.get("claude_key")) and cfg.get("key_ok") is True))
            if not can_think or self.args.dry_run:
                self.say(KEY_STEPS, "heard")                   # no model to drive: the steps, read out
                return
            # A model is on board (the person wants another key, or is showing someone): teach it on the page itself.
            self.say("I'll walk you through it on the page.", "working"); time.sleep(3.0)
            keep = " Do not click anything, only light each place up." if NO_CLICK.search(plain) else ""
            command = ("Walk me through making a new API key on the page that just opened. If it asks me to sign in, stop and tell me to sign in. "
                       "Otherwise light up and use the button that creates a key, name it Bubbl, and stop when the key is shown, telling me to copy it "
                       "and paste it into Bubbl's Settings. Never read, copy or type the key yourself." + keep)
            plain = normalize(command); self.forced = None
        for stage in (self._route_settings, self._route_videos, self._route_pictures, self._route_jev,
                      self._route_turbo_memory):
            out = stage(command, plain)          # each stage does one kind of request, or passes it on
            if out is not NOT_MINE:
                return out
        cfg = load_settings()
        if not self.args.model_given:
            self.args.model = cfg.get("model", brain.DEFAULT_MODEL)   # picked up per command
        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
            key = unprotect(cfg["claude_key"])                        # set in the bubble menu
            if key:
                os.environ["ANTHROPIC_API_KEY"] = key
        print(f"\n> {command}")
        command = self.route(plain)     # deals with "switch to X", "type Y into X", "in X, ..."
        if command is None:
            return
        hwnd = self.window()
        if not hwnd:                                             # everything is minimized, or nothing is open
            if self.without_window(command, plain):
                return
            if self.needs_window(command, plain):
                self.say("I can't find that window.", "sad")
                return
            return self.think(command, plain, t0, keep_app)      # no button to press, but still a request: the model gets it, as it would with a window open
        print(f"   [{screen.window_title(hwnd)[:60]}]")
        zoomer.bubble("", "heard", ttl=30, heard=plain[:240])
        asking = bool(QUESTION.match(command))
        self.page_note = asking or bool(READISH.search(command)); self.page_given = None
        if not asking and not self.args.dry_run and screen.popups(hwnd) and self.clear_popups(hwnd, unless=command):
            time.sleep(0.2)                                  # something was in the way and has been put aside: carry on with what was asked
        elements = screen.read(hwnd, rich=asking)     # a question needs the words on the page, not just the buttons
        t_read = time.perf_counter() - t0
        self._seen = (hwnd, elements, t_read)                    # so the hand-over to a model does not have to look at the screen again
        self.acted = False
        self.points = []
        m = OUR_SPOT.match(command)
        if m:
            # "highlight Save", "where is Export", "show me Save and Export": light them up, touch nothing.
            names = [n.strip() for n in re.split(r"\s*(?:,| and )\s*", m.group(1)) if n.strip()]
            hits = [brain.match(n, elements) for n in names]
            if names and all(el is not None and score >= 0.8 for el, score, _ in hits):
                found = [el for el, _, _ in hits]
                zoomer.spot([{"rect": el["rect"], "text": el["name"][:60], "n": n if len(found) > 1 else 0} for n, el in enumerate(found, 1)], ttl=14)
                print(f"   spotlight on {', '.join(el['name'][:30] for el in found)}")
                self.say("There." if len(found) == 1 else "There they are.", "happy")
                return
        m = OUR_OPEN.match(command)
        going = bool(m) and m.group(1).lower() in ("go to", "browse to", "visit")       # "go to Gmail" always means the website
        if m and self.site_for(m.group(2)) and (going or not any(e["name"].lower() == m.group(2).lower() for e in elements)):
            self.open_thing(m.group(1), m.group(2), command)     # "open YouTube Music" means the site, not a bookmark that says YouTube
            return
        actions = None if asking else brain.quick(command, elements)
        if actions and m and m.group(1).lower() in ("open", "start", "launch") and apps.find(m.group(2)):
            # "open notepad" is the app, not a checkbox whose long label mentions Notepad (2026-12-18 hand test). Only a
            # control called that, or very nearly, wins over the app.
            if brain.match(m.group(2), elements)[1] < 0.95 or not any(e["name"].lower().strip() in (m.group(2).lower(), m.group(2).lower() + " app") for e in elements):
                actions = None
        if actions is not None and local_key(plain):
            # "open a new tab" is a key Windows already has. Only a control called exactly that beats the key.
            m = brain._CLICK.match(plain)
            if not (m and brain.match(m.group(1), elements)[1] >= 0.999):
                actions = None
        if actions is not None:
            self._local_type = True                              # the words in a "type ..." here are the person's own, as said
            print(f"   ({len(elements)} controls read in {t_read * 1000:.0f} ms, matched locally)")
            for a in actions:
                result = self.execute(a, elements)
                if result.startswith(("cancelled", "failed")):
                    if not self.yielded:
                        self.say("Stopped." if result.startswith("cancelled") else "That didn't work.", "heard" if result.startswith("cancelled") else "sad")
                    break
            else:
                zoomer.bubble("", "happy", ttl=15)   # a little green hop: done
            return
        cm = None if asking else brain._CLICK.match(plain)
        if cm:
            # Several controls with the same name (two profile tiles called RandoTechNerd): never pick one silently and never
            # hand it to a model. "the second RandoTechNerd" / "RandoTechNerd 2" picks; otherwise they are numbered on screen
            # and it asks which. (2026-12-19, Chrome's profile picker, basic mode.)
            base, idx = brain.ordinal(cm.group(1))
            dups = brain.same_named(base, elements) if idx else []; from_base = bool(dups)    # "RandoTechNerd 1": the number picks
            if not dups:
                dups = brain.same_named(cm.group(1), elements)
            if dups:
                if from_base and idx and (idx == -1 or idx <= len(dups)):
                    pick = dups[idx - 1] if idx > 0 else dups[-1]
                    print(f"\n> {command}   (number {dups.index(pick) + 1} of {len(dups)} called {pick['name'][:40]!r})")
                    result = self.execute({"do": "click", "id": pick["id"], "risky": bool(brain.RISKY.search(pick["name"]))}, elements)
                    if not result.startswith(("cancelled", "failed")): zoomer.bubble("", "happy", ttl=15)
                    return
                print(f"\n> {command}   ({len(dups)} called {dups[0]['name'][:40]!r}: asking which)")
                if not self.args.dry_run:
                    zoomer.spot([{"rect": e["rect"], "text": (e.get("name") or "")[:32], "n": i + 1} for i, e in enumerate(dups)], ttl=30)
                self.which = (time.monotonic(), dups, elements)
                self.say(f"Which one, {', '.join(str(i + 1) for i in range(len(dups) - 1))} or {len(dups)}?", "heard")      # a question: the answer needs no name
                return
        if re.match(r"^(?:open |show )?(?:the )?settings$", plain, re.I):
            zoomer.panel("settings")   # nothing called Settings on screen, so they mean ours
            return
        keys = local_key(plain)
        if keys:
            # Something Windows or the app already has a key for: press it. No AI, no waiting.
            print(f"   (local: {keys[0]}" + (f" x{keys[1]})" if keys[1] > 1 else ")"))
            if keys[0] in ("ctrl+t", "ctrl+shift+t") and not self.args.dry_run:
                b = screen.browser_window()                     # a tab belongs to a browser: if something else is in front, go there first
                if b and not screen.is_browser(self.window()):
                    screen.activate(b); self.forced = b; time.sleep(0.35)
            if keys[0] in RISKY_KEYS:
                # Printing uses paper, or starts a machine: it waits for a yes like any other risky step, though it is only a key.
                if self.args.dry_run:
                    print(f"   (would ask first: {RISKY_KEYS[keys[0]]})"); return
                if not self.confirm(RISKY_KEYS[keys[0]]):
                    self.say("Okay, I left it.", "heard"); return
            if self.args.dry_run:
                return
            for _ in range(keys[1]):
                hands.press(keys[0]); time.sleep(0.03)
            self.acted = True
            zoomer.bubble("", "happy", ttl=15)
            return
        if self.unsure and (self.args.no_llm or (load_settings().get("key_ok") is not True and not load_settings().get("brain_url"))):
            # A built-in answer ("what's the weather", "what time is it") needs no model: a follow-up gets it too (2026-12-18)
            if common.handle(self, plain, command, load_settings=load_settings, save_settings=save_settings, heard=getattr(self, "as_heard", None)):
                return
            print("   (not a command I know, and no model to ask: left alone)")
            zoomer.bubble("", "listening", ttl=15)
            return
        m = OUR_OPEN.match(command)
        if m and self.open_thing(m.group(1), m.group(2), command):   # no button by that name here: an open app, a website, or an app to start
            return
        return self.think(command, plain, t0, keep_app)


def main():
    ap = argparse.ArgumentParser(description="Bubbl voice steerer for Windows (its lens is powered by OK Zoomer).")
    ap.add_argument("--text", action="store_true", help="type commands instead of speaking")
    ap.add_argument("--once", metavar="CMD", help="run one command and exit")
    ap.add_argument("--ptt", action="store_true", help="push to talk: hold Right Ctrl, no wake phrase")
    ap.add_argument("--window", metavar="TITLE", help="always act on the window whose title contains this")
    ap.add_argument("--model", default=None,
                    help="Claude model for commands the local matcher can't handle "
                         "(claude-opus-5-6, claude-fable-5-2, or claude-haiku-5-5 for speed)")
    ap.add_argument("--brain-url", help="plug in another AI: base URL of any OpenAI-compatible server, "
                                        "e.g. http://localhost:11434/v1 for Ollama")
    ap.add_argument("--brain-model", help="model name to ask for on that server")
    ap.add_argument("--brain-key-env", help="name of the environment variable holding its API key (default OPENAI_API_KEY)")
    ap.add_argument("--whisper", default="base.en", help="local speech model size (tiny.en, base.en, small.en)")
    ap.add_argument("--no-llm", action="store_true", help="local matching only, never call Claude")
    ap.add_argument("--dry-run", action="store_true", help="zoom and outline but don't click or type")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation on risky clicks (testing only)")
    ap.add_argument("--quiet", action="store_true", help="don't speak replies")
    ap.add_argument("--record", action="store_true", help="keep a before and after screenshot and a log line for every request (in sessions/)")
    ap.add_argument("--no-setup", action="store_true", help="do not offer the setup chat on a first run")
    ap.add_argument("--vision", action="store_true", help="see-and-click mode: work from the picture of the screen alone (remote desktops, apps that expose no controls)")
    ap.add_argument("--no-open", action="store_true", help="after a command, only follow-ups that sound like commands are taken without the wake phrase")
    ap.add_argument("--dev", action="store_true", help="working on Bubbl itself: record every request, and reload when a source file changes")
    args = ap.parse_args()
    saved = load_settings()   # choices made in OK Zoomer > Settings > Bubbl; flags on the command line win
    voice.set_name(saved.get("name", ""), saved.get("name_heard", []))      # a name of their own, if they gave it one
    args.model_given = args.model is not None
    args.model = args.model or saved.get("model", brain.DEFAULT_MODEL)
    args.ptt = args.ptt or listen_mode(saved) == "ptt"
    args.record = args.record or args.dev or bool(saved.get("record"))
    screen.VISION = bool(args.vision or saved.get("vision"))
    if os.environ.get("FREEFALL_LOG"):                 # for troubleshooting an installed copy: write the running commentary to this file
        sys.stdout = sys.stderr = open(os.environ["FREEFALL_LOG"], "a", encoding="utf-8", buffering=1)
    if (sys.stdout is None or P.no_console()) and getattr(sys, "frozen", False) and not args.dev:
        # The installed app has no console. It keeps its running commentary (what it heard, what it did) in a file on this PC,
        # so a problem can be looked into afterwards. It never leaves the PC, and starts afresh once it passes a megabyte.
        try:
            path = os.path.join(os.path.dirname(SETTINGS_FILE), "freefall.log"); os.makedirs(os.path.dirname(path), exist_ok=True)
            mode = "w" if os.path.exists(path) and os.path.getsize(path) > 1_000_000 else "a"
            sys.stdout = sys.stderr = open(path, mode, encoding="utf-8", buffering=1); print(f"\n==== Bubbl started {time.strftime('%Y-%m-%d %H:%M:%S')} ====")
        except OSError:
            pass
    if sys.stdout is None and args.dev:              # started without a console: keep the running commentary in a file
        os.makedirs(SESSIONS, exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(SESSIONS, "freefall.log"), "a", encoding="utf-8", buffering=1)

    if not zoomer.ensure_running():
        print("Bubbl's lens isn't answering on its AI Follow port. If the old OK Zoomer Live.exe is open, close it (tray icon > Exit)\n"
              "so Bubbl can start, and check Bubbl Settings > Controls > AI Follow is ticked.")
    if args.once:
        one = Steerer(args); one.run(args.once)
        t_wait = time.monotonic()
        while getattr(one, "_video_busy", False) and time.monotonic() - t_wait < 900:
            time.sleep(0.5)              # a video is still being made on its own thread: one command means wait for it
        time.sleep(1.4)   # let the pointer bubble drift home before the bubble goes
        if not getattr(one, "_media_shown", False):
            zoomer.bubble_hide()
        return
    zoomer.splash("Bubbl")
    if args.text:
        s = Steerer(args)
        print("Bubbl (typed mode). Commands act on the window behind this one. Blank line quits.")
        typing = [False]
        creator.start(s)
        schedule.start(s, lambda c: s.run(c), lambda: not typing[0])            # things set for later
        while True:
            zoomer.bubble("", "idle", ttl=600)
            try: cmd = input("\nfreefall> ").strip()
            except EOFError: cmd = ""                               # the typing ended: the same as a blank line
            if not cmd:
                zoomer.bubble_hide()
                return
            typing[0] = True
            try:
                s.run(cmd)
            finally:
                typing[0] = False
            if s.restart:
                print("Restart Bubbl to use the change.")
                zoomer.bubble_hide()
                return

    import queue
    import threading
    pass                    # voice is imported at the top
    mutex = P.claim_single("FreeFall.Steerer.Running" + os.environ.get("FREEFALL_INSTANCE", ""))
    if mutex is None:                                  # already running: one listener is plenty
        print("Bubbl is already running (one copy at a time), so this one stops. To restart it, quit it from the bubble's\n"
              "menu first, or use the start script, which closes the running copy.")
        zoomer.bubble("Already here.", "heard", ttl=4)
        return
    zoomer.ensure_running()
    check_permissions()
    cached = os.path.isdir(os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub", f"models--Systran--faster-whisper-{args.whisper}"))
    zoomer.bubble("Getting my ears ready..." if cached else "First run: downloading the speech model. About a minute, once.", "working", ttl=600)
    print(f"Loading the speech model ({args.whisper})...")
    listener = voice.Listener(voice.Whisper(args.whisper), ptt_vk=ptt_key(saved)[0] if (args.ptt or listen_mode(saved) == "both") else None, patience=float(saved.get("patience", 1.15)))
    listener.both = listen_mode(saved) == "both" and not args.ptt
    listener.complete = sounds_finished
    listener.complete_late = lambda t: sounds_finished(t, late=True)
    listener.device = mic_index(saved.get("mic"))               # the microphone chosen by voice or in the Mic menu; None = the Windows default
    if saved.get("mic"):
        print(f"Microphone: {saved['mic']}" + ("" if listener.device is not None else " (not plugged in: using the system default)"))
    mic_now = [saved.get("mic") or None, 0.0]                    # the microphone in use, and the last "Test my mic" answered
    listener.gate = float(saved.get("gate", 0.012))             # learned by the setup chat; kept for reference (the start level follows the room now)
    listener.sensitivity = saved.get("mic_sensitivity", "normal")
    screen.HEARD_AS.update(saved.get("aliases", {}))            # and how this person's app names come out of the recogniser
    FAVOURITES[:] = list(saved.get("favourites", []))           # and the apps they use most
    s = Steerer(args, listener, None)
    timers.say = s.say; timers.SIZE_SAVE = lambda size: save_settings({"timer_size": size}); timers.CURRENT["size"] = saved.get("timer_size", "big")

    def on_voice(started):
        cfg_v = load_settings()
        if cfg_v.get("muted") or cfg_v.get("paused"):
            return                                   # paused or muted: the small bubble keeps its sign (the level shows it hears)
        if started and s.dictating is None and not listener.busy.is_set() and not screen.VISION:
            try:
                screen.warm()                        # read the window now, while they are still talking: the request finds it done
            except Exception:
                pass
            if started == "voice" and load_settings().get("ai", True):
                try:                                 # and open the line to the model(s), so the request skips the handshake
                    ob = other_brain(args=args)
                    brain.warm(ob[0], ob[2]) if ob else brain.warm()
                    turbo.warm()
                except Exception:
                    pass                                   # muted: no sign of hearing, because it is not listening
        # The bubble shows the moment it is taking sound in (rings pulse out), unless it is busy showing something else.
        if s.dictating is not None:
            if started:
                zoomer.bubble("", "voice" if started == "voice" else "sound", ttl=15)     # it shows it is hearing you; the words follow
        elif s.answer is not None:
            # waiting for an answer (setup, a yes or no): it still shows it hears you, and a sentence asked for says "listening"
            if started: s.voice_at = time.monotonic()
            if s.show_read(getattr(s, "read_prefix", ""), listening=bool(started)):
                pass
            elif started:
                zoomer.bubble("", "voice" if started == "voice" else "sound", ttl=15)
        elif not listener.busy.is_set():
            zoomer.bubble("", "voice" if started == "voice" else "sound" if started else "heard", ttl=15)
    listener.on_voice = on_voice

    def services_ready():
        """Keys pasted into the menu arrive without their service or model: work those out, now and whenever one changes."""
        seen = {}
        while True:
            cfg = load_settings()
            for name, has, missing, go in (
                    ("jev", (cfg.get("jev_key") or "") + "|" + (cfg.get("cf_account") or "") if cfg.get("jev_key") else "", not cfg.get("jev_provider"), lambda c: jev.setup(jev._unprotect(c["jev_key"]), save_settings, account=c.get("cf_account", ""))),
                    ("turbo", cfg.get("turbo_key"), not cfg.get("turbo_model"), lambda c: turbo.setup(unprotect(c["turbo_key"]), save_settings)),
                    ("images", cfg.get("image_key"), not cfg.get("image_model"), lambda c: images.setup(unprotect(c["image_key"]), save_settings))):
                if has and missing and seen.get(name) != has:
                    seen[name] = has
                    try:
                        ok, words = go(cfg); print(f"   ({name}: {words})")
                    except Exception as e:
                        print(f"   ({name}: could not set up: {type(e).__name__})")
            time.sleep(15)
    threading.Thread(target=services_ready, daemon=True).start()
    threading.Thread(target=lambda: indexed_file("freefall warm up"), daemon=True).start()     # the search index takes seconds to answer the first time: ask once now
    threading.Thread(target=installed_apps, daemon=True).start()     # and Windows' app list (Store apps too) takes about 4 s to read
    threading.Thread(target=lambda: __import__("appfind").app_ids(), daemon=True).start()     # and the All apps list "open X" looks in (0.6 s the first time)

    want_name = [False]      # a new name typed into Settings: practise it when it next goes quiet

    def quit_watch(started=time.time()):
        """Quit Bubbl in the bubble's right-click menu: the listening side ends too, not just the bubble. And the eye-scrolling switch there."""
        if load_settings().get("eye_scroll") and load_settings().get("eye_ok") and not args.dry_run:
            s.eyes_start()                                    # it was left on: back on, with the saved calibration
        while True:
            time.sleep(1.0)
            cfg_now = load_settings()
            on = bool(cfg_now.get("eye_scroll")); running = bool(getattr(s, "eyes", None) and s.eyes.running)
            if on != running and not args.dry_run:
                if on and not cfg_now.get("eye_ok"):
                    save_settings({"eye_ok": True})           # switched on by hand in the menu, which says what it does: that is the yes
                s.eyes_start(calibrate=not cfg_now.get("eye_cal")) if on else s.eyes_stop()
            req = cfg_now.get("ui_request")
            if isinstance(req, dict) and float(req.get("t", 0) or 0) > started and req.get("t") != getattr(s, "_ui_req_t", None):
                s._ui_req_t = req.get("t"); text = str(req.get("text", ""))[:200]
                if text == "skip setup":                      # the Skip setup button on the setup card
                    if s.setup_card is not None:
                        s.setup_skipped = True
                        if s.answer is not None: s.answer.put("stop")
                    text = ""
                if text:
                    print(f"\n(from the bubble's window: {text})")
                    threading.Thread(target=lambda t=text: s.run(t), daemon=True).start()
            nm = str(cfg_now.get("name") or "").strip()
            if nm.lower() in ("bubbl", "bubble"): nm = ""
            if nm != voice.CUSTOM["name"]:                       # the name was changed in Settings
                voice.set_name(nm, cfg_now.get("name_heard", []) if cfg_now.get("name_trained") == nm else [])
                if nm and cfg_now.get("name_trained") != nm and not args.dry_run:
                    want_name[0] = True
            req = cfg_now.get("bubble_request")                 # a bubble click (Settings > Bubble clicks) asked for something
            if isinstance(req, list) and len(req) == 2 and isinstance(req[1], (int, float)) and req[1] > started and req[1] > s.__dict__.get("_req_done", 0):
                s._req_done = req[1]; what = str(req[0])
                spoken = {"clips": "show my clips", "notes": "show my sticky notes", "screenshot": "take a screenshot", "read": "scroll slowly so I can read", "stop": "stop"}.get(what)
                if spoken and not args.dry_run:
                    threading.Thread(target=lambda c=spoken: s.handle(c), daemon=True).start()
            if not args.dry_run:
                try:
                    clips.watch_tick()                           # "keep everything I copy": an ordinary copy goes on the clip shelf too
                except Exception:
                    pass
            test = cfg_now.get("voice_test")
            if isinstance(test, (int, float)) and test > started and test > s.__dict__.get("_voice_done", 0):
                s._voice_done = test
                if s.mouth is not None and hasattr(s.mouth, "sample"):
                    threading.Thread(target=s.mouth.sample, daemon=True).start()
            asked = cfg_now.get("quit_request")
            if isinstance(asked, (int, float)) and asked > started:
                save_settings({"quit_request": None})
                print("Quit from the bubble menu. Bye.")
                said = _save_recording(reloading=False)
                if said:
                    print(f"   (screen recording: {said})")
                os._exit(0)
    threading.Thread(target=quit_watch, daemon=True).start()
    # Paused or muted it still sends the level: the small bubble shows it hears (for "come back") while it stays paused.
    listener.on_level = lambda v: None if (listener.busy.is_set() or (s.answer is not None and s.setup_card is None)) else zoomer.level(v)

    muted = [bool(saved.get("muted"))]      # muted: it hears nothing but "Hey Bubbl, unmute"

    def on_partial(text):
        if muted[0]:
            return
        if creator.on_camera() and not (s.answer is not None or voice.strip_wake(text)[1] or getattr(listener, "_keyed", False)):
            prompter.hear(text)          # filming: the script follows, and what is said to the audience isn't shown in the bubble
            return
        # The words appear in the bubble while you are still saying them, so you can see it is getting you.
        if s.dictating is not None:
            # Dictating: the words go into the box while they are still being said, the way Windows' own dictation does it.
            d = s.dictating
            if d["pending"] == 0 and not re.match(r"^\W*(?:hey|ok(?:ay)?|hi)\b[\s,]*(?:free|fall|bubbl|bubble|$)", text, re.I) and not re.match(r"^\W*(?:free ?fall|bubbl|bubble)\b", text, re.I):
                try:
                    s.live_type(text)
                except Exception:
                    pass
        elif s.answer is not None:
            # an answer is awaited: the words still show live, and a sentence asked for fills in as it is said
            if not s.show_read((getattr(s, "read_prefix", "") + " " + text).strip(), listening=True):
                zoomer.bubble("", "voice", ttl=15, heard=text[-200:])
        elif not listener.busy.is_set():
            previewed[0] = True
            zoomer.bubble("", "voice", ttl=15, heard=text[-200:])      # what it is hearing: the grey microphone line, the reply comes under it
    listener.on_partial = on_partial
    previewed = [False]      # live words were shown for this utterance: the real transcript replaces them, whatever happens next
    def on_utterance(text, audio, detail):
        woke_u = bool(voice.strip_wake(text or "")[1])
        if text and not muted[0] and creator.on_camera():
            named_u = woke_u or (getattr(listener, "_keyed", False) and listener.ptt_vk is not None)
            creator.hear(text, listener.span, detail, named_u)      # "cut that", "new chapter, unboxing", a line said twice
            if not named_u: prompter.hear(text, True)
        heardlog.keep_recent(text, audio, woke_u)                    # the last hour, on this PC only (pruned below)
        if args.record:
            log_utterance(text, audio, detail, keep_audio=args.dev)   # the dev log: what was said to Bubbl; the rest only counted
    if args.record:
        listener.whisper.detail = True
    listener.on_utterance = on_utterance
    heardlog.prune_recent(); heardlog.prune_pictures(); pruned_at = [time.monotonic()]
    listener.start()
    def _warm():
        took, failed = warm_imports()
        print(f"   (ready: every module loaded in {took:.1f} s" + (f"; not here: {', '.join(failed)}" if failed else "") + ")")
    threading.Thread(target=_warm, daemon=True).start()
    print(f'Listening. Hold {ptt_key(saved)[1]} and speak.' if args.ptt else f'Listening. Say "Hey Bubbl, click Save", or hold {ptt_key(saved)[1]} and talk.' if listener.both else 'Listening. Say "Hey Bubbl, click Save".')
    print('Say "stop" while it is working to cancel, or just move the mouse. Ctrl+C quits.')

    want_setup = [False]

    def brain_watch():
        # Say so when a model is really connected: at start, and again whenever a new key is pasted into the menu.
        first = load_settings()
        if not first.get("setup_done"):
            until = time.time() + 1200               # a new Mac: the switches first, then the talking (it cannot hear anyone before that)
            while time.time() < until and zoomer.permissions_open(): time.sleep(1.0)
        if not first.get("welcomed"):
            save_settings({"welcomed": True})
            if not (first.get("claude_key") or first.get("brain_url") or os.environ.get("ANTHROPIC_API_KEY")):
                time.sleep(2.0)
                zoomer.panel("welcome")          # first run with no model: say what works now, and what a key adds
            if not args.no_setup and not first.get("setup_done"):
                want_setup[0] = True             # a brand-new install: offer the one-minute setup chat
        if announce_brain()[0]:
            time.sleep(4.0); offer_newer()           # a newer model of the kind in use: said once, in the bubble
        seen = os.path.getmtime(SETTINGS_FILE) if os.path.exists(SETTINGS_FILE) else 0
        while True:
            time.sleep(2.0)
            try:
                look_again()                         # no internet a minute ago, or a day since the list of models was read
                stamp = os.path.getmtime(SETTINGS_FILE)
                if stamp != seen:
                    seen = stamp
                    if load_settings().get("setup_request"):
                        save_settings({"setup_request": None}); want_setup[0] = True      # asked for from the right-click menu
                        seen = os.path.getmtime(SETTINGS_FILE)
                    if (load_settings().get("claude_key") or load_settings().get("brain_url")) and load_settings().get("key_ok") is None:
                        announce_brain(); seen = os.path.getmtime(SETTINGS_FILE)
            except OSError:
                pass
    threading.Thread(target=brain_watch, daemon=True).start()

    # Work happens on its own thread so the ears never close: you can add "and then..." or say "stop" while it is busy.
    jobs = queue.Queue()
    follow = [0.0]          # until this moment, a follow-up needs no wake phrase
    known = [False]         # the full wake phrase has been said in this run: from then on the name alone ("Bubbl, ...") is enough
    ptt_hint_at = [0.0]

    def ptt_spot(said):
        """Push to talk, and something said with no key held: only "Hey Bubbl" matters (2026-12-20). Its words are not shown or kept."""
        cfg = load_settings()
        if cfg.get("paused") or cfg.get("muted"):
            return
        cmd, woke = voice.strip_wake(said, name=False)
        if not woke:
            return
        if OUR_WAKEMODE.match(cmd.strip(" .!?,")):
            save_settings({"mode": "wake"}); print("   (listening: wake phrase, asked for without the key)")
            zoomer.bubble("Wake phrase: say Hey Bubbl, then what you want.", "happy", ttl=8); return
        if time.monotonic() - ptt_hint_at[0] < 180:
            return                                      # one reminder every few minutes at most
        ptt_hint_at[0] = time.monotonic(); print("   (push to talk: heard Hey Bubbl with no key held, reminded)")
        zoomer.bubble(f"I'm in push-to-talk mode: hold {ptt_key(cfg)[1]}, or say Hey Bubbl, switch to wake phrase", "listening", ttl=10)
    listener.ptt_spot = ptt_spot
    deaf = [False]          # the microphone is gone and the bubble is saying so
    held = [False]          # paused by a triple-click on the bubble

    def open_for():
        """How long Bubbl stays awake after the wake phrase or a request it acted on: Settings > Microphone (1-60 minutes)."""
        return awake_minutes() * 60.0
    open_until = [0.0]      # until this moment Bubbl is awake: a real request needs no wake phrase
    awake_sent = [-1.0]     # the awake time last shown on the bubble (its ring), so it is sent only when it changes

    def restart():
        said = _save_recording(reloading=True)           # Bubbl's own recorder (Windows) dies with this copy: saved first
        if said:
            print(f"   (screen recording: {said})")
        P.release_single(mutex)
        zoomer._send({"cmd": "restart"})            # the lens reloads too, in case its file changed
        time.sleep(1.5)
        subprocess.Popen([sys.executable] + sys.argv[1 if getattr(sys, "frozen", False) else 0:], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        os._exit(0)

    def stall_watch(ident, job):
        """A request with no reply after 3 s: write down where it is waiting (the line of Bubbl's own code), every 4 s
        until it moves on. (2026-12-19: "what time is it" took 29 s before it was even routed, and nothing said why.)"""
        import traceback
        time.sleep(3.0); said_at = None
        while job.get("running"):
            tm = getattr(s, "timing", None)
            if isinstance(tm, dict) and "shown" in tm:
                return
            frame = sys._current_frames().get(ident)
            if frame is None:
                return
            stack = traceback.extract_stack(frame)
            here = [f"{os.path.basename(fs.filename)}:{fs.lineno} {fs.name}" for fs in stack if not fs.filename.startswith("<")
                    and os.path.dirname(os.path.abspath(fs.filename)) in (HERE, os.path.join(HERE, "steer"))][-4:]
            if any(fs.filename.startswith("<frozen importlib") for fs in stack[-6:]):
                here.append("(importing a module)")
            line = f"slow: {time.monotonic() - job['t0']:.0f} s and no reply yet, waiting in " + " < ".join(reversed(here))
            print(f"   ({line})")
            if args.record:
                log_note(line)
            time.sleep(4.0)

    def worker():
        P.thread_init()                              # Windows: screen reading and speech both use COM, on this thread
        s.mouth = voice.Mouth(listener)
        while True:
            cmd, heard = jobs.get()
            listener.stop.clear()
            job = {"running": True, "t0": time.monotonic()}
            threading.Thread(target=stall_watch, args=(threading.get_ident(), job), daemon=True).start()
            try:
                before = screen.window_title(screen.foreground_window()) if s.headphones() else ""
            except Exception:
                before = ""
            try:
                s.run(cmd, heard)
                job["running"] = False
                tm = getattr(s, "timing", None); s.timing = None
                if tm and heard:
                    done = time.monotonic(); act = hands.ACTED_AT[0] if hands.ACTED_AT[0] >= tm["queued"] else None
                    line = (f"timing: pause {tm['ended'] - tm['spoke']:.2f}s" + (" (ended early)" if tm.get("early") else "") + f", words {tm['decoded'] - tm['ended']:.2f}s,"
                            f" routing {tm['queued'] - tm['decoded']:.2f}s, first action {(act - tm['spoke']) if act else 0:.2f}s after you stopped,"
                            + (f" reply shown {tm['shown'] - tm['spoke']:.2f}s," if tm.get("shown") else "") + f" done {done - tm['spoke']:.2f}s"
                            + (" (speaking on in the background)" if getattr(s.mouth, "speaking", False) else ""))
                    print(f"   ({line})")
                    if args.record: log_note(line)
                if s.headphones():
                    try:
                        if screen.window_title(screen.foreground_window()) != before:
                            s.narrate(s.where_now())           # headphone mode: the window changed, so say where they are now
                    except Exception:
                        pass
            except Exception as e:
                print(f"   (error: {type(e).__name__}: {e})")
                zoomer.release()
                zoomer.bubble("Something went wrong with that one.", "sad", ttl=8)
            finally:
                job["running"] = False                      # the stall watch stops here too, whatever happened
                if not cmd.startswith(schedule.MARK):           # a job set for later is no reason to start listening without the name
                    follow[0] = time.monotonic() + FOLLOW_UP
                    open_until[0] = time.monotonic() + open_for()
                if jobs.empty():
                    listener.busy.clear()
                if s.restart:
                    restart()

    threading.Thread(target=worker, daemon=True).start()
    creator.start(s); voice.HUSH[0] = creator.hush                # filming: Bubbl's own voice stays out of the video
    schedule.start(s, lambda c: (listener.busy.set(), jobs.put((c, None))),           # things set for later: run by the worker, when it is free
                   lambda: not listener.busy.is_set() and jobs.empty() and s.dictating is None and s.answer is None and s.setup_card is None and not getattr(listener, "talking", False))
    missed, last_beat = 0, 0.0
    stamps, last_look, bad = (watched_files() if args.dev else {}), 0.0, None
    if args.dev:
        print(f"Dev mode: recording every request to {SESSIONS}, reloading when the code changes.")
        import faulthandler, signal
        faulthandler.enable()                         # a crash in native code prints where Python was, not nothing (2026-12-21: Bubbl stopped with no word)
        def told_to_stop(sig, _frame):
            print(f"\nBubbl was told to stop by the system (signal {sig}). Bye."); log_note(f"stopped by signal {sig}")
            os._exit(1)
        for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
            if sig is not None:
                try: signal.signal(sig, told_to_stop)
                except (ValueError, OSError): pass
    if args.record:
        log_note("Bubbl started" + (" (dev mode)" if args.dev else ""))
    if not args.dev and not selfedit.available() and selfedit.pending() and selfedit.agent(load_settings()):
        s.say("You left me some feedback before. Say: work on my feedback.", "heard")      # saved by the installed app, now that this one can act on it
    while True:
        now = time.monotonic()
        busy, attentive = listener.busy.is_set(), now < max(follow[0] if awake_minutes() > 0 else 0.0, open_until[0] if not args.no_open else 0.0)   # awake time off: the name every time
        if not busy:
            try:
                s.tick_watches()                             # anything being checked on a timer
            except Exception as e:
                print(f"   (watch: {type(e).__name__}: {str(e)[:100]})")
        if args.dev and not busy and now - last_look > 1.5:
            last_look = now
            current = watched_files()
            changed = [f for f, m in current.items() if stamps.get(f) != m]
            if changed and current != bad:
                time.sleep(0.6)                              # an edit may still be landing: let it finish
                import py_compile
                try:
                    for f in changed:
                        py_compile.compile(f, doraise=True)
                except py_compile.PyCompileError as e:
                    bad = watched_files()                    # broken edit: keep running the old code, say so once
                    print(f"   (not reloading: {os.path.basename(f)} does not compile: {str(e)[:160]})")
                    zoomer.bubble(f"My new code has a mistake in {os.path.basename(f)}, so I'm staying on the old one.", "sad", ttl=10)
                    s.text_until = time.monotonic() + 8
                else:
                    print(f"   reloading: {', '.join(os.path.basename(f) for f in changed)} changed")
                    log_note(f"reloaded because {', '.join(os.path.basename(f) for f in changed)} changed")
                    zoomer.bubble("Updating myself...", "working", ttl=20)
                    time.sleep(0.8)
                    restart()
        cfg_m = load_settings()
        if now - pruned_at[0] > 180:
            pruned_at[0] = now; heardlog.prune_recent(); heardlog.prune_pictures()     # anything over an hour old goes, every few minutes
        listener.sensitivity = cfg_m.get("mic_sensitivity", "normal")      # Mic sensitivity, changed in the menu: at once
        mode_now = listen_mode(cfg_m); mode_now = "both" if mode_now == "ptt" and creator.on_camera() else mode_now       # filming: tags are said with no key held
        want_ptt = mode_now == "ptt"; want_vk = ptt_key(cfg_m)[0] if mode_now in ("ptt", "both") else None
        if want_ptt != bool(args.ptt) or getattr(listener, "ptt_vk", None) != want_vk or bool(getattr(listener, "both", False)) != (mode_now == "both"):
            args.ptt = want_ptt; listener.ptt_vk = want_vk; listener.both = mode_now == "both"     # how it listens, changed in Settings or by voice: at once
            print(f"   (listening: {listen_label(cfg_m)})")
        if (cfg_m.get("mic") or None) != mic_now[0]:                       # another microphone picked: switch now, no restart
            mic_now[0] = cfg_m.get("mic") or None; listener.device = mic_index(mic_now[0]); listener.reopen = True
            print(f"   (microphone: {mic_now[0] or 'the system default'})")
        if isinstance(cfg_m.get("mic_test"), (int, float)) and cfg_m["mic_test"] > mic_now[1]:
            mic_now[1] = cfg_m["mic_test"]; s.mic_test_until = now + 10.0                   # "Test my mic": the next thing heard is shown, not acted on
        paused = bool(load_settings().get("paused"))      # triple-click on the bubble: a full stop until it is clicked again
        if not (paused or cfg_m.get("muted")):            # the awake ring on the bubble: shown when it starts or is renewed, gone when it sleeps
            if now < open_until[0] and abs(open_until[0] - awake_sent[0]) > 0.5:
                awake_sent[0] = open_until[0]; zoomer.awake(open_until[0] - now, max(60.0, open_for()))
            elif now >= open_until[0] and awake_sent[0] > 0:
                awake_sent[0] = -1.0; zoomer.awake(0)
        else:
            awake_sent[0] = 0.0 if now < open_until[0] else -1.0          # paused or muted: its own sign wins; shown again after
        if paused and not held[0]:
            listener.stop.set(); zoomer.release()         # whatever it was doing is cancelled
            print("   (paused)")
        elif held[0] and not paused:
            print("   (carrying on)")
        held[0] = paused
        was, muted[0] = muted[0], bool(load_settings().get("muted")) or paused
        # Muted, it still listens, but only for "Hey Bubbl, unmute". With "stop listening completely"
        # chosen, the microphone itself is closed while muted, and only a double-click on the bubble brings it back.
        if hasattr(listener, "off"):
            # Paused still listens, for "Hey Bubbl, unpause" only (2026-12-18: with the microphone off it could only be clicked back).
            # "Stop listening completely" while muted is the one state that is truly off.
            if muted[0] and load_settings().get("mute_off") and not paused:
                listener.off.set()
            else:
                listener.off.clear()
        if muted[0] and (not was or now - last_beat > 5):
            last_beat = now
            # The sentence once, when it starts (the bubble shrinks back after a moment); after that only the small bubble with its sign:
            # pause bars, or the crossed-out microphone. (Sent every 5 s, the sentence kept the card open for good.)
            zoomer.topic = None; zoomer.bubble(("Paused" if paused else "Muted") if not was else "", "muted", ttl=15, mark="paused" if paused else "muted")
            follow[0] = open_until[0] = 0.0
        elif was and not muted[0]:
            last_beat = 0.0
            zoomer.bubble("Listening", "happy", ttl=6); s.text_until = now + 0.8
        if want_setup[0] and not busy and s.dictating is None:
            want_setup[0] = False
            listener.busy.set(); jobs.put((SETUP, None))
        elif want_name[0] and not busy and s.dictating is None:
            want_name[0] = False
            listener.busy.set(); jobs.put((NAMEJOB, None))
        d = s.dictating
        if d is not None and getattr(listener, "talking", False):
            d["last"] = now; d["warned"] = False                 # still talking: not finished
        if d is not None and d["chunks"] and not busy and d["chatty"] and not d["careful"] and not d["hold"] and load_settings().get("auto_send", True) and jobs.empty():
            # You stopped, and the last thing said was a whole sentence: the message is done. Say so, wait a beat, then send it.
            quiet = now - d["last"]; whole = "".join(d["chunks"]).rstrip()[-1:] in ".!?"
            if whole and quiet > 2.4 and not d["warned"]:
                d["warned"] = True; d["shown"] = "Sending in a moment. Keep talking, or say wait."
                zoomer.bubble(d["shown"], "working", ttl=15)
            if whole and quiet > 4.6:
                d["last"] = now; jobs.put((DICT + AUTO_SEND, None))
        if s.dictating is not None and jobs.empty() and (zoomer.ping() or {}).get("frame_closed"):
            jobs.put((DICT + "done", None)); s.dictating["last"] = now       # the X on the frame was pressed
        if s.dictating is not None and not busy and now - s.dictating["last"] > 90:
            jobs.put((DICT + "done", None))          # nothing said for a while: stop typing what is heard
            s.dictating["last"] = now
        if s.dictating is not None and now - last_beat > 4 and not getattr(listener, "talking", False):
            last_beat = now                          # keep the bubble up, saying it is still taking dictation
            s.show_words()
        elif not busy and now >= s.text_until and now - last_beat > 5:
            zoomer.topic = None                      # at rest it is a plain clear bubble again
            try:                                     # tell the recogniser which app names to expect, so "Claude" is not heard as "cloud"
                names = []
                for _, title in screen.list_windows():
                    words = [w for w in "".join(ch if ch.isalnum() else " " for ch in title).split() if len(w) >= 4]
                    names += [w for w in (words[:1] + words[-1:]) if w not in names]
                names = [n for n in FAVOURITES if n not in names] + names
                known = list(dict.fromkeys(["BREPcode"] + list(apps.LEARNED.values())))[:4]       # the names it misheard before ("prep code", "Bamboo Labs")
                sites = [re.sub(r"^https?://(?:www\.)?", "", str(u)).split("/")[0] for u in load_settings().get("sites_opened", [])[-3:]]
                listener.whisper.prompt = f"Hey {voice.wake_name()}, type into Claude. OK {voice.wake_name()}, click Save. Apps: " + ", ".join(names[:10] + [k for k in known if k not in names]) + "." + \
                                          (" Sites: " + ", ".join(dict.fromkeys(sites)) + "." if sites else "")
            except Exception:
                pass
            last_beat = now                          # the bubble's heartbeat; lavender while it is still paying attention
            missed = 0 if zoomer.bubble("", "heard" if attentive else "listening", ttl=15) else missed + 1
            if missed >= 2:
                return                               # OK Zoomer was closed (tray icon > Exit), so Bubbl goes too
        if getattr(listener, "lost", False) != deaf[0]:
            deaf[0] = not deaf[0]                     # the microphone went away, or came back: say which, so silence is never a mystery
            print(f"   (microphone {'lost' if deaf[0] else 'back'})")
            zoomer.bubble("I can't hear: the microphone is gone. I'll keep trying." if deaf[0] else "I can hear again.", "sad" if deaf[0] else "happy", ttl=600 if deaf[0] else 6)
            s.text_until = now + (600 if deaf[0] else 3)
        heard = listener.next(timeout=1.0)
        if heard is None:
            continue
        if not heard:
            last_beat = 0.0                          # just a noise: let the bubble relax again
            continue
        if time.monotonic() < getattr(s, "mic_test_until", 0.0):
            # "Test my mic": what it heard, shown to the person who asked (never written to the log), and nothing done
            s.mic_test_until = 0.0; woke_t = bool(voice.strip_wake(heard)[1])
            save_settings({"mic_test_result": {"at": time.time(), "text": heard.strip()[:200], "woke": woke_t, "level": round(float(getattr(listener, "last_level", 0.0)), 4)}})
            zoomer.bubble(("I heard my name. " if woke_t else "I heard you, but not my name. ") + "That's the test done.", "happy" if woke_t else "heard", ttl=6, heard=heard.strip()[:200])
            continue
        if muted[0]:
            if wake_back(heard):
                print(f"\n> {heard.strip()[:60]}   (back: {'unpause' if paused else 'unmute'})"); save_settings({"muted": False, "paused": False})
                if not args.no_open and awake_minutes() > 0:
                    open_until[0] = now + open_for()     # back by the wake phrase: awake, so the next request needs no wake phrase (2026-12-20)
            elif args.record:
                log_note(f"{'paused' if paused else 'muted'}, left alone ({len(heard.split())} words)")      # never the words: it was not said to Bubbl
            continue                                 # paused or muted: everything else goes unheard
        note_heard(heard)
        if s.answer is not None:
            # what it finally heard, shown even when it is wrong: the read-along's result, or the words themselves
            if not s.show_read((getattr(s, "read_prefix", "") + " " + heard).strip(), final=True):
                zoomer.bubble("", "heard", ttl=6, heard=heard[-200:])
            s.answer.put(heard)                      # a yes or no is being waited for
            continue
        if s.dictating is not None:
            s.dictating["pending"] += 1
            jobs.put((DICT + heard, heard))          # dictating: every phrase goes straight to the box, no wake phrase
            continue
        heard, (cmd, woke) = unglue(heard), addressed(heard, args.ptt, known[0])
        if not woke and not args.ptt:
            rest, named = voice.strip_wake(heard, name=True)
            if named and (voice.COMMANDISH.match(rest) or DICT_WISH.match(rest.strip().rstrip(".!?")) or known_whole("hey freefall " + rest) or tidy.sure(rest)):
                cmd, woke = rest, True               # "Bubbl, open Notepad": the recogniser often drops the "Hey"; the name plus a clear request is enough
        if not woke and (creator.took(heard) or creator.on_camera()) and not (busy and voice.STOP.match(heard)) and not (timers.ringing() and timers.HUSH.match(heard.strip().rstrip(".!?"))) and not prompter.waiting():
            last_beat = 0.0; previewed[0] = False            # filming, and said to the audience: never a request, never answered
            if args.record: log_note(f"on camera ({len(heard.split())} words)")
            continue
        unsure = False
        if woke and not args.ptt:
            known[0] = known[0] or bool(voice.WAKE.match(heard))
            if not args.no_open:
                open_until[0] = now + open_for()     # the wake phrase opens the conversation by itself: a minute to follow up without saying it again
        stay_open = not args.no_open and awake_minutes() > 0
        said_plain = voice.strip_wake(heard)[0].strip().rstrip(".!?") if woke else heard.strip().rstrip(".!?")
        if (woke or now < open_until[0]) and (OUR_SLEEP.match(said_plain) or (not woke and OUR_HUSH.match(said_plain))):
            open_until[0] = follow[0] = 0.0; awake_sent[0] = -1.0     # "go to sleep", "that's all": asleep until the wake phrase
            print("\n> go to sleep   (asleep: wake phrase only)"); zoomer.awake(0); last_beat = 0.0
            continue
        mins = awake_for_said(said_plain) if (woke or now < open_until[0]) else False
        if mins is not False:
            if mins: save_settings({"awake_minutes": mins})
            open_until[0] = now + (mins or awake_minutes() or AWAKE_DEFAULT) * 60.0
            print(f"\n> stay awake   (awake for {int((open_until[0] - now) // 60)} minutes)")
            zoomer.bubble(f"Awake for {int(round((open_until[0] - now) / 60))} minutes.", "happy", ttl=3); s.text_until = now + 2.5
            continue
        # Awake, without the name: only a real request is taken. Room chatter is left quietly, never answered and never
        # sent anywhere, in AI mode too (2026-12-19).
        if not woke and stay_open and (busy or now < open_until[0]) and heard_as_request(heard):
            cmd, woke, unsure = heard, True, True    # the conversation is open: taken as for Bubbl, but marked as unsure (a stray word or two is not taken at all)
        if not woke and schedule.STATE["doing"] and voice.STOP.match(heard):
            cmd, woke = heard, True                  # a job set for later is about to take the mouse, and just said "say stop"
        if not woke and (busy or attentive) and voice.COMMANDISH.match(heard):
            cmd, woke = heard, True                  # a follow-up: no wake phrase needed
        fix = "" if woke else mycity.is_fix(s, heard)
        if fix:
            cmd, woke, unsure = heard, True, fix == "maybe"   # "no, Tacoma", right after it told them which city it guessed
        if not woke and time.monotonic() < getattr(s, "asked_until", 0) and len(heard.split()) >= 1:
            cmd, woke, unsure = heard, True, True    # Bubbl asked something a moment ago: this is the answer
        if not woke and (getattr(s, "scroller", None) or {}).get("on") and OUR_SCROLL_PACE.match(heard.strip().rstrip(".!?").lower()):
            cmd, woke, unsure = heard.strip().rstrip(".!?"), True, False       # scrolling to read along: "faster", "slower", "stop" need no wake phrase
        if not woke and timers.ringing() and timers.HUSH.match(heard.strip().rstrip(".!?")):
            cmd, woke, unsure = heard.strip().rstrip(".!?"), True, False       # a timer is ringing: "stop" or "OK" is enough
        if not woke and SLIDE_SAID.search(heard) and len(heard.split()) <= 12:
            try:
                if "slide show" in screen.window_title(screen.foreground_window()).lower():
                    cmd, woke, unsure = heard, True, False       # presenting: "next slide" is all anyone should have to say
            except Exception:
                pass
        meant = getattr(s, "_meant_me", None)
        if not woke and meant and now - meant[1] < 10 and voice.YES.match(heard.strip()):
            cmd, woke, unsure = meant[0], True, False          # "Did you mean me?" "Yes": the request said a moment ago, now taken
        if meant and (woke or now - meant[1] >= 10):
            s._meant_me = None
        if not woke:
            last_beat = 0.0                          # not for us: stop showing "hearing"
            chatter = [t for t in getattr(s, "_chatter", []) if now - t < 20]       # others talking: unnamed, not requests, just now
            mine = mine_unnamed(heard) or (quick_unnamed(heard) if len(chatter) <= 1 else "")
            if not mine:
                s._chatter = chatter + [now]
            if mine and now - getattr(s, "_hinted", 0.0) > 20:
                s._hinted = now; s._meant_me = (mine, now)
                if args.record:
                    log_note(f"heard, no wake phrase ({len(heard.split())} words; asked: did you mean me?)")
                zoomer.bubble("Did you mean me? Say yes.", "heard", ttl=8, heard=heard.strip()[:200]); previewed[0] = False
                continue
            if args.record:
                # Speech not said to Bubbl is never written down, in any mode: only that something was heard, and how long
                # it was (2026-12-19: the dev log held a private conversation from the room, word for word).
                log_note(f"heard, no wake phrase ({len(heard.split())} words)")
            if voice.sounds_like_a_command(heard) and now - getattr(s, "_hinted", 0.0) > 20:
                # It sounds like a request, but the wake phrase was not heard: say so in the bubble (not out loud), instead of nothing
                s._hinted = now
                zoomer.bubble(f"That sounded like a request, but not my name, so I left it. Say Hey {voice.wake_name()} first.", "heard", ttl=7, heard=heard.strip()[:200])
            elif previewed[0]:
                zoomer.bubble("", "listening", ttl=9, heard=heard.strip()[:200])     # the live guess is replaced by what was really said
            previewed[0] = False
            continue
        previewed[0] = False
        # Don't act on half a sentence: if it trails off on "and", "into", a comma... wait for the rest.
        plain_cmd = cmd.strip().rstrip(".!?")
        short_order = bool(voice.COMMANDISH.match(cmd)) and len(cmd.split()) <= 7 or (bool(DICT_ASK.match(plain_cmd)) and len(plain_cmd.split()) > 1) \
            or known_whole(heard) or known_whole("hey bubbl " + cmd) or sounds_finished("hey bubbl " + cmd, late=True) \
            or (getattr(listener, "early_last", False) and sounds_finished(heard))       # finished after the full pause: no second 1.2 s wait    # whole, or closed off at the first pause: no waiting to see if more is coming
        if not busy and cmd and not args.ptt and not short_order:
            # People pause mid-thought. Before acting, give them a moment to go on: if they start talking again, it is all one request.
            deadline = time.monotonic() + 1.2
            while time.monotonic() < deadline:
                if getattr(listener, "talking", False):
                    more = listener.next(timeout=14)
                    if not more:
                        break
                    note_heard(more)
                    cmd = f"{cmd} {voice.strip_wake(more)[0] or more}".strip(); deadline = time.monotonic() + 1.2
                    zoomer.bubble("", "voice", ttl=15, heard=cmd[-200:])
                else:
                    time.sleep(0.05)
        while not busy and (not cmd or voice.UNFINISHED.search(cmd)):
            trailing = False
            if not cmd:
                if not creator.hush(): P.beep(880, 70)
            zoomer.bubble("" if cmd else "Listening...", "heard", ttl=10, heard=(f"{cmd} ..." if cmd else None))
            more = listener.next(timeout=1.4 if trailing else (6 if not cmd else 3))
            if not more:
                if not cmd:
                    # Woken, then nothing: never left hanging on "Listening..." (2026-12-19 "hears Hey Bubble then freezes").
                    # It says so, and stays awake, so the request can come without the name.
                    open_until[0] = max(open_until[0], time.monotonic() + max(60.0, open_for()))
                    zoomer.bubble("Still here, what do you need?", "heard", ttl=8); s.text_until = time.monotonic() + 6
                    print("   (woken, nothing asked: still here, awake)")
                break
            note_heard(more)
            cmd = f"{cmd} {voice.strip_wake(more)[0]}".strip()
        cmd = cmd.strip()
        if not cmd:
            continue
        if voice.STOP.match(cmd) and not creator.not_stop(cmd) and not schedule.not_stop(cmd, busy) and not timers.CANCEL.match(normalize(cmd)) and (busy or not timers.wanted(normalize(cmd))):      # "cancel the timer" is for the timer
            listener.stop.set()
            zoomer.release()
            continue
        if cmd.lower().rstrip(".!") in ("quit freefall", "exit freefall", "goodbye"):
            said = _save_recording(reloading=False)
            if said:
                print(f"   (screen recording: {said})")
            zoomer.bubble("Bye.", "heard", ttl=3)
            time.sleep(1.0)
            zoomer.bubble_hide()
            return
        cmd = tidy_heard(cmd)
        try:                                         # the window in front as it was said: keys like Alt+F4 go there or nowhere
            fg = screen.foreground_window(); s.target_at_heard = (fg, screen.window_title(fg) if fg else "", time.monotonic())
        except Exception:
            s.target_at_heard = None
        listener.busy.set()
        mark_heard(cmd, "asked")
        tm = dict(getattr(listener, "timing", None) or {})
        s.timing = dict(tm, queued=time.monotonic()) if tm else None      # end of speech to first action to done, printed when the job ends
        creator.asked(cmd)                           # filming: what was asked, and when, is worth finding again in the edit
        jobs.put(((UNSURE if unsure else "") + cmd, heard))

def run_script():
    """python freefall.py ... (the trampoline at the top of this file lands here)."""
    try:
        main()
    except KeyboardInterrupt:
        zoomer.release()
        zoomer.bubble_hide()
        sys.exit(0)
