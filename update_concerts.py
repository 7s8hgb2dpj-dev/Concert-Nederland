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

    try:
        articles = google_news_search(artist)
        control_status = "Gelukt"
    except Exception as error:
        articles = []
        control_status = "Niet gelukt: " + str(error)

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