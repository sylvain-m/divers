#!/usr/bin/env python3
"""Génère une page HTML listant les nouvelles features du GeoJSON, par jour,
en comparant les versions successives du fichier dans l'historique Git."""

import subprocess
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

GEOJSON_PATH = "osm/inaturalist/osm_inat.geojson"
OUTPUT_PATH = "osm/inaturalist/osm_inat_nouveautes.html"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def history() -> list[dict]:
    """Liste des commits touchant le GeoJSON, du plus ancien au plus récent."""
    lines = git(
        "log", "--format=%H|%cI", "--follow", "--", GEOJSON_PATH
    ).strip().splitlines()
    commits = [
        {"sha": sha, "date": datetime.fromisoformat(date)}
        for sha, date in (l.split("|", 1) for l in lines if l)
    ]
    commits.reverse()  # du plus ancien au plus récent
    return commits


def load_version(sha: str) -> set[str]:
    """osm_id présents dans la version du fichier au commit donné.
    Retourne un set vide si le fichier n'existait pas encore."""
    out = subprocess.run(
        ["git", "show", f"{sha}:{GEOJSON_PATH}"],
        capture_output=True, text=True, check=False,
    ).stdout
    if not out:
        return set()
    import json
    return {
        f["properties"]["osm_id"]
        for f in json.loads(out)["features"]
        if f.get("properties", {}).get("osm_id") is not None
    }


def build_html() -> str:
    commits = history()
    days: OrderedDict[str, list] = OrderedDict()
    prev_ids: set[str] = set()

    for c in commits:
        current = load_version(c["sha"])
        day = c["date"].astimezone(timezone.utc).strftime("%d/%m/%Y")
        new_ids = current - prev_ids
        if new_ids:
            days.setdefault(day, []).extend(sorted(new_ids))
        prev_ids |= current  # cumul : une feature déjà vue ne compte plus

    # Reconstruction des liens : on relit la version courante pour avoir osm_url / obs_url
    import json
    current_data = json.loads(git("show", f"HEAD:{GEOJSON_PATH}"))
    props = {
        f["properties"]["osm_id"]: f["properties"]
        for f in current_data["features"]
    }

    rows = []
    for day, ids in days.items():
        osm_links = []
        inat_ids = []
        for osm_id in sorted(ids):
            p = props.get(osm_id, {})
            url = p.get("osm_url", "")
            label = f"node/{osm_id}" if p.get("osm_element") == "node" else str(osm_id)
            osm_links.append(f'<a href="{url}">{label}</a>' if url else str(osm_id))
            inat_ids.append(osm_id)  # obs_url couvre tous les ids d'une feature
        rows.append(f"""
        <section>
          <h2>{day} <span class="count">({len(ids)} nouvelle(s) entité(s))</span></h2>
          <table>
            <tr><th>Nœuds OpenStreetMap</th><th>Observations iNaturalist</th></tr>
            <tr>
              <td>{"<br>".join(osm_links)}</td>
              <td><a href="https://www.inaturalist.org/observations?verifiable=any&id={','.join(inat_ids)}">Voir sur iNaturalist</a></td>
            </tr>
          </table>
        </section>""")

    return f"""<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><title>Nouvelles entités OSM × iNaturalist</title>
<style>
body {{ font-family: sans-serif; max-width: 900px; margin: 2em auto; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: left; vertical-align: top; }}
.count {{ color: #666; font-size: 0.8em; font-weight: normal; }}
</style></head>
<body>
<h1>Nouvelles entités OSM × iNaturalist, par jour</h1>
{"".join(rows)}
</body></html>"""


if __name__ == "__main__":
    Path(OUTPUT_PATH).write_text(build_html(), encoding="utf-8")
    print(f"OK -> {OUTPUT_PATH}")
