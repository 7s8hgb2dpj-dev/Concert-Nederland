import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ARTISTS = {
    "S3RL": "https://s3rl.link/",
    "Icon for Hire": "https://iconforhire.com/",
    "Lindsey Stirling": "https://www.lindseystirling.com/",
    "Lily Allen": "https://www.lilyallenmusic.com/",
    "Shakira": "https://www.shakira.com/",
    "Ado": "https://www.ado-official.com/",
    "Stratovarius": "https://www.stratovarius.com/",
}

def google_news_search(artist):
    query = f'"{artist}" (Netherlands OR Nederland OR Amsterdam OR Rotterdam OR Utrecht OR Tilburg) (concert OR tour) after:2025-12-31 before:2028-01-01'
    url = (
        "https://news.google.com/rss/search?q="
        + urllib.parse.quote(query)
        + "&hl=en-US&gl=US&ceid=US:en"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    results = []

    for item in root.findall(".//item")[:5]:
        results.append({
            "title": item.findtext("title", ""),
            "link": item.findtext("link", ""),
            "date": item.findtext("pubDate", "")
        })

    return results

results = []

for artist, official_url in ARTISTS.items():
    try:
        articles = google_news_search(artist)

        if articles:
            status = "Mogelijke match - controle nodig"
        else:
            status = "Geen Google Nieuws-resultaten gevonden"

        results.append({
            "name": artist,
            "status": status,
            "official": official_url,
            "google_results": articles
        })

        print(artist + ": " + status)

    except Exception as error:
        results.append({
            "name": artist,
            "status": "Controle niet gelukt",
            "official": official_url,
            "error": str(error),
            "google_results": []
        })

output = {
    "updated": datetime.now(timezone.utc).isoformat(),
    "artists": results
}

with open("concerts.json", "w", encoding="utf-8") as file:
    json.dump(output, file, ensure_ascii=False, indent=2)