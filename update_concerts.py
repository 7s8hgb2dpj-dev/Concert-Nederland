import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ARTISTS = {
    "S3RL": "https://s3rl.link/",
    "Icon for Hire": "https://iconforhire.net/",
    "Lindsey Stirling": "https://www.lindseystirling.com/",
    "Lily Allen": "https://www.lilyallenmusic.com/",
    "Shakira": "https://www.shakira.com/",
    "Ado": "https://www.universal-music.co.jp/ado/",
    "Stratovarius": "https://www.stratovarius.com/",
}
OFFICIAL_EVENT_PAGES = {
    "Ado": "https://www.universal-music.co.jp/ado/news/cat/live/",
    "Icon for Hire": "https://iconforhire.net/",
    "Stratovarius": "https://www.stratovarius.com/tour/",
}
SONGKICK_PAGES = {
    "Icon for Hire": "https://www.songkick.com/artists/3689176-icon-for-hire",
}
CONFIRMED_EVENTS = {
    "Stratovarius": [
        {
            "date": "2027-05-14",
            "venue": "013 Poppodium",
            "city": "Tilburg",
            "title": "Stratovarius + Fabio Lione's Dawn of Victory",
            "url": "https://www.013.nl/programma/163906/stratovarius-fabio-liones-dawn-of-victory",
            "source": "Officiële website 013"
        }
    ]
}

def official_event_search(artist):
    page_url = OFFICIAL_EVENT_PAGES.get(artist)

    if not page_url:
        return []

    from html.parser import HTMLParser

    class LinkParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []
            self.href = None
            self.text = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.href = dict(attrs).get("href")
                self.text = []

        def handle_data(self, data):
            if self.href:
                self.text.append(data)

        def handle_endtag(self, tag):
            if tag == "a" and self.href:
                title = " ".join(self.text).strip()
                if self.href and urllib.parse.urlparse(urllib.parse.urljoin(page_url, self.href)).netloc == urllib.parse.urlparse(page_url).netloc and urllib.parse.urljoin(page_url, self.href).rstrip("/") != page_url.rstrip("/"):
                    self.links.append({
                        "title": title,
                        "url": urllib.parse.urljoin(page_url, self.href)
                    })
                self.href = None
                self.text = []

    request = urllib.request.Request(
        page_url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = LinkParser()
    parser.feed(html)

    return parser.links[:10]
def songkick_search(artist):
    page_url = SONGKICK_PAGES.get(artist)

    if not page_url:
        return []

    request = urllib.request.Request(
        page_url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        html = response.read().decode("utf-8", errors="replace")

    return [{
        "source": "Songkick",
        "url": page_url,
        "page_loaded": True,
        "mentions_artist": artist.lower() in html.lower()
    }]
def google_news_search(artist):
    locations = (
        "Netherlands OR Nederland OR Amsterdam OR Rotterdam "
        "OR Utrecht OR Tilburg OR Eindhoven OR Groningen "
        "OR Den Haag OR Maastricht OR Nijmegen"
    )

    query = (
        f'"{artist}" ({locations}) '
        f'(concert OR tour OR live) '
        'after:2025-12-31 before:2028-01-01'
    )

    url = (
        "https://news.google.com/rss/search?q="
        + urllib.parse.quote(query)
        + "&hl=nl&gl=NL&ceid=NL:nl"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    results = []

    for item in root.findall(".//item"):
        results.append({
            "title": item.findtext("title", ""),
            "link": item.findtext("link", ""),
            "date": item.findtext("pubDate", "")
        })

    return results[:10]


results = []

for artist, official_url in ARTISTS.items():
    confirmed_events = CONFIRMED_EVENTS.get(artist, [])
    articles = []
    official_results = []
    songkick_results = []
    errors = []

    if artist != "Ado":
        try:
            articles = google_news_search(artist)
        except Exception as error:
            errors.append("Google News: " + str(error))
    else:
        print("Google News overgeslagen voor Ado")
    try:
        official_results = official_event_search(artist)
    except Exception as error:
        errors.append("Officiële website: " + str(error))

    try:
        songkick_results = songkick_search(artist)
    except Exception as error:
        errors.append("Songkick: " + str(error))

    control_status = "Gelukt" if not errors else "Niet gelukt: " + " | ".join(errors)

    if confirmed_events:
        status = "Bevestigd"
    else:
        status = "Nog niet bevestigd"

    results.append({
        "name": artist,
        "status": status,
        "official": official_url,
        "events": confirmed_events,
        "google_results": articles,
        "official_results": official_results,
        "songkick_results": songkick_results,
        "control": control_status
    })

    print(artist + ": " + status)


output = {
    "updated": datetime.now(timezone.utc).isoformat(),
    "artists": results
}

with open("concerts.json", "w", encoding="utf-8") as file:
    json.dump(output, file, ensure_ascii=False, indent=2)

print("Concertgegevens opgeslagen.")