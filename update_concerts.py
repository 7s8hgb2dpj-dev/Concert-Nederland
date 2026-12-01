import json
import re
import urllib.request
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

DUTCH_PLACES = [
    "netherlands", "nederland", "tilburg", "amsterdam",
    "rotterdam", "utrecht", "eindhoven", "den haag",
    "the hague", "groningen", "nijmegen", "013",
    "ziggo dome", "afas live", "gelredome"
]

def check_site(name, url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 ConcertNederland"}
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            html = response.read().decode("utf-8", errors="ignore")

        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).lower()

        places_found = [
            place for place in DUTCH_PLACES
            if place in text
        ]

        if places_found:
            status = "Mogelijke aankondiging - controle nodig"
        else:
            status = "Geen Nederlandse aankondiging gevonden"

        return {
            "name": name,
            "status": status,
            "places_found": places_found,
            "official": url
        }

    except Exception as error:
        return {
            "name": name,
            "status": "Controle mislukt",
            "error": str(error),
            "official": url
        }

results = []

for artist, url in ARTISTS.items():
    result = check_site(artist, url)
    results.append(result)
    print(artist + ": " + result["status"])

output = {
    "updated": datetime.now(timezone.utc).isoformat(),
    "artists": results
}

with open("concerts.json", "w", encoding="utf-8") as file:
    json.dump(output, file, ensure_ascii=False, indent=2)