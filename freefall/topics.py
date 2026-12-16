"""What a request is about, as one of a hundred everyday topics, so the bubble can show a matching icon.

Each topic is (name, icon file in icons/, words that give it away). The first topic whose words appear in what was
said, or in the title of the window it is about, wins, so the more specific topics come first.
Icons are Material Symbols (rounded, filled) by Google, used under the Apache License 2.0: see icons/LICENSE.txt.
"""
import os
import re

TOPICS = [
    ("Send", "send", "send|sent|reply|respond|forward"),
    ("Email", "mail", "email|e-mail|mail|inbox|gmail|outlook|compose|draft"),
    ("Chat", "chat", "chat|message|text|slack|teams|discord|whatsapp|claude|dm"),
    ("Call", "call", "call|phone|dial|ring"),
    ("Video call", "videocam", "video call|meeting|zoom|webcam|facetime"),
    ("People", "group", "contacts|people|team|everyone"),
    ("Person", "person", "profile|account|user|sign up"),
    ("Music", "music_note", "music|song|playlist|spotify|album|track"),
    ("Podcast", "podcasts", "podcast|episode"),
    ("Movie", "movie", "movie|film|netflix|trailer"),
    ("TV", "tv", "tv|television|show|stream|youtube"),
    ("Play", "play_arrow", "play|resume"),
    ("Pause", "pause", "pause|hold on"),
    ("Next", "skip_next", "next|skip"),
    ("Volume", "volume_up", "volume|louder|sound up"),
    ("Mute", "volume_off", "mute|quiet|silence"),
    ("Microphone", "mic", "microphone|mic|record audio|dictat"),
    ("Camera", "photo_camera", "camera|take a photo|take a picture"),
    ("Photos", "image", "photo|picture|image|gallery"),
    ("Screenshot", "screenshot_monitor", "screenshot|screen shot|screen capture"),
    ("Draw", "brush", "draw|paint|sketch"),
    ("Design", "palette", "design|colour|color|theme|palette"),
    ("Crop", "crop", "crop|resize|trim"),
    ("3D model", "view_in_ar", "3d|model|brepcode|cad|stl|mesh|blender"),
    ("Make", "precision_manufacturing", "3d print|printer bed|slice|slicer|bambu|filament|a1 mini"),
    ("Print", "print", "print|printer"),
    ("PDF", "picture_as_pdf", "pdf"),
    ("Spreadsheet", "table_chart", "spreadsheet|excel|sheet|table|csv"),
    ("Slides", "slideshow", "slide|presentation|powerpoint|deck|instapresentation"),
    ("Document", "description", "document|doc|word|page|article|essay|report"),
    ("Notes", "sticky_note_2", "note|notepad|memo|jot"),
    ("Book", "menu_book", "book|read|chapter|kindle"),
    ("News", "newspaper", "news|headline"),
    ("Translate", "translate", "translate|translation|in spanish|in french"),
    ("Spelling", "spellcheck", "spell|grammar|typo|proofread"),
    ("Text", "text_fields", "font|bold|italic|heading|type|write"),
    ("List", "checklist", "list|checklist|to do|todo"),
    ("Task", "task_alt", "task|ticket|issue"),
    ("Reminder", "notifications", "remind|reminder|notification|alert"),
    ("Calendar", "calendar_month", "calendar|schedule|appointment|event|tomorrow|next week"),
    ("Alarm", "alarm", "alarm|wake me"),
    ("Timer", "timer", "timer|countdown|stopwatch"),
    ("Clock", "schedule", "time|clock|what time"),
    ("Calculator", "calculate", "calculat|plus|minus|times|divided|percent|math"),
    ("Chart", "bar_chart", "chart|graph|plot|dashboard|stats"),
    ("Money", "payments", "pay|payment|invoice|bill|price|cost|budget"),
    ("Card", "credit_card", "credit card|debit|card number|checkout"),
    ("Bank", "account_balance", "bank|balance|statement|transfer"),
    ("Shopping", "shopping_cart", "shop|cart|buy|order|amazon"),
    ("Delivery", "local_shipping", "deliver|shipping|package|tracking"),
    ("Maps", "map", "map|directions|route|navigate"),
    ("Location", "location_on", "location|where am i|address|nearby"),
    ("Travel", "flight", "flight|travel|trip|hotel|airport"),
    ("Car", "directions_car", "car|drive|traffic|uber"),
    ("Food", "restaurant", "food|restaurant|recipe|dinner|lunch"),
    ("Weather", "partly_cloudy_day", "weather|forecast|temperature|rain"),
    ("Health", "monitor_heart", "health|doctor|heart rate|medic"),
    ("Fitness", "fitness_center", "workout|gym|exercise|fitness"),
    ("School", "school", "school|class|course|study|homework|exam"),
    ("Work", "work", "work|job|office|resume"),
    ("Game", "sports_esports", "game|play a game|steam|xbox"),
    ("Code", "code", "code|function|script|python|javascript|github|repo|commit"),
    ("Terminal", "terminal", "terminal|command line|powershell|shell|console"),
    ("Bug", "bug_report", "bug|error|crash|debug"),
    ("AI", "smart_toy", "ai|model|assistant|bot|think about"),
    ("Download", "download", "download"),
    ("Upload", "upload", "upload"),
    ("Cloud", "cloud", "cloud|drive|dropbox|onedrive|backup"),
    ("Sync", "sync", "sync|synchron"),
    ("Refresh", "refresh", "refresh|reload"),
    ("Save", "save", "save"),
    ("Delete", "delete", "delete|remove|trash|erase"),
    ("Archive", "archive", "archive|zip|compress"),
    ("Copy", "content_copy", "copy|duplicate"),
    ("Paste", "content_paste", "paste"),
    ("Undo", "undo", "undo|go back"),
    ("Edit", "edit", "edit|change|rename|fix"),
    ("Share", "share", "share"),
    ("Link", "link", "link|url"),
    ("Bookmark", "bookmark", "bookmark|favourite|favorite"),
    ("History", "history", "history|recent|earlier"),
    ("Filter", "filter_alt", "filter|sort|only show"),
    ("Search", "search", "search|find|look up|look for|google|where is"),
    ("Web", "language", "website|web|browser|chrome|edge|firefox|site|online"),
    ("Window", "web_asset", "window|minimi|maximi|restore"),
    ("Full screen", "fullscreen", "full screen|fullscreen"),
    ("Zoom", "zoom_in", "zoom|magnif|bigger|smaller"),
    ("Screen", "desktop_windows", "monitor|display|screen|desktop"),
    ("Cast", "cast", "cast|project|second screen"),
    ("Keyboard", "keyboard", "keyboard|key|shortcut|press"),
    ("Wi-Fi", "wifi", "wifi|wi-fi|internet|network"),
    ("Bluetooth", "bluetooth", "bluetooth|pair|headphones"),
    ("Battery", "battery_full", "battery|charge|power saver"),
    ("Brightness", "light_mode", "bright|dim|light mode"),
    ("Dark mode", "dark_mode", "dark mode|night"),
    ("Lock", "lock", "lock|password|secure|sign in|log in"),
    ("Power", "power_settings_new", "shut down|shutdown|restart|sleep|power off|log out"),
    ("Files", "folder", "file|folder|explorer|directory|open"),
    ("Help", "help", "help|how do i|faq|what can you"),
    ("Settings", "settings", "setting|preference|option|config"),
]
assert len({name for name, _, _ in TOPICS}) == len(TOPICS)
_RX = [(name, icon, re.compile(r"\b(?:" + words + r")", re.I)) for name, icon, words in TOPICS]
ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")


def topic_for(*texts):
    """(topic name, path to its icon) for the first topic any of the texts is about, or None."""
    for text in texts:
        for name, icon, rx in _RX:
            if text and rx.search(text):
                path = os.path.join(ICONS, icon + ".svg")
                return (name, path) if os.path.exists(path) else None
    return None
