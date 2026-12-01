import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API_KEY = os.environ.get("TICKETMASTER_API_KEY")

ARTISTS = [
    "S3RL",
    "Icon for Hire",
    "Lindsey Stirling",
    "Lily Allen",
    "Shakira",
    "Ado",
    "Stratovarius",
]

OFFICIAL_SITES = {
    "S3RL": "https://s3rl.link/",
    "Icon for Hire": "https://iconforhire.com/",
    "Lindsey Stirling": "https://www.lindseystirling.com/",
    "Lily Allen": "https://www.lilyallenmusic.com/",
    "Shakira": "https://www.shakira.com/",
    "Ado": "https://www.ado-official.com/",
    "Stratovarius": "https://www.stratovarius.com/",
}

def get_events(artist):
    if not API_KEY:
        raise RuntimeError("TICKETMASTER_API_KEY ontbreekt")

    params = {
        "apikey": API_KEY,
        "keyword": artist,
        "countryCode": "NL",
        "startDateTime": "20261201T000000Z",
        "endDateTime": "20271231T235959Z",
        "size": 100,
        "sort": "date,asc",
    }

    url = (
        "https://app.ticketmaster.com/discovery/v2/events.json?"
        + urllib.parse.urlencode(params)
    )

    request = urllib.request.Request(
        url, headers={"User-Agent": "ConcertNederland/1.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    events = data.get("_embedded", {}).get("events", [])
    results = []

    for event in events:
        venues = event.get("_embedded", {}).get("venues", [])
        venue = venues[0] if venues else {}
        city = venue.get("city", {}).get("name", "")
        date = event.get("dates", {}).get("start", {}).get("localDate", "")

        results.append({
            "date": date,
            "venue": venue.get("name", ""),
            "city": city,
            "name": event.get("name", ""),
            "url": event.get("url", OFFICIAL_SITES[artist]),
        })

    return results

output = {
    "updated": datetime.now(timezone.utc).isoformat(),
    "artists": [],
}

for artist in ARTISTS:
    try:
        events = get_events(artist)
        output["artists"].append({
            "name": artist,
            "found": bool(events),
            "events": events,
            "official": OFFICIAL_SITES[artist],
        })
        print(f"{artist}: {len(events)} evenement(en)")
    except Exception as error:
        print(f"Fout bij {artist}: {error}")
        output["artists"].append({
            "name": artist,
            "found": False,
            "events": [],
            "official": OFFICIAL_SITES[artist],
            "error": str(error),
        })

with open("concerts.json", "w", encoding="utf-8") as file:
    json.dump(output, file, ensure_ascii=False, indent=2)