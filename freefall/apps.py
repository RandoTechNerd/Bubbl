"""About two hundred of the most used Windows apps, so "open Word" means the app without anyone having to explain.

Each line is  Name | other things people call it | how to start it.  The last part is a program name or address Windows
already knows how to launch ("winword", "ms-settings:"); when it is empty, the app is found by its name in the Start menu.
Nothing here is installed or downloaded: an app that is not on the PC simply is not found, and Bubbl says so.
"""
import difflib
import os
import re

_TABLE = """
Word|microsoft word,ms word,word document|winword
Excel|microsoft excel,ms excel,spreadsheet|excel
PowerPoint|power point,microsoft powerpoint,slides app|powerpnt
Outlook|microsoft outlook,outlook mail|outlook
OneNote|one note|onenote
Access|microsoft access|msaccess
Publisher|microsoft publisher|mspub
Teams|microsoft teams,ms teams|msteams:
OneDrive|one drive|
Microsoft 365|office,microsoft office,office 365|
Notepad|note pad,text editor|notepad
WordPad|word pad|wordpad
Paint|ms paint,microsoft paint,mspaint|mspaint
Paint 3D|paint three d|ms-paint:
Calculator|calc|calc
Snipping Tool|snip,snipping,screen snip|snippingtool
File Explorer|explorer,files,my files,windows explorer,my computer,this pc|explorer
Settings|windows settings,pc settings,system settings|ms-settings:
Control Panel|control|control
Task Manager|task mgr|taskmgr
Command Prompt|cmd,command line,dos prompt|cmd
PowerShell|power shell|powershell
Terminal|windows terminal|wt
Microsoft Store|store,app store,windows store|ms-windows-store:
Photos|photo viewer,pictures app|ms-photos:
Camera|webcam|microsoft.windows.camera:
Clock|alarms,alarms and clock,timer app|ms-clock:
Calendar|windows calendar|outlookcal:
Mail|windows mail|outlookmail:
Maps|windows maps|bingmaps:
Weather|weather app|bingweather:
Sticky Notes|stickies,sticky|
Voice Recorder|sound recorder,recorder|
Media Player|windows media player,video player|mswindowsmusic:
Movies and TV|films and tv,movies|mswindowsvideo:
Xbox|xbox app,game bar|xbox:
Solitaire|microsoft solitaire|
Magnifier|screen magnifier|magnify
Narrator|screen reader|narrator
On-Screen Keyboard|onscreen keyboard,screen keyboard|osk
Character Map|charmap|charmap
Registry Editor|regedit|regedit
Device Manager|devices|devmgmt.msc
Disk Cleanup|cleanup|cleanmgr
Event Viewer|events|eventvwr
Remote Desktop|rdp,remote desktop connection|mstsc
Quick Assist|quick help|
Phone Link|your phone,phone app|ms-phone:
Copilot|microsoft copilot,windows copilot|ms-copilot:
Edge|microsoft edge,ms edge|msedge
Chrome|google chrome|chrome
Firefox|mozilla firefox,mozilla|firefox
Brave|brave browser|brave
Opera|opera browser|opera
Vivaldi||vivaldi
Tor Browser|tor|
Arc|arc browser|
Claude|claude app,claude desktop|
ChatGPT|chat gpt,open ai|
Gemini|google gemini|
Perplexity||
Slack||slack:
Discord||discord:
Zoom|zoom meetings|zoommtg:
Skype||skype:
WhatsApp|whats app|whatsapp:
Telegram||tg:
Signal||
Messenger|facebook messenger|
Webex|cisco webex|
Google Meet|meet|https://meet.google.com
Thunderbird|mozilla thunderbird|thunderbird
Gmail|google mail|https://mail.google.com
Google Docs|docs|https://docs.google.com
Google Sheets|sheets|https://sheets.google.com
Google Slides||https://slides.google.com
Google Drive|drive|https://drive.google.com
Google Calendar||https://calendar.google.com
Google Keep|keep|https://keep.google.com
Dropbox||
Box|box drive|
iCloud|icloud drive|
Notion||notion:
Obsidian||obsidian:
Evernote||evernote:
Todoist||
Trello||https://trello.com
Asana||https://app.asana.com
Jira||
ClickUp|click up|
Monday|monday.com|https://monday.com
Miro||
Figma||figma:
Canva||https://www.canva.com
Photoshop|adobe photoshop|photoshop
Illustrator|adobe illustrator|illustrator
InDesign|adobe indesign,in design|indesign
Lightroom|adobe lightroom|lightroom
Premiere Pro|premiere,adobe premiere|
After Effects|adobe after effects|afterfx
Acrobat|adobe acrobat,acrobat reader,adobe reader,pdf reader|acrobat
Creative Cloud|adobe creative cloud|
GIMP|gnu image|
Inkscape||inkscape
Krita||krita
Paint.NET|paint dot net,paint net|
Affinity Photo||
Affinity Designer||
Blender||blender
BREPcode|brep code,prep code,brepcode app,brep coat|
DaVinci Resolve|davinci,resolve|
CapCut|cap cut|
Clipchamp|clip champ|
OBS Studio|obs|
Audacity||audacity
VLC|vlc media player,vlc player|vlc
Spotify||spotify:
iTunes|apple music,itunes|itunes
Apple Music||
Amazon Music||
YouTube Music|youtube music|https://music.youtube.com
YouTube||https://www.youtube.com
Netflix||netflix:
Prime Video|amazon prime,prime|
Disney Plus|disney|
Hulu||
Twitch||
Kindle|kindle reader|
Audible||
Steam||steam:
Epic Games|epic,epic games launcher|com.epicgames.launcher:
Battle.net|battlenet,blizzard|
GOG Galaxy|gog|
EA App|ea,origin|
Ubisoft Connect|ubisoft,uplay|
Minecraft|minecraft launcher|minecraft:
Roblox||roblox:
Visual Studio Code|vs code,vscode,code editor|code
Visual Studio|vs|devenv
Cursor|cursor editor|cursor
Sublime Text|sublime|subl
Notepad++|notepad plus plus,notepad plus|notepad++
PyCharm|py charm|
IntelliJ IDEA|intellij,idea|
WebStorm|web storm|
Android Studio||
Eclipse||
Git Bash|git|
GitHub Desktop|github|
Docker Desktop|docker|
Postman||
PuTTY|putty|putty
WinSCP|win scp|winscp
FileZilla|file zilla|filezilla
VirtualBox|virtual box|
VMware|vmware workstation|
WSL|ubuntu,linux|wsl
Python|idle,python idle|
Jupyter|jupyter notebook|
RStudio|r studio|
MATLAB|mat lab|matlab
Anaconda|anaconda navigator|
Tableau||
Power BI|powerbi,power b i|pbidesktop
SQL Server Management Studio|ssms|ssms
DBeaver|d beaver|
7-Zip|7 zip,seven zip|7zfm
WinRAR|win rar|winrar
WinZip|win zip|
Everything|everything search|
PowerToys|power toys|
AutoHotkey|auto hotkey|
ShareX|share x|
Greenshot|green shot|
Lightshot|light shot|
TeamViewer|team viewer|
AnyDesk|any desk|
Chrome Remote Desktop||https://remotedesktop.google.com
1Password|one password|
Bitwarden|bit warden|
LastPass|last pass|
KeePass|kee pass|
NordVPN|nord,nord vpn|
ExpressVPN|express vpn|
ProtonVPN|proton vpn|
Malwarebytes|malware bytes|
Windows Security|defender,windows defender,antivirus|windowsdefender:
CCleaner|c cleaner|
qBittorrent|q bittorrent,torrent|
Zotero||
Mendeley||
Grammarly||
LibreOffice|libre office|soffice
LibreOffice Writer|writer|swriter
LibreOffice Calc|libre calc|scalc
LibreOffice Impress|impress|simpress
OpenOffice|open office|
Foxit Reader|foxit|
SumatraPDF|sumatra|sumatrapdf
Calibre||calibre
AutoCAD|auto cad|acad
Fusion 360|fusion,autodesk fusion|
SolidWorks|solid works|
SketchUp|sketch up|
FreeCAD|free cad|
OpenSCAD|open scad|openscad
Bambu Studio|bambu,bamboo studio|
OrcaSlicer|orca,orca slicer|
PrusaSlicer|prusa,prusa slicer|
Cura|ultimaker cura|
Meshmixer|mesh mixer|
Arduino IDE|arduino|
KiCad|ki cad|
Unity|unity hub|
Unreal Engine|unreal|
Godot||
QuickBooks|quick books|
TurboTax|turbo tax|
Quicken||
Zoom Workplace||zoommtg:
GoTo Meeting|go to meeting|
Loom||
Snagit|snag it|
Camtasia||
HandBrake|hand brake|
MusicBee|music bee|
foobar2000|foobar|
Plex||
Kodi||
Logitech G HUB|g hub,logitech|
Razer Synapse|razer|
NVIDIA App|geforce experience,nvidia|
AMD Software|radeon,amd|
Intel Graphics Command Center|intel graphics|
Dell SupportAssist|support assist,dell|
HP Smart|hp printer|
Epson Scan|epson|
Windows Update|updates,check for updates|ms-settings:windowsupdate
Bluetooth Settings|bluetooth|ms-settings:bluetooth
Wi-Fi Settings|wifi settings,network settings|ms-settings:network-wifi
Display Settings|display,screen settings|ms-settings:display
Sound Settings|sound,audio settings|ms-settings:sound
Printers|printers and scanners,printer settings|ms-settings:printers
"""

APPS = []
for _line in _TABLE.strip().splitlines():
    _name, _other, _start = (_line.split("|") + ["", ""])[:3]
    APPS.append((_name.strip(), [a.strip() for a in _other.split(",") if a.strip()], _start.strip()))
_BY = {}
for _name, _other, _start in APPS:
    for _key in [_name] + _other:
        _BY.setdefault(_key.lower(), (_name, _start))


def _bones(word):
    w = "".join(ch for ch in word.lower() if ch.isalnum())
    for a, b in (("ph", "f"), ("ck", "k"), ("qu", "k"), ("q", "k"), ("c", "k"), ("z", "s"), ("x", "ks")):
        w = w.replace(a, b)
    return re.sub(r"[aeiouyh]", "", w)


LEARNED = {}          # spoken name -> the name that worked, learned from "I couldn't find X" then a quick retry (settings: learned_names)


def find(spoken):
    """(name, how to start it) for an app someone named, allowing for how the recogniser may have spelt it. None if unknown."""
    said = " ".join("".join(ch if ch.isalnum() or ch in "+." else " " for ch in spoken.lower()).split())
    said = re.sub(r"^(?:the |my |a |an )|(?: app| application| program)$", "", said).strip()
    if not said:
        return None
    if said in _BY:
        return _BY[said]
    if said in LEARNED and LEARNED[said] != said:
        return find(LEARNED[said])          # a name this person used once, then said differently and it worked
    best, top = None, 0.0
    for key, hit in _BY.items():
        score = difflib.SequenceMatcher(None, said, key).ratio()
        if len(key) >= 4 and len(said) >= 4 and _bones(said) == _bones(key):
            score = max(score, 0.93)                  # "exel", "power point", "crome"
        if score > top:
            best, top = hit, score
    return best if top >= 0.86 else None


def start(target):
    """Launch something Windows knows by name or address. True if Windows accepted it."""
    try:
        os.startfile(target)
        return True
    except OSError:
        return False
