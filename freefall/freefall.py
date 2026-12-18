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
import random
import re
import subprocess
import sys
import threading
import time

import appdir  # noqa: F401   first: moves settings from the old FreeFall folder to Bubbl's, once
import brain
import hands
import screen
import ctypes
import apps
import brepcode
import everyday
import topics
import selfedit
import zoomer
import extras
import clips
import textmove
import voice            # light: numpy only; the microphone and models load when listening starts
import brepbubble
import turbo            # an optional second, very fast model for quick requests and look-ups
import jev              # JEV mode: a System One decision model (TypeSafe Jev or Cloudflare Clef) for quick calls
import sight            # what the camera sees, and where the eyes are looking
import images           # pictures made on request, with a Gemini key of their own
import knowme           # Know me: bookmarks, recent folders, apps; each off until switched on, sent only in AI mode
import keyspeak         # keys said aloud ("press alt F4", "control shift T") and the everyday actions in words
import mailfields       # filling out an email by voice: to, subject, words, cc, attach, read back, send after a yes
import livefacts        # live look-ups: flight and hotel prices, stocks, read off a new browser tab
import bluetooth        # Bluetooth by voice: list, connect, disconnect, pair (Windows' own API, nothing installed)
import videos           # videos made on request (Gemini Omni Flash, paid tier), with the same Gemini key
import outputs          # which kind of output a request wants: a made picture, marks on the screen, a window, or an answer
import lensshape        # any outline for the OK Zoomer lens: heart, star, a letter, an emoji, or a shape the AI draws
import timers           # big on-screen countdowns, several at once
import common           # built-in answers with no AI: the time anywhere, dates, weather, sums, conversions, chance, the FAQ

# Written by the bubble menu (double-click the bubble). Shared with OK Zoomer.
SETTINGS_FILE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "settings.json")
OUR_SETTINGS = re.compile(r"^(?:open |show |go to )?(?:the )?(?:free ?fall|bubbl|bubble) (?:settings|menu)$|^settings$", re.I)
OUR_FAQ = re.compile(r"^(?:open |show )?(?:the )?(?:(?:free ?fall|bubbl|bubble) )?(?:faq|faqs|f a q|help)$|^what can (?:you|i) (?:do|say)$", re.I)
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
OUR_PASTE_HERE = re.compile(_LEADIN + r"paste(?: in)? (?:it|that|this|them|the (?:comment|text|paragraph|sentence|words|link|clip|clipboard)|what i (?:just )?copied)?(?: (?:here|in here|in|there))?$|" + _LEADIN + r"paste$", re.I)
OUR_NEW_NOTE = re.compile(_LEADIN + r"(?:do|open|make|start|get|create|give me)(?: like)? (?:a |an )?(?:entirely |brand |completely )?new (?P<app>notepad|note|text file|word document|document|doc|tab|window|browser tab|chrome tab)"
                          r"(?: (?:in|on|of) (?P<in>notepad|chrome|the browser|word|edge))?(?:,? (?:and )?(?:then )?(?P<paste>paste (?:it|that|the comment|the text|what i copied)(?: in| there| into it)?))?(?: please)?$", re.I)
OUR_SAVE_DESKTOP = re.compile(r"^(?:(?:can you|could you|please|now|and)\s+)*(?:save|put|copy|drop|export)(?: a copy of)? (?P<what>it|that|this|them|both|the picture|the image|the photo|the video|the clip|the model|the picture and (?:the )?video|the video and (?:the )?picture|both of them)"
                              r" (?:to|on|onto) (?:my |the )?desktop$", re.I)
OUR_WHERE = re.compile(r"^(?:where am i|what(?:'s| is) (?:in front|on (?:my |the )?screen|open)(?: (?:right )?now)?|what am i looking at|what window is (?:this|open|in front))$", re.I)
OUR_SIMPLE = re.compile(r"^(?:turn |switch )?(?:on |off )?(?:the )?simple (?:replies|answers|mode|response mode|responses)(?: mode)?(?: on| off)?$"
                        r"|^(?:keep it short|keep (?:your )?(?:answers|replies) short|shorter (?:answers|replies)|be brief|less talking)$"
                        r"|^(?:give me )?(?:full|longer|normal|detailed) (?:answers|replies)(?: again)?$|^(?:stop|turn off) (?:the )?simple (?:replies|answers|mode)$", re.I)
OUR_OPEN_LOOKUP = re.compile(r"^(?:open|show me|go to|read) (?:that|it|the source|the page|the article|more|the link)(?: page| article)?$|^(?:tell me |show me )?more$", re.I)
OUR_WINDOW = re.compile(r"^(minimi[sz]e|maximi[sz]e|restore|close) (?:the |my |this )?(.*?)(?: window| app)?$", re.I)
OUR_SEARCH = re.compile(r"^(?:search|google|look up)(?: the web| online)?(?: for)? (?!(?:my |the |this |that )?(?:inbox|mail|e-?mail|mailbox|computer|pc|files|c drive|hard drive|laptop|page|document|doc|file|folder)\b)(.+)$", re.I)
# "minimize Claude and search for bubble tea": split where the next words start a new instruction
AND_SPLIT = re.compile(r"\s*(?:,\s*)?\b(?:and then|and also|then|and)\s+(?=(?:click|press|hit|type|write|scroll|open|close|switch|go to|select|"
                       r"minimi[sz]e|maximi[sz]e|restore|search|google|look up|read|tell|ask|show|save|copy|paste)\b)", re.I)
OUR_BUBBLE = re.compile(r"^(?:make|turn|change|set|switch) (?:the |your |my )?bubble(?: colou?r)?(?: to| into)? (?:be )?(?:a )?(dark|clear|light|normal|see.?through|"
                        r"blue|pink|purple|green|red|orange|yellow|gold|teal|white)(?: mode| colou?red?)?$|^(dark|light|clear) (?:mode )?bubble$|^bubble (dark|light|clear) mode$", re.I)
# How visible Bubbl is while it works (the "presence" setting, 0 to 4). Group 1: a number said outright.
PRESENCE_NAMES = ("Out of sight", "Quiet", "Normal", "Show me", "Front and centre")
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
OUR_DRAW_CLOSE = re.compile(r"^(?:close|hide|put away|done with|finish|get rid of|remove|dismiss|clear)(?: the| my| your| that| this)? (?:drawing|sketch|sketch ?pad|canvas|board|whiteboard|diagram|chart|shape|model|picture|image|card|bubble window|freefall window|overlay|zoom|close-? ?up|magnified (?:view|bit|part)|magnifier)(?: .*)?$"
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
    class LASTINPUTINFO(ctypes.Structure): _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    info = LASTINPUTINFO(); info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)): return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)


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
# Folders and files, by name. Local: it looks in the folder that is open, then in Documents, Desktop and Downloads.
HOMES = {"documents": 5, "document": 5, "docs": 5, "desktop": 0, "music": 13, "videos": 14, "video": 14, "pictures": 39, "photos": 39, "downloads": None}
OUR_HOME = re.compile(r"^(?:open|show|go to|go into|browse(?: to)?)(?: up)? (?:the |my )?(documents?|docs|music|videos?|pictures|photos|downloads)(?: folder)?$"
                      r"|^(?:open|show|go to|go into|browse(?: to)?) (?:the |my )?(desktop) folder$|^(?:open|go to|go into|browse(?: to)?) (?:the |my )(desktop)$", re.I)
OUR_FOLDER = re.compile(r"^(?:open|show|go to|go into|go in|go inside|browse(?: to)?|look in)(?: up)? (?:the |my )?(.+?) folder$|^go (?:into|in|inside) (?:the |my )?(.+)$", re.I)
OUR_UP = re.compile(r"^(?:go )?(?:up|back)(?: a| one)? (?:folder|level)$|^go up$", re.I)
KINDS_OF_FILE = {"powerpoint": (".pptx", ".ppt"), "power point": (".pptx", ".ppt"), "word document": (".docx", ".doc"), "word doc": (".docx", ".doc"), "excel sheet": (".xlsx", ".xls", ".csv"), "excel file": (".xlsx", ".xls", ".csv"),
                 "deck": (".pptx", ".ppt", ".key", ".odp"), "presentation": (".pptx", ".ppt", ".odp"), "slides": (".pptx", ".ppt"), "slide show": (".pptx", ".ppt"), "slideshow": (".pptx", ".ppt"),
                 "document": (".docx", ".doc", ".odt", ".rtf", ".txt", ".md"), "doc": (".docx", ".doc", ".txt"), "letter": (".docx", ".doc"), "spreadsheet": (".xlsx", ".xls", ".csv"), "workbook": (".xlsx", ".xls"),
                 "pdf": (".pdf",), "picture": (".png", ".jpg", ".jpeg", ".gif", ".webp"), "photo": (".jpg", ".jpeg", ".png", ".heic"), "video": (".mp4", ".mov", ".mkv"), "model": (".stl", ".3mf", ".step", ".obj"), "file": ()}
OUR_FILE = re.compile(r"^(?:open|open up|pull up|bring up|find|show me|launch|load|locate|where(?:'s| is)) (?:the |my |that )?(.+?) (" + "|".join(sorted(KINDS_OF_FILE, key=len, reverse=True)) + r")(?: (?:file|one))?(?: (?:that(?:'s| is|s) )?(?:on|in|from) (?:my |the )?(?:desktop|documents|downloads|computer|pc|recents?|recent (?:files|things|documents)))?$", re.I)


def home_folder(name):
    """Where one of the personal folders really is on this PC (they are often moved, to OneDrive for one)."""
    code = HOMES.get(name.lower())
    if code is None:
        return os.path.join(os.path.expanduser("~"), "Downloads")
    buf = ctypes.create_unicode_buffer(260)
    return buf.value if ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, buf) == 0 and buf.value else os.path.join(os.path.expanduser("~"), name.title())


def explorer_at(hwnd):
    """The File Explorer view for a window, and the folder it is showing: (view, path), or (None, None)."""
    try:
        import comtypes.client
        views = comtypes.client.CreateObject("Shell.Application").Windows()
        for i in range(int(views.Count)):
            try:
                view = views.Item(i)
                if view is not None and int(view.HWND) == int(hwnd):
                    import urllib.parse, urllib.request
                    url = str(view.LocationURL or "")
                    return view, (urllib.request.url2pathname(urllib.parse.urlparse(url).path) if url.startswith("file:") else None)
            except Exception:
                continue
    except Exception:
        pass
    return None, None


def _name_score(asked, name):
    """How well a spoken name fits a file or folder name: words in common, with a little room for how it was heard."""
    want = [w for w in re.findall(r"[a-z0-9]+", asked.lower()) if w not in ("the", "my", "a", "and", "of", "for")]
    have = re.findall(r"[a-z0-9]+", os.path.splitext(name)[0].lower())
    if not want or not have:
        return 0.0
    hit = sum(1.0 if w in have else 0.7 if any(h.startswith(w) or w.startswith(h) for h in have if len(h) > 2 and len(w) > 2) else 0.6 if screen._bones(w) in [screen._bones(h) for h in have] else 0.0 for w in want)
    return hit / len(want) - 0.03 * max(0, len(have) - len(want))


def find_place(asked, roots, folders=True, exts=(), depth=3, limit=6000):
    """The folder or file under these roots whose name best fits what was asked for. Nearest roots win ties."""
    best, seen = (0.0, None), 0
    for rank, root in enumerate(r for r in roots if r and os.path.isdir(r)):
        base = root.rstrip("\\/").count(os.sep)
        for here, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d.lower() not in ("node_modules", "appdata", "__pycache__", "venv", ".venv")]
            if here.count(os.sep) - base >= depth:
                dirs[:] = []
            for n in (dirs if folders else files):
                seen += 1
                if not folders and exts and not n.lower().endswith(exts):
                    continue
                sc = _name_score(asked, n) - 0.02 * rank - 0.01 * (here.count(os.sep) - base)
                if sc > best[0]:
                    best = (sc, os.path.join(here, n))
            if seen > limit:
                break
    return best[1] if best[0] >= 0.6 else None


def recent_file(asked, exts=()):
    """A file opened lately, wherever it lives: Windows keeps a shortcut to each one, so a deck in some far-off folder can still be found by name."""
    folder = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    best = (0.0, None)
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith(".lnk")]
    except OSError:
        return None
    for n in names:
        real = n[:-4]
        if exts and not real.lower().endswith(exts) or not os.path.splitext(real)[1]:
            continue
        sc = _name_score(asked, real)
        if sc > best[0]:
            best = (sc, os.path.join(folder, n))
    if best[0] < 0.6:
        return None
    try:
        import win32com.client
        target = win32com.client.Dispatch("WScript.Shell").CreateShortcut(best[1]).TargetPath
        return target if target and os.path.isfile(target) else None
    except Exception:
        return None


def indexed_file(asked, exts=()):
    """A file anywhere in this person's folders, found through the Windows search index (the one the Start menu uses): no walking the disk.
    The best fit by name, the most recently changed first among equals. None when nothing fits well."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", asked) if w.lower() not in ("the", "my", "a", "and", "of", "for", "file")]
    if not words:
        return None
    try:
        import pythoncom, win32com.client
        pythoncom.CoInitialize()
        con = win32com.client.Dispatch("ADODB.Connection"); con.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
        home = os.path.expanduser("~").replace("\\", "/")
        like = " AND ".join(f"System.FileName LIKE '%{w.replace(chr(39), '')}%'" for w in words[:4] if len(w) > 1)
        kinds = (" AND (" + " OR ".join(f"System.FileExtension = '{e}'" for e in exts) + ")") if exts else ""
        rs = win32com.client.Dispatch("ADODB.Recordset")
        rs.Open(f"SELECT TOP 40 System.ItemPathDisplay, System.FileName FROM SystemIndex WHERE SCOPE='file:{home}' AND System.FileAttributes <> 16 AND {like}{kinds} ORDER BY System.DateModified DESC", con)
        found = []
        while not rs.EOF:
            found.append((rs.Fields.Item(0).Value, rs.Fields.Item(1).Value)); rs.MoveNext()
        rs.Close(); con.Close()
    except Exception:
        return None
    best = (0.0, None)
    for i, (path, name) in enumerate(found):
        if not path or "\\appdata\\" in path.lower() or "\\.git\\" in path.lower() or "node_modules" in path.lower():
            continue
        sc = _name_score(asked, name) - 0.002 * i
        if sc > best[0]:
            best = (sc, path)
    return best[1] if best[0] >= 0.6 and best[1] and os.path.exists(best[1]) else None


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
        ps(f"Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={want}}} | Out-Null")
        return want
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
                       r"stop using (?:the )?(?:a ?i|api|key|model)|(?:turn|switch) (?:the )?(?:api|key|model) off|(?:turn|switch) off (?:the )?(?:api|key|model))$", re.I)
OUR_AI = re.compile(r"^(?:" + _INTO + r"(?:a ?i|paid|smart|full|pro|claude) mode|(?:turn|switch) (?:the )?(?:a ?i|api|key|model) (?:back )?on|(?:turn|switch) on (?:the )?(?:a ?i|api|key|model)|"
                    r"a ?i on|use (?:the )?(?:a ?i|api|key|model)(?: again)?|(?:leave|exit|turn off) basic(?: mode)?)$", re.I)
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
    if len(plain.split()) > 12 or len(clauses(plain)) > 1:
        return False                                       # long or several steps: give them the full pause
    return bool(local_key(plain) or everyday.whole(plain) or OUR_SLIDE_N.match(plain) or any(rx.match(plain) for rx, _ in OUR_SLIDES)
                or OUR_SLIDE_DEL.match(plain) or OUR_SHOW_BACK.match(plain) or OUR_SLIDE_READ.match(plain) or OUR_READ_SCROLL.match(plain)
                or OUR_SCROLL_PACE.match(plain) or jiggle_wanted(plain)[0] or OUR_JIGGLE_OFF.match(plain) or OUR_EYES_ON.match(plain) or OUR_EYES_OFF.match(plain) or DICT_ASK.match(plain)
                or (OUR_OPEN.match(plain) and apps.find(OUR_OPEN.match(plain).group(2))))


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


FAVOURITES = []        # the apps this person said they use most (setup chat): the first place to look when a name is unclear
_installed = []


def installed_apps():
    """Names of the programs in the Start menu, read once."""
    if not _installed:
        for root in (os.path.join(os.environ.get("PROGRAMDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
                     os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")):
            for _, _, files in os.walk(root):
                for f in files:
                    name = os.path.splitext(f)[0]
                    if f.lower().endswith(".lnk") and not re.search(r"uninstall|readme|help|website|license|documentation", name, re.I) and name not in _installed:
                        _installed.append(name)
        for name in app_ids():           # Store apps (Claude, Teams, WhatsApp...) have no shortcut in those folders
            if name not in _installed:
                _installed.append(name)
        _installed.append("")           # looked, even if nothing was found
    return [n for n in _installed if n]


_APP_IDS = {}


def is_app_window(name, title):
    """Is this window title the app called `name`? "Claude" yes; "Claude Play - File Explorer" no."""
    n, t = name.lower().strip(), title.lower().strip()
    return t == n or any(t.endswith(sep + n) or t.startswith(n + sep) for sep in (" - ", " | ", " \u2013 ", " \u2014 "))      # "BREPcode | Type it..." puts its name first


def app_ids():
    """Every app Windows lists under All apps, Store apps included: {name: how to start it}. Read once."""
    if not _APP_IDS:
        try:
            import comtypes, comtypes.client
            try: comtypes.CoInitialize()
            except Exception: pass
            folder = comtypes.client.CreateObject("Shell.Application").NameSpace("shell:AppsFolder")
            for item in folder.Items():
                name, path = str(item.Name or ""), str(item.Path or "")
                if name and path and not re.search(r"uninstall|readme|help|website|license|documentation", name, re.I):
                    _APP_IDS.setdefault(name, path)
        except Exception as e:
            print(f"   (could not read the app list: {type(e).__name__})")
        _APP_IDS.setdefault("", "")
    return {k: v for k, v in _APP_IDS.items() if k}


def installed_id(spoken):
    """(name, start id) of the installed app someone named ("claude", "the claude app"), or None. Exact name first, then one
    whose name starts with it ("teams" -> "Microsoft Teams" counts too, as its last word)."""
    said = re.sub(r"\b(?:the|my|app|application|program|desktop|for me|please)\b", " ", spoken.lower())
    said = " ".join(said.split())
    if len(said) < 3:
        return None
    ids = app_ids()
    for name, aid in ids.items():
        if name.lower() == said or name.lower().replace(" ", "") == said.replace(" ", ""):
            return name, aid
    for name, aid in ids.items():
        words = name.lower().split()
        if name.lower().startswith(said + " ") or (len(words) == 2 and words[1] == said):
            return name, aid
    return None


def favourite(spoken):
    """The app this person uses that an unclear word most likely means ("cloud", "clod" -> Claude), or None."""
    import difflib
    said = [w for w in "".join(ch if ch.isalnum() else " " for ch in spoken.lower()).split() if len(w) >= 3]
    best, top = None, 0.0
    for name in FAVOURITES:
        first = name.lower().split()[0]; nb = screen._bones(first)
        for w in said:
            wb = screen._bones(w)
            s = 1.0 if w == first else max(difflib.SequenceMatcher(None, w, first).ratio(), difflib.SequenceMatcher(None, wb, nb).ratio() * 0.97 if min(len(wb), len(nb)) >= 2 else 0.0)
            if s > top:
                best, top = name, s
    return best if top >= 0.74 else None


def apps_named(answer):
    """The apps someone listed when asked what they use most: matched, by spelling or by sound, against what is installed and open."""
    said = [w for w in "".join(ch if ch.isalnum() else " " for ch in answer.lower()).split() if len(w) >= 3]
    known = []
    for _, group in KINDS:
        known += [n.title() for n in group]
    pool = known + [t.split(" - ")[-1].strip() for _, t in screen.list_windows()] + installed_apps()
    out = []
    for name in pool:
        first = name.lower().split()[0] if name.strip() else ""
        if len(first) < 3 or any(o.lower().split()[0] == first for o in out):
            continue
        whole = name.lower() in answer.lower()
        sounds = any(w == first or (len(first) >= 4 and screen._bones(w) == screen._bones(first) and len(screen._bones(first)) >= 3) for w in said)
        if whole or sounds:
            out.append(name)
    return out[:10]


def find_app(name):
    """The open window someone named, allowing for the recogniser getting the name a little wrong ("cloud" for Claude).
    An app the person said they use a lot is tried before a guess from what merely happens to be open."""
    hit = screen.match_window(name)
    if hit:
        return hit
    fav = favourite(name)
    return (screen.match_window(fav) if fav else None) or screen.guess_window(name)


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

# Said when you grab the mouse mid-task and Bubbl backs off.
YIELD_LINES = ["Do your thang.", "All yours, captain.", "You drive, I'll float.", "Hands off. Got it.", "Your mouse, your rules.",
               "Take the wheel.", "Backing off the bubble way.", "I'll just float over here.", "Tag, you're it.", "Carry on, I'm only a bubble.", "Bubble out."]


def unprotect(hexed):
    """Read back a secret the bubble menu stored with Windows DPAPI (only this Windows account can)."""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    try:
        raw = bytes.fromhex(hexed)
        src = BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char))); out = BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            return ""
        data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData)
        return data.decode("utf-8")
    except (ValueError, OSError):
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
    cfg = load_settings(); cfg.update(changes)
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

sight.save = save_settings          # the seeing commands remember the camera answer and the eye map


def host_exists(host, wait=1.2):
    """Does this web address exist (has a DNS entry)? True when it cannot be told in time, so nothing is held up."""
    import socket
    out = []
    def look():
        try: out.append(bool(socket.getaddrinfo(host, 443)))
        except OSError: out.append(False)
    t = threading.Thread(target=look, daemon=True); t.start(); t.join(wait)
    return out[0] if out else True


def known_hosts():
    """Sites this person goes to: the ones Bubbl knows by name, the ones in settings (my_sites), and every address it has opened that worked."""
    cfg = load_settings()
    hosts = [re.sub(r"^https?://(?:www\.)?", "", u).split("/")[0] for u in SITES.values()]
    return list(dict.fromkeys([h.lower() for h in cfg.get("my_sites", []) + cfg.get("sites_opened", []) + hosts if h]))


def fix_host(address):
    """"randotechner.com/x" -> "randotechnerd.com/x" when the heard address does not exist and a site this person uses is a near
    match. The recogniser drops or swaps a letter in names it has never seen; this puts it right without asking a model."""
    import difflib
    host, sep, rest = address.partition("/")
    bare = re.sub(r"^www\.", "", host)
    if bare in known_hosts() or host_exists(host):
        return address
    best, top = None, 0.0
    for h in known_hosts():
        score = difflib.SequenceMatcher(None, bare, h).ratio()
        if score > top:
            best, top = h, score
    if best and top >= 0.84:
        print(f"   ({host} does not exist: taking it as {best})")
        return best + sep + rest
    return address


def remember_site(url):
    """Note an address that opened, so a misheard version of it next time is put right (fix_host)."""
    host = re.sub(r"^https?://(?:www\.)?", "", url).split("/")[0].lower()
    if not host or "." not in host:
        return
    seen = load_settings().get("sites_opened", [])
    if host not in seen and host_exists(host, wait=0.8):
        save_settings({"sites_opened": (seen + [host])[-200:]})


USAGE_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "usage.json")
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-fable-5-2": (8.0, 40.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}   # dollars per million tokens in, out


def load_usage():
    try:
        with open(USAGE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"total": {}, "days": {}, "last": {}}


def _clip_image(img):
    """Put a picture on the Windows clipboard (as a bitmap)."""
    import io
    import win32clipboard as wc
    buf = io.BytesIO(); img.convert("RGB").save(buf, "BMP"); data = buf.getvalue()[14:]
    wc.OpenClipboard()
    try:
        wc.EmptyClipboard(); wc.SetClipboardData(wc.CF_DIB, data)
    finally:
        wc.CloseClipboard()


def add_usage(used):
    """Add what one request spent ({"in", "out", "model"}) to the running totals. The cost is an estimate from list prices."""
    if not used or not (used.get("in") or used.get("out")):
        return None
    price = PRICES.get(used.get("model", "")) or (PRICES["claude-opus-5-5"] if str(used.get("model", "")).startswith("claude") else None)
    if used.get("cost") is not None:
        cost = float(used["cost"])                       # the service said what it charged (OpenRouter does)
    elif price is None:
        cost = 0.0                                       # another provider's model: its price is not known here, so none is guessed
    else:
        cost = (used["in"] * price[0] + used.get("cached", 0) * price[0] * 0.1 + used["out"] * price[1]) / 1e6
    used = dict(used, **{"in": used["in"] + used.get("cached", 0)})
    log = load_usage(); day = time.strftime("%Y-%m-%d")
    for bucket in (log.setdefault("total", {}), log.setdefault("days", {}).setdefault(day, {})):
        bucket["in"] = bucket.get("in", 0) + used["in"]; bucket["out"] = bucket.get("out", 0) + used["out"]
        bucket["cost"] = round(bucket.get("cost", 0.0) + cost, 5); bucket["requests"] = bucket.get("requests", 0) + 1
    log["last"] = {"in": used["in"], "out": used["out"], "cost": round(cost, 5), "model": used.get("model", "")}
    log["days"] = dict(sorted(log["days"].items())[-60:])
    os.makedirs(os.path.dirname(USAGE_FILE), exist_ok=True)
    with open(USAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    try:
        if load_settings().get("show_cost", True) and not SETTINGS_FROZEN:
            n = used["in"] + used["out"]
            zoomer.tag(f"{n:,} tokens" + (f", about {money(cost)}" if cost else ""), ttl=7)     # a small tag under the bubble: what that used
    except Exception:
        pass
    return log["last"]


def money(cost):
    return f"{cost * 100:.1f} cents" if cost < 1 else f"${cost:.2f}"


def other_brain(cfg=None, args=None):
    """(address, model name, key) of a non-Claude model plugged in as the brain, or None. The key is whatever was pasted
    into the menu (any provider's), else the environment variable older set-ups named."""
    cfg = cfg or load_settings()
    url = (args and args.brain_url) or cfg.get("brain_url")
    if not url:
        return None
    key = (unprotect(cfg["brain_key"]) if cfg.get("brain_key") else "") or os.environ.get((args and args.brain_key_env) or cfg.get("brain_key_env", "OPENAI_API_KEY"), "")
    return url, (args and args.brain_model) or cfg.get("brain_model", ""), key


def check_brain():
    """Is a model really reachable? Returns (yes or no, a few words). Free: it only asks the service to look the model up.
    The answer is saved, which is what puts the small "model on board" bead on the bubble."""
    cfg = load_settings()
    if cfg.get("brain_url"):
        # Any other provider, or a model on this PC: ask its server which models it has, with the key if there is one.
        url, model, key = other_brain(cfg)
        import urllib.error
        import urllib.request
        try:
            req = urllib.request.Request(url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
            with urllib.request.urlopen(req, timeout=8) as r:
                listed = json.loads(r.read().decode("utf-8"))
            ids = [str(m.get("id", "")).split("/", 1)[-1] if str(m.get("id", "")).startswith("models/") else str(m.get("id", "")) for m in (listed.get("data") or listed.get("models") or []) if isinstance(m, dict)]
            if not model:
                ok, note = False, "it answered. Now type a model name in my settings" + (f", for example {', '.join(ids[:3])}" if ids else "")
            elif ids and model not in ids:
                ok, note = False, f"it has no model called {model}" + (f". It has {', '.join(ids[:3])}" if ids else "")
            else:
                ok, note = True, model
        except urllib.error.HTTPError as e:
            ok, note = False, "the key was not accepted" if e.code in (401, 403) else f"its server answered with error {e.code}"
        except (urllib.error.URLError, OSError, ValueError):
            ok, note = False, "nothing answered at that address"
        save_settings({"key_ok": ok, "key_note": note})
        return ok, note
    key = (unprotect(cfg["claude_key"]) if cfg.get("claude_key") else "") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        return False, "no key"
    try:
        import anthropic
        model = anthropic.Anthropic(api_key=key, timeout=8.0, max_retries=1).models.retrieve(cfg.get("model", brain.DEFAULT_MODEL))
        ok, note = True, str(getattr(model, "display_name", "") or model.id)
    except Exception as e:
        ok, note = False, {"AuthenticationError": "the key was not accepted", "PermissionDeniedError": "the key may not use that model",
                           "NotFoundError": "that model was not found"}.get(type(e).__name__, "could not reach Claude")
    save_settings({"key_ok": ok, "key_note": note if ok else ""})
    return ok, note


# The colour of whichever brain is in use. The bubble flashes it on connecting and wears it while thinking.
BRAIN_TINT = {"basic": (150, 158, 176), "claude": (255, 140, 50), "openai": (70, 140, 255), "local": (112, 132, 66), "other": (168, 124, 255)}


def brain_kind(cfg=None):
    """Which brain is in use: "basic" (none), "claude", "openai", "local" (a model on this PC or network) or "other"."""
    cfg = cfg or load_settings()
    if not cfg.get("ai", True):
        return "basic"
    url = (cfg.get("brain_url") or "").lower()
    if url:
        host = url.split("//")[-1].split("/")[0].split(":")[0]
        if host in ("localhost", "127.0.0.1", "::1", "[") or host.startswith(("192.168.", "10.", "172.")) or host.endswith(".local"):
            return "local"
        return "openai" if "openai" in host else "other"
    return "claude" if (cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")) else "basic"


def announce_brain():
    kind = brain_kind(); zoomer.tint = BRAIN_TINT[kind]
    if kind == "basic":
        print("   basic mode: no AI in use")
        zoomer.bubble("", "linked", ttl=20)            # grey for a moment: on its own, no AI
        time.sleep(1.3)
        zoomer.bubble("", "listening", ttl=20)
        return False, "basic mode"
    ok, note = check_brain()
    if ok:
        print(f"   model connected: {note} ({kind})")
        zoomer.bubble("", "linked", ttl=20)            # no words: the bubble turns the brain's colour for a moment
        time.sleep(1.3)
        zoomer.bubble("", "listening", ttl=20)
    elif note != "no key":
        print(f"   model NOT connected: {note}")
        zoomer.bubble(f"Not connected: {note}.", "sad", ttl=20)
    return ok, note


def presence():
    """How visible Bubbl should be while it works, 0 (out of sight) to 4 (front and centre). 2 unless the person chose."""
    try:
        return max(0, min(4, int(load_settings().get("presence", 2))))
    except (TypeError, ValueError):
        return 2


TIMING_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "timing.json")


def usual_seconds(lane):
    """About how long a job on this model has been taking here, or None before there is anything to go on."""
    try:
        with open(TIMING_FILE, encoding="utf-8") as f:
            v = json.load(f).get(lane)
        return float(v["avg"]) if v and v.get("n", 0) >= 1 else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def note_seconds(lane, secs):
    """Remember how long that took, leaning towards the recent ones, so the next estimate is a fair one."""
    try:
        try:
            with open(TIMING_FILE, encoding="utf-8") as f:
                all_ = json.load(f)
        except (OSError, ValueError):
            all_ = {}
        old = all_.get(lane) or {}
        avg = float(secs) if not old.get("n") else 0.65 * float(old["avg"]) + 0.35 * float(secs)
        all_[lane] = {"avg": round(avg, 1), "n": int(old.get("n", 0)) + 1}
        os.makedirs(os.path.dirname(TIMING_FILE), exist_ok=True)
        with open(TIMING_FILE, "w", encoding="utf-8") as f:
            json.dump(all_, f, indent=2)
    except (OSError, ValueError, TypeError):
        pass


def eta_words(usual, gone):
    """What to say about the wait: a countdown while there is one, the plain truth once it has run over."""
    if usual is None:
        return f"{int(gone)} s so far" if gone >= 4 else ""
    left = usual - gone
    if left > 3:
        return f"about {int(round(left))} s left"
    return "nearly done" if left > -6 else f"taking longer than usual, {int(gone)} s so far"


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


FOLLOW_UP = 10.0   # seconds after a command during which a follow-up that sounds like a command needs no wake phrase
OPEN_FOR = 60.0    # with "stay open" on, seconds after each exchange during which anything said is taken as meant for Bubbl
DWELL = 0.6   # seconds the lens sits on a target before the click, so you can say "stop" or move the mouse
OUR_HUSH = re.compile(r"^(?:that'?s all|that is all|never ?mind|thanks?(?: you)?,? that'?s all|stop listening|go to sleep|i'?m done|we'?re done)$", re.I)
# What this PC already has open for the common kinds of job, so a model does not go hunting or start a second mail app.
KINDS = (("Email", ("outlook", "gmail", "thunderbird", "proton mail", "yahoo mail")), ("Browser", ("chrome", "edge", "firefox", "brave", "opera")),
         ("Chat", ("claude", "chatgpt", "slack", "teams", "discord", "whatsapp", "messenger")), ("Music", ("spotify", "youtube music", "apple music")),
         ("Documents", ("word", "google docs", "notepad", "excel", "sheets", "powerpoint", "onenote")), ("3D and printing", ("brepcode", "bambu", "blender", "orca", "fusion")),
         ("Calendar", ("calendar",)), ("Files", ("file explorer",)))


HERE = os.path.dirname(os.path.abspath(__file__))
SESSIONS = os.path.join(HERE, "sessions")      # where request recordings go (never committed)
KEEP_REQUESTS = 300


class Tee:
    """Sends everything printed during a request to the usual place and into a list, so the recording has it."""
    def __init__(self, real):
        self.real, self.lines = real, []

    def write(self, text):
        if self.real:
            try:
                self.real.write(text)
            except Exception:
                pass
        self.lines.append(text)

    def flush(self):
        if self.real:
            try:
                self.real.flush()
            except Exception:
                pass


def grab_screen(path):
    """Save a reduced picture of the whole screen. Good enough to see what happened, small enough to keep hundreds."""
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab(all_screens=False).convert("RGB")
        im.thumbnail((1700, 1700))
        im.save(path, "JPEG", quality=72)
        return os.path.basename(path)
    except Exception:
        return None


class Filmstrip:
    """The nearest thing to a video of a request: frames of the screen taken a few times a second while it runs,
    laid out in one picture with the time on each, so the whole action can be seen at a glance."""

    def __init__(self, every=0.3, limit=120):
        import threading
        self.frames, self.every, self.limit, self.t0 = [], every, limit, time.perf_counter()
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._shoot, daemon=True)
        self.thread.start()

    def _shoot(self):
        from PIL import ImageGrab
        while not self.done.is_set() and len(self.frames) < self.limit:
            try:
                im = ImageGrab.grab(all_screens=False).convert("RGB")
                im.thumbnail((640, 640))
                self.frames.append((time.perf_counter() - self.t0, im))
            except Exception:
                pass
            self.done.wait(self.every)

    def save(self, path, tiles=12):
        self.done.set(); self.thread.join(2)
        if not self.frames:
            return None
        try:
            from PIL import Image, ImageDraw
            n = min(tiles, len(self.frames)); picks = [self.frames[round(i * (len(self.frames) - 1) / max(1, n - 1))] for i in range(n)]
            w, h = picks[0][1].size; cols = 4; rows = (n + cols - 1) // cols
            sheet = Image.new("RGB", (w * cols, h * rows), (6, 8, 12)); d = ImageDraw.Draw(sheet)
            for i, (t, im) in enumerate(picks):
                x, y = (i % cols) * w, (i // cols) * h
                sheet.paste(im, (x, y)); d.rectangle((x, y, x + 78, y + 22), fill=(6, 8, 12)); d.text((x + 6, y + 4), f"{t:5.1f} s", fill=(238, 243, 249))
            sheet.save(path, "JPEG", quality=70)
            return os.path.basename(path)
        except Exception:
            return None


def log_utterance(text, audio, detail, keep_audio=True):
    """Everything the microphone picked up and how it was understood, word by word. The sound itself is kept too
    (dev mode only), so a mishearing can be re-examined later."""
    try:
        import wave
        import numpy as np
        day = os.path.join(SESSIONS, time.strftime("%Y-%m-%d")); heard = os.path.join(day, "heard")
        os.makedirs(heard, exist_ok=True)
        stem = time.strftime("%H%M%S")
        level = float(np.sqrt(np.mean(audio * audio))); clip = None
        if keep_audio:
            clip = f"heard/{stem}.wav"
            with wave.open(os.path.join(day, clip), "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000)
                f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            old = sorted(n for n in os.listdir(heard) if n.endswith(".wav"))
            for n in old[:-250]:
                os.remove(os.path.join(heard, n))
        with open(os.path.join(day, "heard.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "text": text, "seconds": round(len(audio) / 16000, 2), "loudness": round(level, 4),
                                "words": detail.get("words", []), "no_speech": detail.get("no_speech"), "audio": clip}) + "\n")
    except Exception:
        pass


def files_of(paths):
    return ", ".join(os.path.basename(p) for p in paths[:4]) or "none"


def voice_words(heard):
    """What was said, without the wake phrase or the full stop the recogniser adds."""
    from voice import strip_wake
    return strip_wake(heard or "")[0].strip(" .,!?")


# "Flag that": the person marks the last thing as wrong, in a word or two, without leaving what they are doing.
OUR_FLAG = re.compile(r"^(?:flag|mark|log|note|report)(?: that| this| it| a| the)?(?: (?:as )?(?:a |an )?(?:problem|bug|issue|mistake|wrong))?(?:[\s,:.]+(.*))?$|^that(?: was|'s| is) (?:wrong|not right|a (?:bug|mistake|problem))(?:[\s,:.]+(.*))?$", re.I)


def log_flag(note, last, result):
    """One line in flags.md for today: when, what was asked last, how it went, and what the person said about it."""
    try:
        day = os.path.join(SESSIONS, time.strftime("%Y-%m-%d")); os.makedirs(day, exist_ok=True)
        with open(os.path.join(day, "flags.md"), "a", encoding="utf-8") as f:
            f.write(f"- **{time.strftime('%H:%M:%S')}**  FLAG: {note or '(no words)'}\n  - last request: `{last or '(none)'}`\n  - how it went: {result or '(not recorded)'}\n")
        log_note(f"FLAG: {note or '(no words)'}  (after: {last})")
        return True
    except OSError:
        return False


HEARD = []            # [when, words, what became of it]: everything heard in the last few minutes. Kept in memory only, never written down.
KEEP_HEARD = 600      # seconds
def note_heard(text, fate="ignored"):
    """Remember what was just heard, acted on or not, so "type what I said" and a model both have the words to hand."""
    text = re.sub(r"^(?:hey|ok(?:ay)?|hi)[, ]+(?:free ?fall|bubbl|bubble)[,.!]?\s*", "", (text or "").strip(), flags=re.I)
    if not text:
        return
    now = time.time()
    HEARD[:] = [h for h in HEARD if now - h[0] < KEEP_HEARD][-60:]
    HEARD.append([now, text, fate])

def mark_heard(text, fate):
    """Say what became of something heard: 'asked' (Bubbl acted on it), 'typed' (it is in a box), 'ignored' (left alone)."""
    words = set(re.findall(r"\w+", (text or "").lower()))
    for h in reversed(HEARD[-8:]):
        mine = set(re.findall(r"\w+", h[1].lower()))
        if mine and len(mine & words) >= 0.7 * len(mine):
            h[2] = fate

def heard_unused(seconds=240):
    """What was said lately and went nowhere: not a request that was carried out, not already typed. Oldest first."""
    now = time.time(); out = []
    for when, text, fate in HEARD:
        if now - when <= seconds and fate == "ignored":
            out.append(text)
    return out

def heard_block(limit=2600):
    """The last few minutes of speech, for a model: what they said is the one thing the screen cannot show it."""
    now = time.time(); lines = []
    for when, text, fate in HEARD:
        if now - when > KEEP_HEARD: continue
        ago = int(now - when)
        lines.append(f"  [{ago // 60}:{ago % 60:02d} ago, {'not acted on' if fate == 'ignored' else 'already typed' if fate == 'typed' else 'a request, handled'}] {text}")
    body = "\n".join(lines)[-limit:]
    if not body:
        return ""
    return ("What they said aloud in the last few minutes, oldest first, as the recogniser heard it (the last line is this request). When they refer to something they said "
            "(\"the ideas I had\", \"what I just said\", \"you missed some\", \"type that\"), it is HERE: use these words, tidy them, and do not ask where it is. "
            "Do not type again what is marked already typed.\n" + body + "\n")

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


def tidy_heard(text):
    """What was heard without the bits the recogniser invents over the silence at the end, the ums in the middle,
    and the names it keeps mishearing."""
    text = (text or "").strip()
    text = re.sub(r"\s{2,}", " ", _UMS.sub(" ", text))
    for rx, right in MISHEARD:
        text = rx.sub(right, text)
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

_SEEN_WORDS = {}     # hwnd -> (when, actions so far, OCR lines with words): what is on the window, as it looks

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

def words_on_screen(hwnd, asked):
    """Where the words asked for are on screen, as tight as the words themselves: a run of words in one line, or carried over onto the
    next line. (rect, score) or (None, 0)."""
    norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    want = [norm(w) for w in asked.split() if norm(w) and norm(w) not in ("the", "a", "an")]
    if not want:
        return None, 0.0
    if len(want) > 1:                                        # "open source" is often one word on the page: "open-source"
        joined = words_on_screen(hwnd, "".join(want))
        if joined[1] >= 0.99:
            return joined
    flat = []                                                # every word on the window, in reading order, with its line number
    for n, line in enumerate(window_words(hwnd)):
        for text, rect in line.get("words", []):
            if norm(text):
                flat.append((norm(text), rect, n))
    best = (0.0, None)
    def like(a, b):
        return 1.0 if a == b else 0.75 if len(a) > 3 and len(b) > 3 and (a.startswith(b) or b.startswith(a)) else 0.6 if len(a) > 4 and screen._bones(a) == screen._bones(b) else 0.0
    for i in range(len(flat)):
        if like(flat[i][0], want[0]) == 0 and (len(want) < 2 or like(flat[i][0], want[1]) == 0):
            continue
        got, j, used = 0.0, i, []
        for w in want:                                       # the asked words in order, allowing one skipped word between them
            for k in (j, j + 1):
                if k < len(flat) and like(flat[k][0], w) > 0:
                    got += like(flat[k][0], w); used.append(k); j = k + 1; break
        if used and flat[used[-1]][2] - flat[used[0]][2] <= 1:
            score = got / len(want)
            if score > best[0]:
                rs = [flat[k][1] for k in used]
                best = (score, (min(r[0] for r in rs) - 6, min(r[1] for r in rs) - 4, max(r[2] for r in rs) + 6, max(r[3] for r in rs) + 4))
    return (best[1], best[0]) if best[0] >= 0.6 else (None, 0.0)

_ORDINAL = {"first": 0, "1st": 0, "top": 0, "opening": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4,
            "last": -1, "bottom": -1, "final": -1}
_COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "couple of": 2, "few": 3}
REGION_ASK = re.compile(r"^(?:the |that |this )?(?:(?P<ord>first|1st|top|opening|second|2nd|third|3rd|fourth|4th|fifth|5th|last|bottom|final) )?(?:(?P<n>\d+|two|three|four|five|six|couple of|few) )?"
                        r"(?P<kind>lines?|paragraphs?|para|headings?|headers?|titles?|images?|pictures?|photos?|logos?|icons?|graphics?|banners?)"
                        r"(?: (?:of|in|on|under|below|from|inside) (?:the |this |that |my )?(?P<anchor>.+?))?$", re.I)


def region_on_screen(hwnd, asked):
    """A part of the window described by where it is or what it is, not by its words: "the first paragraph of the README", "the last line",
    "the first three lines", "the logo", "the second image". (rect, what) or (None, "")."""
    m = REGION_ASK.match(asked.strip(" .?!"))
    if not m:
        return None, ""
    kind = m.group("kind").lower().rstrip("s"); kind = {"para": "paragraph", "header": "heading", "title": "heading", "picture": "image", "photo": "image", "graphic": "image", "banner": "image", "icon": "logo"}.get(kind, kind)
    pick = _ORDINAL.get((m.group("ord") or "first").lower(), 0); n = m.group("n"); count = int(n) if n and n.isdigit() else _COUNT.get((n or "").lower(), 1)
    win = screen._window_rect(hwnd)
    area = list(win)
    anchor = (m.group("anchor") or "").strip()
    if anchor and not re.match(r"^(?:page|screen|window|document|site|web ?page|article|post|text|it|this)$", anchor, re.I):
        spot, score = words_on_screen(hwnd, anchor)
        if spot is None:
            return None, ""
        area = [max(win[0], spot[0] - 60), spot[1], win[2], win[3]]          # the part of the page that starts at that name
    if kind in ("image", "logo"):
        try:
            imgs = [e for e in screen.read(hwnd) if e.get("role") in ("image", "graphic", "picture") and e["rect"][2] - e["rect"][0] >= 16 and e["rect"][3] - e["rect"][1] >= 16
                    and e["rect"][1] >= area[1] - 4 and e["rect"][0] >= area[0] - 4 and e["rect"][3] <= area[3] + 4]
        except Exception:
            imgs = []
        if kind == "logo":
            named = [e for e in imgs if re.search(r"logo|brand|home", e.get("name") or "", re.I)]
            imgs = named or [e for e in imgs if e["rect"][1] < area[1] + (area[3] - area[1]) * 0.3]
        imgs.sort(key=lambda e: (e["rect"][1] // 20, e["rect"][0]))
        if not imgs:
            return None, ""
        e = imgs[pick] if -len(imgs) <= pick < len(imgs) else imgs[-1]
        return tuple(e["rect"]), kind
    lines = [l for l in window_words(hwnd) if l.get("text", "").strip() and l["rect"][1] >= area[1] - 2 and l["rect"][0] >= area[0] - 4 and l["rect"][3] <= area[3] + 2]
    if anchor:
        lines = [l for l in lines if l["rect"][1] > area[1] + 4]                 # below the name itself
        lines = [l for l in lines if l["rect"][0] < area[0] + (win[2] - win[0]) * 0.55]   # in its column, not the sidebar
    lines.sort(key=lambda l: (l["rect"][1], l["rect"][0]))
    if not lines:
        return None, ""
    heights = sorted(l["rect"][3] - l["rect"][1] for l in lines); usual = heights[len(heights) // 2] or 12
    def union(ls):
        return (min(l["rect"][0] for l in ls) - 8, min(l["rect"][1] for l in ls) - 6, max(l["rect"][2] for l in ls) + 8, max(l["rect"][3] for l in ls) + 6)
    if kind == "line":
        body = [l for l in lines if len(l["text"]) > 2]
        if pick == -1:
            return union(body[-count:]), "line"
        return union(body[pick:pick + count]), "line"
    if kind == "heading":
        heads = [l for l in lines if (l["rect"][3] - l["rect"][1]) >= usual * 1.25 and len(l["text"]) < 90]
        if not heads:
            return None, ""
        return union([heads[pick if -len(heads) <= pick < len(heads) else -1]]), "heading"
    blocks, cur = [], []                                     # paragraphs: lines that sit close under each other, at about the same left edge
    for l in lines:
        if cur:
            last = cur[-1]; gap = l["rect"][1] - last["rect"][3]
            same_col = abs(l["rect"][0] - cur[0]["rect"][0]) < usual * 2.5 or (l["rect"][0] < last["rect"][2] and l["rect"][2] > last["rect"][0])
            if gap <= usual * 0.75 and same_col and (l["rect"][3] - l["rect"][1]) < usual * 1.25:
                cur.append(l); continue
            blocks.append(cur); cur = []
        cur.append(l)
    if cur:
        blocks.append(cur)
    paras = [b for b in blocks if sum(len(x["text"]) for x in b) >= 60 and max(x["rect"][3] - x["rect"][1] for x in b) < usual * 1.3]
    if not paras:
        return None, ""
    chosen = paras[pick:pick + count] if pick >= 0 else paras[pick - count + 1:len(paras) + pick + 1]
    return union([x for b in (chosen or [paras[-1]]) for x in b]), "paragraph"


def text_on_screen(hwnd, asked):
    """The place on this window whose words best fit what was asked for: read from the app itself, and failing that, by looking at it."""
    want = [w for w in re.findall(r"[a-z0-9]+", asked.lower()) if w not in ("the", "a", "an", "of", "that", "says", "text", "section", "part")]
    if not want:
        return None
    rect, score = words_on_screen(hwnd, " ".join(want))      # what is on screen, word by word: the tightest fit, and only what can be seen
    if rect and score >= 0.9:
        return rect
    def best(items):
        top = (0.0, None)
        for name, rect in items:
            have = re.findall(r"[a-z0-9]+", (name or "").lower())
            if not have or rect[2] - rect[0] < 6 or rect[3] - rect[1] < 6:
                continue
            hit = sum(1.0 if w in have else 0.6 if any(h.startswith(w) or w.startswith(h) for h in have if len(h) > 3 and len(w) > 3) else 0.0 for w in want) / len(want)
            score = hit - 0.004 * max(0, len(have) - len(want))          # of two that fit, the one that says little else
            if score > top[0]:
                top = (score, rect)
        return top
    try:
        found = best([(e.get("name") or e.get("value"), e["rect"]) for e in screen.read(hwnd) if e.get("role") not in ("window", "pane", "document", "group")])
    except Exception:
        found = (0.0, None)
    if found[0] < 0.75:
        try:
            import vision
            seen = best([(p["text"], p["rect"]) for p in vision.phrases(hwnd)])
            if seen[0] > found[0]:
                found = seen
        except Exception:
            pass
    return found[1] if found[0] >= 0.6 else None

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


def log_note(text):
    """A line in today's readable log that is not a request: speech it ignored, a reload, a start."""
    try:
        day = os.path.join(SESSIONS, time.strftime("%Y-%m-%d"))
        os.makedirs(day, exist_ok=True)
        with open(os.path.join(day, "log.md"), "a", encoding="utf-8") as f:
            f.write(f"*{time.strftime('%H:%M:%S')}  {text}*\n\n")
    except OSError:
        pass


def watched_files():
    """The source files that make up Bubbl. If one changes while it is running in dev mode, it reloads."""
    files = [os.path.join(HERE, n) for n in os.listdir(HERE) if n.endswith(".py")]
    files.append(os.path.join(os.path.dirname(HERE), "magnifier.py"))
    for d in (os.path.join(HERE, "steer"), os.path.join(os.path.dirname(HERE), "mag")):     # the Steerer's parts, the lens windows
        files += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".py")] if os.path.isdir(d) else []
    return {f: os.path.getmtime(f) for f in files if os.path.exists(f)}


from steer.speech import SpeechMixin
from steer.setup import SetupMixin
from steer.windows import WindowsMixin
from steer.mail import MailMixin
from steer.local import LocalMixin
from steer.marking import MarksMixin
from steer.editing import EditingMixin
from steer.brep import BrepMixin
from steer.watching import WatchMixin
from steer.dictation import DictationMixin
from steer.models import ModelMixin
from steer.improve import ImproveMixin


class Steerer(SpeechMixin, SetupMixin, WindowsMixin, MailMixin, LocalMixin, MarksMixin, EditingMixin, BrepMixin, WatchMixin, DictationMixin, ModelMixin, ImproveMixin):
    def __init__(self, args, listener=None, mouth=None):
        try:
            apps.LEARNED.update(load_settings().get("learned_names", {}))
        except Exception:
            pass
        self.args, self.listener, self.mouth = args, listener, mouth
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
        self.as_heard = raw                               # as heard: the built-in answers read it too ("good morning" is not "morning")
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
        both = re.match(r"^(.+?),?\s+(?:and then|and|then)\s+(.+)$", plain.strip(" .?!"), re.I)
        first_bit = both.group(1) if both else plain.strip(" .?!")
        mag = next((h for h, t in screen.list_windows() if t.strip() == "Magnifier"), None) if re.match(
            r"^(?:close|exit|quit|turn off|stop|shut|get rid of|end)(?: the| windows| that| this)? (?:magnifier|magnifying glass|zoom window|zoom|windows zoom)(?: window| app| thing)?(?: please)?$", first_bit, re.I) else None
        cut = getattr(self, "cut_off", None); self.cut_off = None
        if cut and time.time() - cut[0] < 12 and len(plain.split()) <= 6 and not COMMANDISH.match(plain) and not _ASK.match(command):
            print(f"   (finishing '{cut[1]}' with '{plain}')")          # "Go to the" ... "next slide"
            return self.handle(f"{cut[1]} {plain}", keep_app)
        if re.match(r"^(?:[\w'-]+ ){0,4}(?:the|a|an|to|and|of|my|into|for|with|then)$", plain.strip(" .?!,"), re.I) and len(plain.split()) <= 6 \
                and COMMANDISH.match(plain) and not common.match(plain) and not keyspeak.spoken_keys(plain):          # "who am I talking to" is a whole question; "press control A" is a key
            self.cut_off = (time.time(), plain.strip(" .?!,"))          # cut off mid-sentence: ask locally, no model (it took 9 s on 2026-12-16)
            print(f"\n> {command}   (cut off: waiting for the rest)")
            self.say(f"{plain.strip(' .?!,')[:1].upper() + plain.strip(' .?!,')[1:]}... what?", "heard")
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
        if self.local_intents(plain, command):            # YouTube, paste here, a new note or tab: decided here, not by a model
            return
        if textmove.handle(self, plain, command):        # cut / copy / summarize, and paste into Gmail or any app
            return
        if clips.handle(self, plain, command, save_settings=save_settings):
            return
        # ---- which kind of output (rules in outputs.py): a made picture, marks on the screen, a window of its own, or a plain
        # answer. Rules first; a decision model (Jev or Clef, Settings > AI services) only for the requests the rules can't call.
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
        if late and time.monotonic() - late[0] < 30 and re.match(r"^\W*(?:yes|yeah|yep|yup|confirm|do it|go ahead|sure)(?:[\s,.!]+(?:yes|yeah|yep|please|do it|go ahead|send it|send))*\W*$", plain, re.I):
            print(f"\n> {command}   (a late yes: clicking {late[3]})")
            self.approved_until = time.monotonic() + 10
            result = self.execute(late[1], late[2])
            self.say("Done." if not result.startswith(("cancelled", "failed")) else "That didn't work.", "happy" if not result.startswith(("cancelled", "failed")) else "sad")
            return
        if not keep_app:
            self.approved_until = 0.0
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
            zoomer.bubble(f"\u201c{plain[:140]}\u201d", "heard", ttl=30)      # it heard you: your own words, in the bubble, before anything happens
        if not keep_app:
            self.forced = None      # each new command starts from whatever window is in front...
        for pattern, act in ((OUR_SETTINGS, lambda: zoomer.panel("settings")), (OUR_FAQ, lambda: zoomer.panel("faq")), (OUR_CLOSE, zoomer.panel_close)):
            if pattern.match(plain):
                print(f"\n> {command}")
                act()
                return
        self.turn = None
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
                if want in exe or exe and exe in want or want in t.lower().replace(" ", ""):
                    hits.append(h)
            if hits:
                what = "minimize" if many.group(1).lower().startswith("minimi") else "close"
                print(f"\n> {command}   ({what} {len(hits)} window(s))")
                if not self.args.dry_run:
                    for h in hits: screen.window_action(h, what)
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
        # ---- a presentation: next, back, start, end, go to slide N. Local: it is only ever a key.
        front = screen.foreground_window(); show = None
        for h, title in screen.list_windows():
            if SHOWS.search(title) and (show is None or h == front):
                show = h
        n = OUR_SLIDE_N.match(plain)
        keys = next((k for rx, k in OUR_SLIDES if rx.match(plain)), None)
        if keys in ("add", "esc") and not (show and "slide show" in screen.window_title(show).lower()):
            keys = None                                                    # zoom keys only mean zoom while the slide show is running
        if show and (n or keys):                                           # with a presentation open, "next" and "back" mean slides
            print(f"\n> {command}   (presentation: {'slide ' + n.group(1) if n else keys})")
            if show != front:
                screen.activate(show); time.sleep(0.35)
                if screen.foreground_window() != show:           # never send slide keys to whatever else happens to be in front
                    self.say("I couldn't bring the presentation to the front.", "sad")
                    return
            if n:
                hands.type_text(str(NUMS.get(n.group(1).lower(), n.group(1)) if not n.group(1).isdigit() else n.group(1))); time.sleep(0.05); hands.press("enter")
            else:
                hands.press(keys)
            self.acted = True
            zoomer.bubble("", "happy", ttl=15)
            return
        # ---- live look-ups (flights, hotels, stocks, prices): a new browser tab, read and said; never Wikipedia, never blind steering
        m = OUR_HOME_AIRPORT.match(plain)
        if m:
            print(f"\n> {command}   (home airport: {m.group('x')})")
            if not self.args.dry_run:
                save_settings({"home_airport": m.group("x").strip(" .!?")})
            self.say(f"Got it. I'll look up flights from {m.group('x').strip(' .!?')}.", "happy"); return
        kind = livefacts.wants(plain)
        if kind:
            return self.live_lookup(kind, plain, command)
        # ---- headphone mode, "where am I", and Bluetooth
        m = OUR_HEADPHONES.match(plain)
        if m:
            on = not re.search(r"\b(?:off|stop|end|exit|leave|again)\b|can see", plain, re.I)
            print(f"\n> {command}   (headphone mode {'on' if on else 'off'})")
            if not self.args.dry_run:
                save_settings({"headphones": on})
            self.say("Headphone mode on. I'll say everything I do, and where you land. Say where am I any time." if on else "Headphone mode off. Back to showing you.", "happy")
            return
        if OUR_WHERE.match(plain):
            print(f"\n> {command}   (where am I)")
            if self.args.dry_run:
                return
            self.say(self.where_now(full=True), "heard"); return
        if bluetooth.LIST.match(plain):
            print(f"\n> {command}   (bluetooth devices)")
            if self.args.dry_run:
                return
            words = bluetooth.describe(); zoomer.answer("Bluetooth", words, "Windows", "", ttl=30); self.say(words, "heard"); return
        if bluetooth.OPEN.match(plain):
            print(f"\n> {command}   (bluetooth settings)")
            if not self.args.dry_run:
                bluetooth.settings(); self.say("Bluetooth settings are open.", "happy")
            return
        for rx, act in ((bluetooth.DISCONNECT, "disconnect"), (bluetooth.CONNECT, "connect"), (bluetooth.PAIR, "pair")):
            m = rx.match(plain)
            if m and bluetooth.is_device_talk(m.group("what")) and not (act == "pair" and bluetooth.find(m.group("what")) is not None and not re.search(r"\bnew\b", plain, re.I)):
                what = m.group("what")
                print(f"\n> {command}   (bluetooth {act}: {what})")
                if self.args.dry_run:
                    return
                if act == "pair":
                    bluetooth.pair()
                    self.say("I opened Add a device. Put your " + re.sub(r"^(?:my|the|a|new)\s+", "", what) + " in pairing mode, usually by holding its button, then choose Bluetooth and pick it from the list.", "heard")
                    self.acted = True; return
                zoomer.bubble(f"{'Connecting' if act == 'connect' else 'Disconnecting'} {what}", "thinking", ttl=20)
                ok, words = (bluetooth.connect if act == "connect" else bluetooth.disconnect)(what)
                if not ok and "wouldn't let me" in words:
                    bluetooth.settings(); words += " I opened Bluetooth settings: choose it there, then " + ("Connect." if act == "connect" else "Disconnect.")
                elif ok and act == "connect" and not self.headphones() and re.search(r"head|ear|bud|pod|set", what, re.I):
                    words += " Want headphone mode, so I talk you through what I do? Say headphone mode on."
                self.acted = True; self.say(words, "happy" if ok else "sad"); return
        # ---- the lens in any shape: "make the lens a heart", "heart-shaped zoom", "make the magnifier look like a cat"
        got = lensshape.asked(plain)
        if got:
            what, explicit = got
            spec = lensshape.resolve(what)
            if spec or explicit:
                print(f"\n> {command}   (lens shape: {spec or 'drawn by AI: ' + what[:40]})")
                if self.args.dry_run:
                    return
                if not spec:
                    ask = self.model_ask()
                    if ask is None:
                        self.say(f"I don't have a {what} shape built in, and drawing new ones needs AI. I know hearts, stars, polygons, letters, words, emoji and lots of animals.", "heard"); return
                    zoomer.bubble(f"Drawing a {what[:30]} lens", "thinking", ttl=40)
                    path = lensshape.clean_svg(brain.ask_text(lensshape.ai_prompt(what), model=brain.FAST_MODEL, ask=ask, max_tokens=1500))
                    if not path:
                        self.say(f"I couldn't draw a {what} outline. Try another shape.", "sad"); return
                    spec = "svg:" + path
                r = zoomer.lens_shape(spec) or {}
                if not r.get("ok"):
                    self.say("The lens isn't answering. Is Bubbl's lens running?" if not r else "The lens couldn't draw that shape.", "sad"); return
                self.acted = True
                self.say(f"The lens is {lensshape.describe(spec) if not spec.startswith('svg:') else 'a ' + what} now." if spec != "circle" else "The lens is round again.", "happy")
                return
        # ---- the drawing bubble: simple shapes and boxes, by voice, with no AI
        if OUR_DRAW_OPEN.match(plain):
            print(f"\n> {command}")
            zoomer.sketch("open")
            self.say("Drawing is open. Say draw a square, or draw three blue circles.", "happy")
            return
        m = OUR_DRAW_CHAIN.match(plain)
        if m:
            names = [x.strip(" .") for x in re.split(r"\s*(?:,|;| and then | then | to | and |->)\s*", m.group(1)) if x.strip(" .")][:8]
            if len(names) >= 2:
                print(f"\n> {command}   (diagram: {names})")
                zoomer.diagram("", [{"id": str(i), "label": x[:40]} for i, x in enumerate(names)], [], ttl=600)
                self.say(f"{len(names)} boxes, in order. Say close the diagram when you're done.", "happy")
                return
        m = OUR_DRAW.match(plain)
        if m and not OUR_MODEL.match(plain):
            words, shape, label = m.group(1).lower().split(), m.group(2).lower(), (m.group(3) or "").strip(" .")
            count = next((NUMS[w] for w in words if w in NUMS), next((int(w) for w in words if w.isdigit()), 1))
            colour = next((w for w in words if w in COLOURS), "")
            size = 1.3 if any(w in ("big", "large", "huge", "giant") for w in words) else 0.7 if any(w in ("small", "little", "tiny") for w in words) else 1.0
            one = {"kind": "rectangle" if shape == "box" else shape, "colour": list(COLOURS.get(colour, (125, 211, 252))), "size": size, "label": label[:40]}
            print(f"\n> {command}   (drew {count} {colour} {shape})".replace("  ", " "))
            zoomer.sketch("add", [one] * max(1, min(12, count))); zoomer.bubble("", "happy", ttl=15)
            return
        if zoomer.showing() == "sketch":                       # while the drawing is up, these words are about the drawing
            m = OUR_DRAW_TEXT.match(plain)
            if m:
                print(f"\n> {command}   (label)"); zoomer.sketch("label", text=m.group(1).strip(" .")); zoomer.bubble("", "happy", ttl=15)
                return
            if OUR_DRAW_UNDO.match(plain):
                print(f"\n> {command}   (drawing: undo)"); zoomer.sketch("undo"); zoomer.bubble("", "happy", ttl=15)
                return
            if OUR_DRAW_CLEAR.match(plain):
                print(f"\n> {command}   (drawing: clear)"); zoomer.sketch("clear"); zoomer.bubble("", "happy", ttl=15)
                return
        if OUR_DRAW_CLOSE.match(plain):
            what = zoomer.showing()
            if what and what not in ("cover",):
                print(f"\n> {command}   (put away the {what})"); zoomer.spot_clear(); zoomer.media("clear"); zoomer.bubble("", "happy", ttl=15); self.last_shape = None
                return
            if re.match(r"^(?:close|hide|put away|get rid of|dismiss)(?: the| my| your)? (?:drawing|sketch|diagram|shape|model|card|(?:freefall|bubbl) window)\b", plain, re.I) or plain.lower().startswith("close your"):
                print(f"\n> {command}   (nothing of mine is showing)"); self.say("Nothing of mine is up right now.", "heard")
                return
        # ---- a 3D model, from BREPcode's own built-in catalogue (no AI there either): "make a phone stand in BREPcode"
        other = OUR_OTHER_MODEL.match(plain) and (brep_in_front() or re.search(r"brep ?code", plain, re.I))
        m = OUR_MODEL.match(plain) if not other else None
        if m or other:
            if other:          # "open up a different model": pick one from the catalogue, not the words "a different model" (2026-12-16)
                was = str(getattr(self, "last_catalog", "") or "")
                what = random.choice([x for x in CATALOG_PICKS if x != was]); self.last_catalog = what
            else:
                what = next(g for g in m.groups() if g).strip(" .")
            import urllib.parse
            import webbrowser
            if what.lower() in ("it", "that", "this", "one", "something", "thing"):
                self.say("Make what? Say, for example: make a phone stand in BREPcode.", "heard"); return
            print(f"\n> {command}   (BREPcode: {what})")
            shape = brepcode.simple_shape(what)
            if not self.args.dry_run and not brepcode.alive():
                self.say("Opening BREPcode.", "working"); brepcode.start()        # its app, with its door for assistants on, if it is installed here
            if not self.args.dry_run and shape and brepcode.alive():
                # A plain solid: written straight into the editor and built. No catalogue and no AI needed for a box.
                out = brepcode.call("set_code", code=shape["code"] or "", name=shape["label"].split(":")[0])
                hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                if hb: screen.activate(hb); self.forced = hb
                brepcode.call("set_view", view="home", timeout=10); brepcode.call("fit", timeout=10)
                self.brep_reply(out, f"{shape['label']}. Its sizes are sliders: say set the width to 50.")
                return
            if not self.args.dry_run and brepcode.alive():
                # The BREPcode app is open: ask its own catalogue of tested designs, and the model appears there, sliders and all.
                wanted = what if re.match(r"^(?:a|an|the|some|my|\d+|two|three|four) ", what, re.I) else ("an " if what[:1].lower() in "aeiou" else "a ") + what
                self.say(f"Asking BREPcode for {wanted}.", "working")
                out = brepcode.call("catalog_find", text=wanted, apply=True)
                hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                if hb: screen.activate(hb); self.forced = hb
                if out.get("found"):
                    brepcode.call("fit", timeout=10); self.say(f"Here is the {str(out.get('title') or what).lower()}. Its sizes are sliders: say set the width to 80.", "happy"); self.acted = True
                elif "error" in out: self.say(out["error"], "sad")
                else:
                    cfg = load_settings()
                    if not self.args.no_llm and cfg.get("ai", True) and (cfg.get("brain_url") or (cfg.get("claude_key") and cfg.get("key_ok") is True)):
                        # Not in the catalogue and not a plain solid: a model writes the code, in one call, and it goes straight into the editor.
                        self.say(f"Writing {wanted} for BREPcode.", "thinking"); t1 = time.perf_counter()
                        if cfg.get("claude_key") and not os.environ.get("ANTHROPIC_API_KEY"):
                            os.environ["ANTHROPIC_API_KEY"] = unprotect(cfg["claude_key"])        # the saved key, handed to the library only now that it is needed
                        plugged = other_brain(args=self.args); ask = (lambda q: brain.ask_openai(q, plugged[0], plugged[1], plugged[2])) if plugged else None
                        brain.used = {"in": 0, "out": 0, "model": self.args.model or brain.DEFAULT_MODEL}
                        code = brain.write_cad(wanted, model=self.args.model or brain.DEFAULT_MODEL, ask=ask); built = {"error": "no code came back"}
                        for attempt in range(2):
                            if not code: break
                            built = brepcode.call("set_code", code=code, name=what[:40].title()); st = built.get("status") or {}
                            if st.get("kind") != "err": break
                            print(f"   (did not build: {str(st.get('text', ''))[:90]}; one repair)")
                            code = brain.write_cad(wanted, model=self.args.model or brain.DEFAULT_MODEL, error=str(st.get("text", ""))[:400], previous=code, ask=ask) if attempt == 0 else None
                        spent = add_usage(brain.used)
                        if spent: print(f"   ({spent['in']:,} tokens in, {spent['out']:,} out, about {money(spent['cost'])}, {time.perf_counter() - t1:.1f} s)")
                        if code: brepcode.call("set_view", view="home", timeout=10); brepcode.call("fit", timeout=10)
                        self.brep_reply(built, f"Here is {wanted}, written for you. Its sizes are sliders, and you can ask me to change it.")
                        return
                    else:
                        self.say(f"BREPcode's catalogue has no {what}. With an AI key I can write one.", "sad"); return
                if m is not None or other: return
        if m is not None or other:                                 # BREPcode's app is not here to ask: its website takes the request instead
            if not self.args.dry_run:
                ask = what if re.match(r"^(?:a|an|the|some|my|\d+|two|three|four) ", what, re.I) else ("an " if what[:1].lower() in "aeiou" else "a ") + what
                self.open_url("https://brepcode.com/?ask=" + urllib.parse.quote(ask))       # said the way its catalogue expects: "a phone stand"
            self.acted = True
            self.say(f"Asking BREPcode for {what[:40]}. It opens in your browser.", "happy")
            return
        m = OUR_BRIGHT.match(plain)
        if m:
            print(f"\n> {command}")
            down, up, to1, to2, word, phrase = m.groups()
            word = (word or "").lower(); phrase = (phrase or "").lower()
            if to1 or to2:
                level = brightness(set_to=int(to1 or to2))
            elif word in ("max", "maximum", "full", "high") or "full" in phrase or "max" in phrase:
                level = brightness(set_to=100)
            elif word in ("min", "minimum", "low"):
                level = brightness(set_to=10)
            elif word == "half":
                level = brightness(set_to=50)
            else:
                darker = bool(down) or word == "down" or any(k in phrase for k in ("dimmer", "darker", "too bright"))
                level = brightness(step=-20 if darker else 20)
            self.acted = level is not None
            self.say(f"Brightness {level} percent." if level is not None else "This screen won't let me change its brightness. Its own buttons will.", "happy" if level is not None else "sad")
            return
        if OUR_MICS.match(plain):
            print(f"\n> {command}")
            mics = microphones(); using = load_settings().get("mic") or "the Windows default"
            self.say("I'm on " + using[:30] + ". " + ("Say use microphone and a number: " + ", ".join(f"{n}, {name[:22]}" for n, name in enumerate(mics[:5], 1)) + "." if mics else "I can't see any microphones."), "heard")
            return
        m = OUR_MIC.match(plain)
        if m:
            want = (m.group(1) or m.group(2) or "").strip().lower().rstrip("."); mics = microphones(); pick = None
            number = int(want) if want.isdigit() else NUMS.get(want)
            if number and 1 <= number <= len(mics):
                pick = mics[number - 1]
            elif want in ("default", "windows default", "normal", "usual"):
                pick = ""
            elif want:
                import difflib
                scored = sorted(((max(difflib.SequenceMatcher(None, want, name.lower()).ratio(), 0.9 if want in name.lower() else 0.0), name) for name in mics), reverse=True)
                pick = scored[0][1] if scored and scored[0][0] >= 0.5 else None
            if pick is not None:
                print(f"\n> {command}   (microphone: {pick or 'Windows default'})")
                save_settings({"mic": pick})
                self.say(f"Switching to {pick[:30] or 'the Windows default microphone'}. One moment.", "happy")
                self.restart = bool(self.listener)            # listening starts again on the new microphone
                return
            if mics and re.search(r"microphone|\bmic\b", plain, re.I) and want:
                print(f"\n> {command}")
                self.say("I don't see that microphone. Say list microphones to hear them.", "heard")
                return
        _w = self.window(); front = screen.window_title(_w).lower() if _w else ""
        m = OUR_WATCH.match(plain)
        if m:
            n = m.group(2).lower(); count = float(n) if n.isdigit() else _COUNTS.get(n, 1); unit = m.group("unit").lower()
            every = count * (1 if unit.startswith("s") else 3600 if unit.startswith("h") else 60); every = max(20.0, min(6 * 3600.0, every))
            what = re.sub(r"^(?:the |my |on )", "", m.group("what").strip(), flags=re.I); msg = watch_message(m.group("act"))
            hwnd = screen.match_window(what) or screen.guess_window(what)
            print(f"\n> {command}   (watch {what} every {every:g} s" + (f", ask {msg!r} if quiet)" if msg else ", tell me if quiet)"))
            if not hwnd:
                self.say(f"I can't find a window called {what} to watch.", "sad"); return
            if msg and CAREFUL_PLACES.search(screen.window_title(hwnd)):
                msg = None                                     # never type into mail or a checkout on a timer: it will only tell you
            watches = [w for w in (load_settings().get("watches") or []) if w.get("what", "").lower() != what.lower()]
            watches.append({"what": what, "every": every, "say": msg, "next": time.time() + every, "mark": None if self.args.dry_run else self.watch_look(hwnd)[0], "quiet": 0, "runs": 0})
            if not self.args.dry_run: save_settings({"watches": watches})
            span = f"{every / 60:g} minutes" if every >= 60 else f"{every:g} seconds"
            self.say(f"I'll look at {what} every {span}. If nothing has changed" + (f", I'll type \u201c{msg}\u201d there." if msg else ", I'll tell you.") + " Say stop watching to end it.", "happy")
            return
        m = OUR_UNWATCH.match(plain)
        if m:
            what = re.sub(r"^(?:the |my |on )", "", (m.group("what") or "").strip().lower()); watches = list(load_settings().get("watches") or [])
            keep = [] if what in ("", "everything", "all", "it", "that") else [w for w in watches if what not in w.get("what", "").lower()]
            print(f"\n> {command}   (stop watching: {len(watches) - len(keep)} ended)")
            if not self.args.dry_run: save_settings({"watches": keep})
            self.say("Stopped watching." if len(keep) < len(watches) else "I wasn't watching that.", "happy")
            return
        if OUR_WATCHES.match(plain):
            watches = list(load_settings().get("watches") or [])
            self.say(("I'm watching " + "; ".join(f"{w['what']} every {float(w['every']) / 60:g} minutes" + (f", asking {w['say']} if it goes quiet" if w.get('say') else "") for w in watches) + ".") if watches else "I'm not watching anything.", "heard")
            return
        if OUR_MODELS_LIST.match(plain):
            print(f"\n> {command}   (BREPcode model list)")
            if not self.args.dry_run and not brepcode.alive(): brepcode.start()
            fam, cats = brepcode.families() if brepcode.alive() else ([], {})
            if fam:
                self.say(f"BREPcode has {len(fam)} tested designs, in {len(cats)} groups: " + ", ".join(list(cats.values())[:18]) + ". Some of them: " + ", ".join(t for t, _ in fam[:40]) +
                         ". It also makes plain boxes, cylinders, cones, spheres and tubes. Say: make a phone stand in BREPcode.", "heard")
            else:
                self.say("BREPcode is not open, so I can't read its model list. I can still make plain boxes, cylinders, cones, spheres and tubes.", "heard")
            return
        m = OUR_SHAPE_SHOW.match(plain)
        if m and not TUTOR.search(plain) and not re.search(r"\b(?:diagram|chart|flow ?chart|how (?:a|an|the|it)|steps|parts of)\b", plain, re.I):
            shape = brepcode.simple_shape(m.group(1))
            if shape:
                print(f"\n> {command}   (a turning {shape['kind']}: {shape['label']})")
                if not self.args.dry_run:
                    zoomer.model(shape["kind"], shape["dims"], shape["label"], "Say: make it in BREPcode, or close it", ttl=90); self.last_shape = shape; self.acted = True
                    zoomer.bubble("", "happy", ttl=15)
                return
        if getattr(self, "last_shape", None) and self.last_shape.get("code") and re.match(r"^(?:make|build|open|put) (?:it|that|this)(?: (?:in|into) brep ?code)?$|^(?:in )?brep ?code$", plain, re.I):
            shape = self.last_shape; print(f"\n> {command}   (BREPcode: {shape['label']})")
            if not self.args.dry_run:
                zoomer.spot_clear()
                if not brepcode.alive(): self.say("Opening BREPcode.", "working"); brepcode.start()
                if brepcode.alive():
                    out = brepcode.call("set_code", code=shape["code"] or "", name=shape["label"].split(":")[0]); brepcode.call("fit", timeout=10)
                    hb = next((h for h, t in screen.list_windows() if t.lower().startswith("brepcode")), None)
                    if hb: screen.activate(hb); self.forced = hb
                    self.brep_reply(out, f"{shape['label']}, in BREPcode.")
                else:
                    self.say("I couldn't reach BREPcode. Is it installed?", "sad")
            return
        if re.match(r"^(?:close|hide|clear|stop)(?: the| that)? (?:model|shape|preview|spinning .*)$", plain, re.I) and zoomer.showing() == "model":
            zoomer.spot_clear(); zoomer.bubble("", "happy", ttl=10); return
        if OUR_VISION.match(plain) or OUR_VISION_OFF.match(plain):
            on = bool(OUR_VISION.match(plain))
            if not self.args.dry_run: screen.VISION = on; save_settings({"vision": on})
            print(f"\n> {command}   (vision mode {'on' if on else 'off'})")
            self.say("Vision mode is on. I work from what I can see, and click where the words are." if on else "Vision mode is off. I'm reading apps the usual way again.", "happy")
            return
        if OUR_MAPDOC.match(plain) and not getattr(self, "last_map", None):
            maps = os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl", "maps")
            latest = max((os.path.join(maps, d) for d in os.listdir(maps)), key=os.path.getmtime, default=None) if os.path.isdir(maps) else None
            if latest and os.path.exists(os.path.join(latest, "map.docx")): self.last_map = latest          # the most recent map, from an earlier run
            else:
                print(f"\n> {command}"); self.say("I haven't mapped an app yet. Say map this app first, and I'll write it up as a document.", "heard"); return
        if OUR_MAPDOC.match(plain) and getattr(self, "last_map", None):
            doc = os.path.join(self.last_map, "map.docx")
            print(f"\n> {command}   (the map as a document)")
            if os.path.exists(doc):
                if not self.args.dry_run: os.startfile(doc)
                self.say("Here is the document: every screen, with its picture, tabs and columns.", "happy")
            else:
                self.say("The map is in its folder, but I could not make a Word document of it here.", "sad")
            return
        m = OUR_SITE_SEARCH.match(plain)
        if m:
            site, q = ((m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3)))
            import urllib.parse
            print(f"\n> {command}   (search {site}: {q})")
            if not self.args.dry_run:
                self.open_url(SITE_SEARCH[site.lower()].format(q=urllib.parse.quote_plus(q.strip()))); self.acted = True
            self.say(f"Searching {site.title()} for {q}.", "happy")
            return
        m = OUR_NEW_DOC.match(plain)
        if m:
            kind = (m.group(1) or m.group(2)).lower(); print(f"\n> {command}   (new Google {kind})")
            if not self.args.dry_run:
                self.open_url(NEW_DOCS[kind]); self.acted = True
            self.say(f"A new {kind} is opening.", "happy")
            return
        m = OUR_REPLY.match(plain)
        if m and MAIL_WINDOWS.search(front):
            reply, els = self.mail_part(_w, ("reply",), ("button", "menuitem", "link"))
            if reply is not None:
                print(f"\n> {command}   (reply: {(m.group('body') or '')[:50]})")
                if not self.args.dry_run:
                    out = self.execute({"do": "click", "id": reply["id"], "risky": False}, els)
                    if not out.startswith(("cancelled", "failed")) and m.group("body"):
                        box, els = self.mail_part(_w, ("message body", "message", "page 1 content"), ("edit", "document"), wait=5.0)
                        if box is not None:
                            l, t, r, b = box["rect"]; hands.glide_to((l + r) // 2, t + min(60, (b - t) // 2), 0.15); hands.click(); time.sleep(0.25)
                            text = m.group("body").strip(); text = text[:1].upper() + text[1:] + ("" if text[-1:] in ".!?" else ".")
                            hands.type_text(text); self.acted = True
                    self.say("Ready to review. Say send it when you are happy with it.", "happy")
                return
        m = OUR_EMAIL.match(plain)
        if m and not TUTOR.search(plain):
            to = (m.group("to") or m.group("to2") or "").strip()
            nm = mailfields.NEW.match(plain.strip(" .!?"))
            subj = (nm.group("subject") or "") if nm else ""
            if nm and nm.group("to"):
                to = nm.group("to")
            if self.compose_email(to, (m.group("body") or (nm.group("body") if nm else "") or "").strip(), command, subject=subj):
                return
        if OUR_SENDIT.match(plain) and MAIL_WINDOWS.search(front):
            send, els = self.mail_part(_w, ("send",), ("button", "splitbutton"))
            if send is not None:
                print(f"\n> {command}   (send the email: asks first)")
                if not self.args.dry_run:
                    out = self.execute({"do": "click", "id": send["id"], "risky": True}, els)        # mail always waits for a yes
                    self.say("Sent." if not out.startswith(("cancelled", "failed")) else "Not sent.", "happy" if not out.startswith(("cancelled", "failed")) else "sad")
                return
        self.brep_open = ("brepcode" in front or "brepcode" in plain.lower()) and brepcode.alive()      # its app is in front (or named) and its bridge answers
        if self.brep_open and self.brep_local(plain, command):
            return
        m = OUR_MOVE.match(plain)
        if m and (m.group(1) or "this").lower() not in ("slide", "slides", "the slide", "cursor", "mouse", "pointer", "bubble"):
            print(f"\n> {command}")
            return self.move_window(m.group(1).strip(), m.group(2), m.group(3))
        m = OUR_HOME.match(plain)
        if m:
            print(f"\n> {command}")
            which = next(g for g in m.groups() if g)
            return self.open_folder(home_folder(which), which.title())
        if OUR_UP.match(plain) and explorer_at(screen.foreground_window())[0] is not None:
            print(f"\n> {command}   (up a folder)")
            if not self.args.dry_run: hands.press("alt+up")
            return
        m = OUR_FOLDER.match(plain)
        if m and not TUTOR.search(plain):
            asked = (m.group(1) or m.group(2)).strip(); path = find_place(asked, self.roots(), folders=True)
            if path:
                print(f"\n> {command}")
                return self.open_folder(path, os.path.basename(path))
            if m.group(1):                                   # they said "folder", so it is one: say it was not found rather than guess at an app
                print(f"\n> {command}"); self.say(f"I couldn't find a folder called {asked}.", "sad"); return
        m = OUR_FILE.match(plain)
        if m and not everyday.whole(plain) and len(clauses(plain)) == 1 and not apps.find(plain[5:] if plain.lower().startswith("open ") else plain):
            kind = m.group(2).lower(); path = find_place(m.group(1), self.roots(), folders=False, exts=KINDS_OF_FILE[kind])
            path = path or recent_file(m.group(1), KINDS_OF_FILE[kind])       # not in the usual folders: something opened lately, wherever it is kept
            path = path or indexed_file(m.group(1), KINDS_OF_FILE[kind])      # or anywhere at all, through the search index Windows keeps
            if path:
                where = re.match(r"^(?:find|where(?:'s| is)|locate|show me where)\b", plain, re.I)
                print(f"\n> {command}\n   -> {'show' if where else 'open'} file {path}")
                if not self.args.dry_run:
                    if where:                                                # "find my tax return pdf": show where it is, with it picked out
                        subprocess.Popen(["explorer", "/select,", path]); self.say(f"Here it is, in {os.path.basename(os.path.dirname(path))}.", "happy")
                    else:
                        self.say(f"Opening {os.path.splitext(os.path.basename(path))[0]}.", "working"); os.startfile(path)
                    self.acted = True
                return
            if kind != "file":
                print(f"\n> {command}"); self.say(f"I couldn't find a {kind} called {m.group(1)}.", "sad"); return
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
        if OUR_POPUP.match(plain):
            print(f"\n> {command}")
            hwnd = self.window()
            if not (hwnd and self.clear_popups(hwnd)):
                hands.press("escape")                          # nothing with a close button: Escape is what a person would try
                zoomer.bubble("", "happy", ttl=15)
            return
        if OUR_BASIC.match(plain) or OUR_AI.match(plain):
            on = bool(OUR_AI.match(plain))
            print(f"\n> {command}   ({'AI on' if on else 'basic mode'})")
            save_settings({"ai": on, "key_ok": None})
            ok, note = announce_brain()                          # flashes the colour of what is now in charge
            if not on:
                self.say("Basic mode. No AI, nothing sent anywhere. Say AI mode to switch back.", "heard")
            elif ok:
                self.say(f"AI mode, using {note}.", "happy")
            else:
                self.say("AI mode is on, but no model is connected. Add a key in my settings." if note == "no key" else f"AI mode is on, but it is not connected: {note}.", "sad")
            return
        if OUR_MUTE.match(plain):
            print(f"\n> {command}   (muted)")
            save_settings({"muted": True})
            zoomer.topic = None
            zoomer.bubble("Muted, microphone off. Double-click me to bring me back." if load_settings().get("mute_off") else "Muted. Say Hey Bubbl, unmute. Or double-click me.", "muted", ttl=20)
            self.text_until = time.monotonic() + 5
            return
        if command == SETUP or OUR_SETUP.match(plain):
            self.setup()
            return
        if re.match(r"^(?:practice|learn|train)(?: (?:my|your))? name$", plain.strip(" .!?"), re.I):
            command = NAMEJOB
        if command == NAMEJOB:
            self.learn_name(load_settings().get("name") or "")
            return
        m = OUR_NAME.match(plain.strip(" .!?"))
        if m and not NOT_A_NAME.match(m.group("name")):
            name = " ".join(w[:1].upper() + w[1:] for w in m.group("name").split())
            print(f"\n> {command}   (my name: {name})")
            if self.args.dry_run:
                return
            self.learn_name(name)
            return
        if OUR_NAME_RESET.match(plain.strip(" .!?")) and re.search(r"name|bubbl|bubble", plain, re.I):
            print(f"\n> {command}   (my name: Bubbl again)")
            if not self.args.dry_run:
                save_settings({"name": "", "name_heard": [], "name_trained": ""}); voice.set_name("")
            self.say("Okay, I'm Bubbl again. Say Hey Bubbl.", "happy")
            return
        if OUR_WHATNAME.match(plain.strip(" .!?")):
            print(f"\n> {command}   (my name)")
            n = voice.wake_name()
            self.say(f"I'm {n}. Say Hey {n}, then what you want." + ("" if n != "Bubbl" else " You can give me a name of your own: say, call yourself, and the name."), "happy")
            return
        m = OUR_MINE.match(plain)
        mine = load_settings().get("mine", {}) if m else {}
        kind = {"e-mail": "email", "mail": "email", "inbox": "email"}.get(m.group(1).lower(), m.group(1).lower()) if m else ""
        if m and mine.get(kind):
            print(f"\n> {command}   (your {kind} is {mine[kind]})")
            acct = str(load_settings().get("gmail_account") or "").strip()
            if kind == "email" and acct and re.search(r"gmail", str(mine[kind]), re.I):
                import urllib.parse
                if not self.args.dry_run:
                    self.open_url(f"https://mail.google.com/mail/?authuser={urllib.parse.quote(acct)}#inbox"); self.acted = True
                self.say(f"Your {acct} inbox.", "happy"); return          # the Gmail account chosen in Settings, not whichever the browser picks
            self.open_thing("open", mine[kind])           # chosen in setup: no hunting, no model
            return
        m = OUR_MAP.match(plain)
        if m:
            print(f"\n> {command}")
            self.map_app(next((g for g in m.groups() if g), "").strip())
            return
        if OUR_USAGE.match(plain):
            print(f"\n> {command}")
            log = load_usage(); day = log.get("days", {}).get(time.strftime("%Y-%m-%d"), {}); last = log.get("last", {}); total = log.get("total", {})
            if not total:
                self.say("Nothing yet. Simple commands use no tokens at all.", "heard")
                return
            self.say(f"Today: {day.get('in', 0) + day.get('out', 0):,} tokens, about {money(day.get('cost', 0.0))}. "
                     f"Last request: {last.get('in', 0) + last.get('out', 0):,}. All time: about {money(total.get('cost', 0.0))}.", "heard")
            return
        if OUR_LINK.match(plain):
            print(f"\n> {command}")
            zoomer.bubble("Checking the connection", "thinking", ttl=30)
            ok, note = (False, "basic mode") if brain_kind() == "basic" and not load_settings().get("ai", True) else check_brain()
            zoomer.tint = BRAIN_TINT[brain_kind()]
            self.say("I'm in basic mode: no AI. Say AI mode to switch." if note == "basic mode" else f"Yes. Connected to {note}." if ok else ("No model is connected. Add a key in my settings." if note == "no key" else f"Not connected: {note}."), "happy" if ok else "sad")
            return
        if OUR_SPOT_CLEAR.match(plain):
            print(f"\n> {command}")
            zoomer.spot_clear()
            zoomer.bubble("", "happy", ttl=15)
            return
        for rx, combo, line in OUR_SCREENS:
            if rx.match(plain):
                print(f"\n> {command}   ({combo})")
                if "shift" in combo and self.window():
                    screen.activate(self.window())      # it is the window in front that moves
                    time.sleep(0.15)
                hands.press(combo)
                self.say(line, "happy")
                return
        m = OUR_PRESENCE.match(plain)
        if m:
            print(f"\n> {command}")
            now = presence(); g = m.groupdict()
            lvl = (int(m.group(1)) if m.group(1).isdigit() else _NUM[m.group(1).lower()]) if m.group(1) else 0 if g["bg"] else 1 if g["quiet"] else 2 if g["normal"] else 3 if g["show"] else 4 if g["face"] else min(4, now + 1) if g["more"] else max(0, now - 1)
            save_settings({"presence": lvl}); zoomer.presence = lvl
            self.say(("Out of sight. I'll work in the background and tell you when I'm done.", "Quiet. I'll stay where you are and say each step here.",
                      "Normal. I'll bring the app forward and point at what I press.", "Show me. I'll zoom in closer on every step.",
                      "Front and centre. Full screen, biggest zoom.")[lvl], "happy")
            self.acted = True
            return
        m = OUR_SIMPLE.match(plain)
        if m:
            on = not re.search(r"\b(?:off|stop|normal|full|longer|more detail|detailed)\b", plain, re.I)
            print(f"\n> {command}   (simple replies {'on' if on else 'off'})")
            if not self.args.dry_run:
                save_settings({"simple": on})
            self.say("Simple replies on." if on else "Simple replies off. I'll give you the full answer again.", "happy")
            return
        # ---- videos (Gemini Omni Flash; Veo is shut down): words, the screen, a file, the webcam, or the last picture.
        # They take minutes and cost money, so: the price first and a yes, then they are made on a thread while you keep working.
        if videos.STATUS.match(plain):
            print(f"\n> {command}   (can it make videos)")
            if self.args.dry_run:
                return
            ok, words = videos.check()
            self.say(words, "happy" if ok else "heard")
            return
        if videos.wanted(plain):
            src = videos.source(plain); secs, aspect, res = videos.settings_from(plain)
            print(f"\n> {command}   (make a video{' from the ' + src if src else ''}: {secs} s, {aspect}, {res})")
            if self.args.dry_run:
                return
            if not videos.key():
                zoomer.panel("settings")
                self.say("Making videos needs a Google Gemini key on the paid tier. I opened Settings: paste it under AI services, Google Gemini API key.", "heard"); return
            if getattr(self, "_video_busy", False):
                self.say("I'm still making the last video. I'll tell you when it's ready.", "heard"); return
            ref = ""
            if src == "screen":
                ref = images.grab_screen()
            elif src == "camera":
                ref, why = images.grab_camera()
                if not ref:
                    self.say(f"No webcam picture: {why}.", "sad"); return
            elif src == "file":
                ref = images.clipboard_picture()
                if not ref:
                    self.say("Copy a picture file first, then ask again.", "heard"); return
            elif src == "last":
                ref = images.latest()
                if not ref or not os.path.exists(ref):
                    self.say("There's no picture to animate yet. Make one first, or say what the video should show.", "heard"); return
            prompt = videos.ref_prompt(plain, src) if ref else plain
            if load_settings().get("ai_spend", "free") == "ask":
                if not self.confirm(f"A {secs} second {res} video costs {videos.price_words(secs, res)} on your Google bill"):
                    self.say("Okay, no video.", "heard"); return
            else:
                print(f"   (spending freely: {videos.price_words(secs, res)})"); zoomer.tag(f"Video: {videos.price_words(secs, res)} on your Google bill", ttl=10)
            self._video_busy = True
            win = zoomer.in_window()                               # in the bubble by default; its own window only when asked

            def make_video(prompt=prompt, ref=ref, secs=secs, aspect=aspect, res=res, asked=plain, win=win):
                try:
                    t_made = time.monotonic()
                    if win:
                        zoomer.video("busy", prompt=asked, note="Starting...")
                    else:
                        zoomer.media("busy", "video", prompt=asked, note="Making the video")
                    def progress(t):
                        left = f"{int(t) // 60}:{int(t) % 60:02d}"
                        if win:
                            zoomer.video("busy", prompt=asked, note=f"Google is making it: {left} so far")
                            if not self.listener or not self.listener.busy.is_set():
                                zoomer.bubble(f"Video {left}", "thinking", ttl=8)
                    path, why = videos.make(prompt, ref or None, secs, aspect, res, progress=progress)
                    if path:
                        if win:
                            zoomer.video("show", path, prompt=asked)
                        else:
                            zoomer.media("show", "video", path, prompt=asked, note=f"Made in {time.monotonic() - t_made:.0f} s. Plays on a loop, without sound.")
                        self.say("Your video is ready.", "happy")
                    else:
                        if win:
                            zoomer.video("error", prompt=asked, note=f"I couldn't make the video: {why}.")
                        else:
                            zoomer.media("clear")
                        self.say(f"I couldn't make the video: {why}.", "sad")
                finally:
                    self._video_busy = False
            threading.Thread(target=make_video, daemon=True).start()
            self.acted = True
            self.say("Making it. Videos take a minute or more, so keep working; I'll tell you when it's ready.", "happy")
            return
        # ---- pictures, made with a Gemini key kept for that one job
        if images.SET_KEY.match(plain):
            print(f"\n> {command}   (images key from the clipboard)")
            if self.args.dry_run:
                return
            got = (hands._clip_text() or "").strip()
            if not got or " " in got:
                self.say("Copy your Gemini key first, then say: use the key I copied for pictures. You can get one free at aistudio.google.com.", "heard"); return
            zoomer.bubble("Checking the Gemini key", "thinking", ttl=20)
            ok, words = images.setup(got, save_settings)
            if ok:
                save_settings({"image_key": turbo.protect(got)})
                try:
                    hands._clip_set(__import__("win32clipboard").CF_UNICODETEXT, " ", private=True)
                except Exception:
                    pass
            self.say(words + (" I cleared the key off the clipboard." if ok else ""), "happy" if ok else "sad")
            return
        if images.STATUS.match(plain):
            print(f"\n> {command}")
            cfg = load_settings()
            self.say(f"Yes, with {(cfg.get('image_model') or 'Gemini').split('/')[-1]}." if images.ready(cfg) else "Not yet. Paste a Gemini key in Settings, under AI services, Images key.", "heard")
            return
        if images.OPEN.match(plain):
            print(f"\n> {command}   (open the picture maker)")
            if self.args.dry_run:
                return
            ok = images.ready()
            zoomer.picture("open", note="" if ok else images.NO_KEY)
            self.say("Type or say what you want. You can start from the screen, a file or the webcam." if ok else "You'll need a Gemini key first. Paste it in Settings, under AI services, Images key.", "heard")
            return
        if images.wanted(plain) or images.editing(plain):
            src = images.reference(plain)
            edit = not src and images.editing(plain) and not images.wanted(plain)
            print(f"\n> {command}   ({'change the picture' if edit else 'make a picture' + (' from the ' + src if src else '')}: {plain[:60]})")
            if self.args.dry_run:
                return
            if not images.ready():
                zoomer.panel("settings")
                self.say("Making pictures needs a Google Gemini key. I opened Settings: paste it under AI services, Images key.", "heard")
                return
            ref = ""
            if src == "screen":
                ref = images.grab_screen()                      # before the bubble says anything, so it is the screen as you saw it
                if not ref:
                    self.say("I couldn't grab the screen.", "sad"); return
            elif src == "camera":
                zoomer.bubble("Looking through the webcam", "thinking", ttl=10)
                ref, why = images.grab_camera()
                if not ref:
                    self.say(f"No webcam picture: {why}.", "sad"); return
            elif src == "file":
                ref = images.clipboard_picture()
                if not ref:
                    zoomer.picture("pick", prompt=plain)
                    self.say("Pick the picture in the window, or drop one on it, then press Make the picture. Or copy a picture file and ask again.", "heard")
                    return
            zoomer.bubble("Changing the picture" if edit else "Making the picture", "thinking", ttl=150)
            win = zoomer.in_window(); t_made = time.monotonic()       # in the bubble by default; its own window only when asked
            if win:
                zoomer.picture("busy", prompt=plain, ref=ref)
            else:
                zoomer.media("busy", "picture", prompt=plain, note="Changing the picture" if edit else "Making the picture")
            prompt = f"Change this picture: {plain}" if edit else images.ref_prompt(plain, src) if ref else plain
            path, words = images.generate(prompt, edit_from=images.last["path"] if edit else None, save=save_settings, refs=[ref] if ref else None)
            if not path:
                if win:
                    zoomer.picture("error", prompt=plain, note=f"I couldn't make that picture: {words}.", ref=ref)
                else:
                    zoomer.media("clear")
                self.say(f"I couldn't make that picture: {words}.", "sad"); return
            try:
                from PIL import Image
                with Image.open(path) as im:
                    clips.add_image(im, src="Gemini picture")
            except Exception as e:
                print(f"   (not added to My clips: {e})")
            if win:
                zoomer.picture("show", path, prompt=plain, note=words, ref=ref)
            else:
                zoomer.media("show", "picture", path, prompt=plain, note=f"Made in {time.monotonic() - t_made:.0f} s")
            self.acted = True
            self.say("Here it is. Say make it, to change it. It's in My clips too.", "happy")
            return
        # ---- JEV mode: a decision model for quick calls (which control, was that for me)
        if jev.SET_KEY.match(plain) or jev.SET_ACCOUNT.match(plain):
            print(f"\n> {command}   (JEV mode: {'account id' if jev.SET_ACCOUNT.match(plain) else 'key'} from the clipboard)")
            if self.args.dry_run:
                return
            got = (hands._clip_text() or "").strip()
            if not got or " " in got or len(got) > 400:
                self.say("Copy it first, then say that again.", "heard"); return
            if jev.SET_ACCOUNT.match(plain):
                if not re.fullmatch(r"[0-9a-f]{32}", got):
                    self.say("That doesn't look like a Cloudflare account id. It is 32 letters and numbers, on your Cloudflare dashboard.", "heard"); return
                save_settings({"cf_account": got})
                key = jev._unprotect(load_settings().get("jev_key", "")) if load_settings().get("jev_key") else ""
                if not key:
                    self.say("Got the account id. Now copy your Cloudflare API token and say: use the key I copied for Jev.", "happy"); return
                ok, words = jev.setup(key, save_settings, provider="cloudflare-clef", account=got)
                self.say(words, "happy" if ok else "sad"); return
            zoomer.bubble("Checking the key", "thinking", ttl=20)
            ok, words = jev.setup(got, save_settings, account=load_settings().get("cf_account", ""))
            save_settings({"jev_key": turbo.protect(got)})                    # kept either way: an account id may still be on its way
            try:
                hands._clip_set(__import__("win32clipboard").CF_UNICODETEXT, " ", private=True)
            except Exception:
                pass
            self.say(words + " I cleared it off the clipboard.", "happy" if ok else "sad")
            return
        m = jev.SWITCH.match(plain)
        if m:
            print(f"\n> {command}")
            off = "off" in ((m.group("a") or "") + (m.group("b") or "")).lower() or (m.group("c") or "").lower() == "stop using"
            save_settings({"jev": not off})
            if off:
                self.say("JEV mode is off.", "happy")
            elif jev.config():
                self.say("JEV mode is on. I'll make quick calls with it, and ask the main model when it isn't sure.", "happy")
            else:
                self.say("JEV mode needs a key. Copy your TypeSafe key or Cloudflare token, then say: use the key I copied for Jev.", "heard")
            return
        if jev.STATUS.match(plain):
            print(f"\n> {command}"); c = jev.config()
            name = {"typesafe": "TypeSafe's Jev", "cloudflare-clef": "Cloudflare's Clef", "cloudflare-jev": "Jev through Cloudflare"}.get(c[0], "") if c else ""
            self.say((f"JEV mode is on, with {name}." + (f" The last call took {jev.last['ms']:.0f} milliseconds." if jev.last["used"] else "")) if c else "JEV mode isn't set up.", "heard")
            return
        # ---- turbo: a second, very fast chat model beside the main one
        if turbo.SET.match(plain):
            print(f"\n> {command}   (turbo key from the clipboard)")
            if self.args.dry_run:
                return
            key = (hands._clip_text() or "").strip()
            if not key or " " in key or len(key) > 300 or not turbo.provider_of(key):
                self.say("Copy the key first, then say: use the key I copied for turbo. It works with Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI and Anthropic keys.", "heard")
                return
            zoomer.bubble("Checking the turbo key", "thinking", ttl=20)
            ok, words = turbo.setup(key, save_settings)
            if ok:
                save_settings({"turbo_key": turbo.protect(key), "turbo": True})
                try:
                    hands._clip_set(__import__("win32clipboard").CF_UNICODETEXT, " ", private=True)   # the key does not stay on the clipboard
                except Exception:
                    pass
                turbo.warm()
            print(f"   ({words})")
            self.say(words + (" I cleared the key off the clipboard." if ok else ""), "happy" if ok else "sad")
            return
        m = turbo.SWITCH.match(plain)
        if m:
            print(f"\n> {command}")
            off = "off" in ((m.group("a") or "") + (m.group("b") or "")).lower() or (m.group("c") or "").lower() == "stop using"
            if off:
                save_settings({"turbo": False}); self.say("Turbo is off. The main model does everything again.", "happy"); return
            save_settings({"turbo": True}); tb = turbo.lane()
            if tb:
                turbo.warm(); self.say(f"Turbo is on: {tb[3]}, {tb[1]}. Quick requests and look-ups go to it.", "happy")
            else:
                self.say("Turbo needs a fast service's key. Copy one, then say: use the key I copied for turbo.", "heard")
            return
        if turbo.STATUS.match(plain):
            print(f"\n> {command}"); tb = turbo.lane()
            self.say(f"Turbo is on: {tb[3]}, {tb[1]}." if tb else ("Turbo is off." if turbo.key_in_use() else "Turbo isn't set up yet."), "heard")
            return
        m = OUR_PACE.match(plain)
        if m:
            print(f"\n> {command}")
            fast = bool(m.group(1)) or plain.lower() in ("go faster", "speed up", "hurry up")
            cfg = load_settings(); cfg["pace"] = "fast" if fast else "show"
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            self.say("Fast mode. I'll barely pause before clicking." if fast else "Back to showing you each click first.", "happy")
            return
        if OUR_LOG.match(plain):
            print(f"\n> {command}")
            path = os.path.join(SESSIONS, time.strftime("%Y-%m-%d"))
            if os.path.isdir(path):
                os.startfile(path)                       # the folder: log.md plus the before and after pictures
                self.say("Here's today's log.", "happy")
            else:
                self.say("Nothing recorded today. Recording is on in dev mode.", "heard")
            return
        m = OUR_SHOT.match(plain)
        if m:
            print(f"\n> {command}")
            self.screenshot(window_only=any(g and g.lower() in ("window", "app") for g in m.groups()))
            return
        if OUR_READ_SCREEN.match(plain):
            print(f"\n> {command}")
            self.read_screen()
            return
        m = OUR_BUBBLE.match(plain)
        if m:
            print(f"\n> {command}")
            want = next(g for g in m.groups() if g).lower()
            want = "clear" if want in ("light", "normal") or want.startswith("see") else want
            cfg = load_settings(); cfg["bubble"] = want
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            self.say({"dark": "Dark bubble it is.", "clear": "Back to clear."}.get(want, f"{want.capitalize()} it is."), "happy")
            return
        m = OUR_REMEMBER.match(plain)
        if m:
            print(f"\n> {command}")
            os.makedirs(os.path.dirname(NOTES_FILE), exist_ok=True)
            new = not os.path.exists(NOTES_FILE) or os.path.getsize(NOTES_FILE) == 0
            with open(NOTES_FILE, "a", encoding="utf-8") as f:
                if new: f.write(knowme.MEMORY_HEAD)
                f.write(f"- {m.group(1).strip()}\n")
            self.say("I'll remember that. It's in your memory file: say open my memory file to see it.", "happy")
            return
        if OUR_READBACK.match(plain):
            print(f"\n> {command}")
            text = " ".join(screen.focused_text().split())
            if not text:
                self.say("There's nothing in the box to read.", "heard")
                return
            print(f"   reading back {len(text)} characters")
            shown = max(4.0, min(20.0, len(text) / 11.0))
            self.text_until = time.monotonic() + shown
            zoomer.bubble(text, "heard", ttl=shown + 12)
            if self.mouth and load_settings().get("speak", True):
                self.mouth.say(text[:1200])          # read back is always out loud when speech is on
            return
        if OUR_FORGET.match(plain):
            print(f"\n> {command}")
            if os.path.exists(NOTES_FILE):
                os.remove(NOTES_FILE)
            self.say("Forgotten.", "heard")
            return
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
        if not hwnd:
            self.say("I can't find that window.", "sad")
            return
        print(f"   [{screen.window_title(hwnd)[:60]}]")
        zoomer.bubble(plain, "heard", ttl=30)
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
                         "(claude-opus-5-5, claude-fable-5-2, or claude-haiku-5-5 for speed)")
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
    args.ptt = args.ptt or saved.get("mode") == "ptt"
    args.record = args.record or args.dev or bool(saved.get("record"))
    screen.VISION = bool(args.vision or saved.get("vision"))
    if os.environ.get("FREEFALL_LOG"):                 # for troubleshooting an installed copy: write the running commentary to this file
        sys.stdout = sys.stderr = open(os.environ["FREEFALL_LOG"], "a", encoding="utf-8", buffering=1)
    if sys.stdout is None and getattr(sys, "frozen", False) and not args.dev:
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
        while True:
            zoomer.bubble("", "idle", ttl=600)
            cmd = input("\nfreefall> ").strip()
            if not cmd:
                zoomer.bubble_hide()
                return
            s.run(cmd)
            if s.restart:
                print("Restart Bubbl to use the change.")
                zoomer.bubble_hide()
                return

    import ctypes
    import queue
    import threading
    import winsound
    pass                    # voice is imported at the top
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "FreeFall.Steerer.Running" + os.environ.get("FREEFALL_INSTANCE", ""))
    if ctypes.windll.kernel32.GetLastError() == 183:   # already running: one listener is plenty
        zoomer.bubble("Already here.", "heard", ttl=4)
        return
    zoomer.ensure_running()
    cached = os.path.isdir(os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub", f"models--Systran--faster-whisper-{args.whisper}"))
    zoomer.bubble("Getting my ears ready..." if cached else "First run: downloading the speech model. About a minute, once.", "working", ttl=600)
    print(f"Loading the speech model ({args.whisper})...")
    listener = voice.Listener(voice.Whisper(args.whisper), ptt_vk=0xA3 if args.ptt else None, patience=float(saved.get("patience", 1.15)))
    listener.complete = known_whole
    listener.device = None
    if saved.get("mic"):                                         # the microphone chosen by voice ("use the headset microphone")
        try:
            import sounddevice as sd
            api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
            listener.device = next((i for i, dev in enumerate(sd.query_devices()) if dev["name"] == saved["mic"] and dev.get("max_input_channels", 0) > 0 and dev.get("hostapi") == api), None)
            print(f"Microphone: {saved['mic']}" + ("" if listener.device is not None else " (not plugged in: using the Windows default)"))
        except Exception:
            pass
    listener.gate = float(saved.get("gate", 0.012))             # set by the setup chat for this room and this voice
    screen.HEARD_AS.update(saved.get("aliases", {}))            # and how this person's app names come out of the recogniser
    FAVOURITES[:] = list(saved.get("favourites", []))           # and the apps they use most
    s = Steerer(args, listener, None)
    timers.say = s.say; timers.SIZE_SAVE = lambda size: save_settings({"timer_size": size}); timers.CURRENT["size"] = saved.get("timer_size", "big")

    def on_voice(started):
        if load_settings().get("muted"):
            return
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
    import threading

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
                os._exit(0)
    threading.Thread(target=quit_watch, daemon=True).start()
    listener.on_level = lambda v: None if (listener.busy.is_set() or (s.answer is not None and s.setup_card is None) or muted[0]) else zoomer.level(v)

    muted = [bool(saved.get("muted"))]      # muted: it hears nothing but "Hey Bubbl, unmute"

    def on_partial(text):
        if muted[0]:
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
                zoomer.bubble(text[-120:], "voice", ttl=15)
        elif not listener.busy.is_set():
            zoomer.bubble(text[-120:], "voice", ttl=15)
    listener.on_partial = on_partial
    if args.record:
        listener.whisper.detail = True
        listener.on_utterance = lambda text, audio, detail: log_utterance(text, audio, detail, keep_audio=args.dev)
    listener.start()
    print('Listening. Hold Right Ctrl and speak.' if args.ptt else 'Listening. Say "Hey Bubbl, click Save".')
    print('Say "stop" while it is working to cancel, or just move the mouse. Ctrl+C quits.')

    want_setup = [False]

    def brain_watch():
        # Say so when a model is really connected: at start, and again whenever a new key is pasted into the menu.
        first = load_settings()
        if not first.get("welcomed"):
            save_settings({"welcomed": True})
            if not (first.get("claude_key") or first.get("brain_url") or os.environ.get("ANTHROPIC_API_KEY")):
                time.sleep(2.0)
                zoomer.panel("welcome")          # first run with no model: say what works now, and what a key adds
            if not args.no_setup and not first.get("setup_done"):
                want_setup[0] = True             # a brand-new install: offer the one-minute setup chat
        announce_brain()
        seen = os.path.getmtime(SETTINGS_FILE) if os.path.exists(SETTINGS_FILE) else 0
        while True:
            time.sleep(2.0)
            try:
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
    deaf = [False]          # the microphone is gone and the bubble is saying so
    held = [False]          # paused by a triple-click on the bubble

    def open_for():
        """How long the conversation stays open after the wake phrase or an exchange: a minute unless Settings says otherwise."""
        try:
            return max(5.0, min(600.0, float(load_settings().get("open_for", OPEN_FOR))))
        except (TypeError, ValueError):
            return OPEN_FOR
    open_until = [0.0]      # until this moment the conversation is open: anything said is taken as a request

    def restart():
        ctypes.windll.kernel32.CloseHandle(mutex)
        zoomer._send({"cmd": "restart"})            # the lens reloads too, in case its file changed
        time.sleep(1.5)
        subprocess.Popen([sys.executable] + sys.argv, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        os._exit(0)

    def worker():
        import comtypes
        comtypes.CoInitialize()                      # screen reading and speech both use COM, on this thread
        s.mouth = voice.Mouth(listener)
        while True:
            cmd, heard = jobs.get()
            listener.stop.clear()
            try:
                before = screen.window_title(screen.foreground_window()) if s.headphones() else ""
            except Exception:
                before = ""
            try:
                s.run(cmd, heard)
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
                follow[0] = time.monotonic() + FOLLOW_UP
                open_until[0] = time.monotonic() + open_for()
                if jobs.empty():
                    listener.busy.clear()
                if s.restart:
                    restart()

    threading.Thread(target=worker, daemon=True).start()
    missed, last_beat = 0, 0.0
    stamps, last_look, bad = (watched_files() if args.dev else {}), 0.0, None
    if args.dev:
        print(f"Dev mode: recording every request to {SESSIONS}, reloading when the code changes.")
    if args.record:
        log_note("Bubbl started" + (" (dev mode)" if args.dev else ""))
    if not args.dev and not selfedit.available() and selfedit.pending() and selfedit.agent(load_settings()):
        s.say("You left me some feedback before. Say: work on my feedback.", "heard")      # saved by the installed app, now that this one can act on it
    while True:
        now = time.monotonic()
        busy, attentive = listener.busy.is_set(), now < max(follow[0], open_until[0] if not args.no_open else 0.0)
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
        paused = bool(load_settings().get("paused"))      # triple-click on the bubble: a full stop until it is clicked again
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
            if paused or (muted[0] and load_settings().get("mute_off")):
                listener.off.set()
            else:
                listener.off.clear()
        if muted[0] and (not was or now - last_beat > 5):
            last_beat = now
            zoomer.topic = None; zoomer.bubble("Paused. Click me the same way to carry on." if paused else "", "muted", ttl=15)   # a crossed-out microphone (and why, when paused)
            follow[0] = open_until[0] = 0.0
        elif was and not muted[0]:
            last_beat = 0.0
            zoomer.bubble("Listening again.", "happy", ttl=6); s.text_until = now + 2.5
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
                listener.whisper.prompt = f"Hey {voice.wake_name()}, type into Claude. Hey {voice.wake_name()}, click Save. Apps: " + ", ".join(names[:10] + [k for k in known if k not in names]) + "." + \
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
        if muted[0]:
            said, woke = voice.strip_wake(heard)
            if woke and OUR_UNMUTE.match(normalize(said)):
                print("\n> unmute"); save_settings({"muted": False})
            continue                                 # muted: everything else goes unheard
        note_heard(heard)
        if s.answer is not None:
            # what it finally heard, shown even when it is wrong: the read-along's result, or the words themselves
            if not s.show_read((getattr(s, "read_prefix", "") + " " + heard).strip(), final=True):
                zoomer.bubble(heard[-120:], "heard", ttl=6)
            s.answer.put(heard)                      # a yes or no is being waited for
            continue
        if s.dictating is not None:
            s.dictating["pending"] += 1
            jobs.put((DICT + heard, heard))          # dictating: every phrase goes straight to the box, no wake phrase
            continue
        heard = unglue(heard)                        # "OpenNotepad" -> "Open Notepad"
        cmd, woke = (heard, True) if args.ptt else voice.strip_wake(heard, name=known[0])
        if not woke and not args.ptt:
            rest, named = voice.strip_wake(heard, name=True)
            if named and (voice.COMMANDISH.match(rest) or DICT_WISH.match(rest.strip().rstrip(".!?")) or known_whole("hey freefall " + rest)):
                cmd, woke = rest, True               # "Bubbl, open Notepad": the recogniser often drops the "Hey"; the name plus a clear request is enough
        unsure = False
        if woke and not args.ptt:
            known[0] = known[0] or bool(voice.WAKE.match(heard))
            if not args.no_open:
                open_until[0] = now + open_for()     # the wake phrase opens the conversation by itself: a minute to follow up without saying it again
        stay_open = not args.no_open and load_settings().get("stay_open", True)
        if not woke and now < open_until[0] and OUR_HUSH.match(heard.strip().rstrip(".!?")):
            open_until[0] = follow[0] = 0.0          # "that's all": close the conversation
            zoomer.bubble("", "listening", ttl=15); last_beat = 0.0
            continue
        if not woke and stay_open and (busy or now < open_until[0]) and (len(heard.split()) >= 3 or voice.COMMANDISH.match(heard) or voice.YES.match(heard.strip())):
            cmd, woke, unsure = heard, True, True    # the conversation is open: taken as for Bubbl, but marked as unsure (a stray word or two is not taken at all)
        if not woke and (busy or attentive) and voice.COMMANDISH.match(heard):
            cmd, woke = heard, True                  # a follow-up: no wake phrase needed
        if not woke and stay_open and time.monotonic() < getattr(s, "asked_until", 0) and len(heard.split()) >= 1:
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
        if not woke:
            last_beat = 0.0                          # not for us: stop showing "hearing"
            if args.record:
                log_note(f"heard, but no wake phrase: \"{heard[:120]}\"")
            if voice.sounds_like_a_command(heard) and now - getattr(s, "_hinted", 0.0) > 20:
                # It sounds like a request, but the wake phrase was not heard: say so in the bubble (not out loud), instead of nothing
                s._hinted = now
                zoomer.bubble(f"I heard \u201c{heard.strip()[:80]}\u201d but not my name, so I left it. Say Hey {voice.wake_name()} first.", "heard", ttl=7)
            continue
        # Don't act on half a sentence: if it trails off on "and", "into", a comma... wait for the rest.
        plain_cmd = cmd.strip().rstrip(".!?")
        short_order = bool(voice.COMMANDISH.match(cmd)) and len(cmd.split()) <= 7 or (bool(DICT_ASK.match(plain_cmd)) and len(plain_cmd.split()) > 1) \
            or known_whole(heard)                    # a whole request it knows: no waiting to see if more is coming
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
                    zoomer.bubble(cmd[-120:], "voice", ttl=15)
                else:
                    time.sleep(0.05)
        while not busy and (not cmd or voice.UNFINISHED.search(cmd)):
            trailing = False
            if not cmd:
                winsound.Beep(880, 70)
            zoomer.bubble(f"{cmd} ..." if cmd else "Listening...", "heard", ttl=10)
            more = listener.next(timeout=1.4 if trailing else 3)
            if not more:
                break
            note_heard(more)
            cmd = f"{cmd} {voice.strip_wake(more)[0]}".strip()
        cmd = cmd.strip()
        if not cmd:
            continue
        if voice.STOP.match(cmd):
            listener.stop.set()
            zoomer.release()
            continue
        if cmd.lower().rstrip(".!") in ("quit freefall", "exit freefall", "goodbye"):
            zoomer.bubble("Bye.", "heard", ttl=3)
            time.sleep(1.0)
            zoomer.bubble_hide()
            return
        cmd = tidy_heard(cmd)
        listener.busy.set()
        mark_heard(cmd, "asked")
        jobs.put(((UNSURE if unsure else "") + cmd, heard))

def run_script():
    """python freefall.py ... (the trampoline at the top of this file lands here)."""
    try:
        main()
    except KeyboardInterrupt:
        zoomer.release()
        zoomer.bubble_hide()
        sys.exit(0)
