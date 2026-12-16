"""Render README screenshots from the real app with a made-up demo library.

Nothing here talks to the internet. A small in-process stand-in for TMDb
serves an invented catalogue (titles, people and Pillow-drawn posters), the
app's own services fill a throwaway library from it, and each page of the real
QML window is captured offscreen.

    python scripts/demo_screenshots.py --out docs/screenshots

Needs the dev dependencies and Pillow (``pip install pillow``).
"""

from __future__ import annotations

import argparse
import colorsys
import hashlib
import io
import json
import os
import random
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

TODAY = date.today()
WIDTH, HEIGHT = 1280, 800

# --------------------------------------------------------------------------
# Invented catalogue. Every title, person and picture here is made up.
# --------------------------------------------------------------------------

GENRES = {
    28: "Aksiyon", 12: "Macera", 16: "Animasyon", 35: "Komedi", 80: "Suç",
    18: "Dram", 10751: "Aile", 14: "Fantastik", 9648: "Gizem",
    10749: "Romantik", 878: "Bilim Kurgu", 53: "Gerilim", 27: "Korku",
    10759: "Aksiyon & Macera", 10765: "Bilim Kurgu & Fantazi",
}


@dataclass
class Film:
    id: int
    title: str
    released: str
    genres: list[int]
    runtime: int
    vote: float
    motif: str
    hue: float
    overview: str
    director: int
    cast: list[int]
    collection: int | None = None


@dataclass
class Show:
    id: int
    name: str
    first_air: str
    genres: list[int]
    seasons: list[int]
    runtime: int
    vote: float
    motif: str
    hue: float
    overview: str
    creator: int
    cast: list[int]
    status: str = "Returning Series"
    # (season, first episode date) for a season that is airing now.
    airing: tuple[int, str] | None = None
    # A season announced but not started: (season, episodes, first date).
    next_season: tuple[int, int, str] | None = None


@dataclass
class Person:
    id: int
    name: str
    department: str
    hue: float
    films: list[int] = field(default_factory=list)


def _day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


PEOPLE = {
    6001: Person(6001, "Deniz Arslan", "Directing", 0.58),
    6002: Person(6002, "Ece Yalın", "Acting", 0.95),
    6003: Person(6003, "Mert Kaya", "Acting", 0.08),
    6004: Person(6004, "Selin Ateş", "Acting", 0.75),
    6005: Person(6005, "Kaan Demir", "Acting", 0.33),
    6006: Person(6006, "Lale Çınar", "Directing", 0.12),
    6007: Person(6007, "Bora Öz", "Acting", 0.5),
    6008: Person(6008, "Nil Sarp", "Acting", 0.85),
    6009: Person(6009, "Arda Gün", "Directing", 0.66),
    6010: Person(6010, "Yasemin Ekin", "Acting", 0.2),
}

FILMS = [
    Film(9001, "Kuzey Işığı", "2024-02-09", [18], 118, 7.9, "aurora", 0.52,
         "Kuzeyde bir gözlemevinde kışı geçiren iki kardeş, gökyüzündeki "
         "ışıkla birlikte eski bir sırrın peşine düşer.", 6001, [6002, 6003, 6005]),
    Film(9002, "Son Vapur", "2023-10-20", [18, 10749], 104, 7.4, "sea", 0.6,
         "Gecenin son vapurunda karşılaşan iki yabancının bir İstanbul gecesi.",
         6006, [6002, 6007, 6008]),
    Film(9003, "Demir Yıldız", "2023-06-16", [878, 28], 132, 7.6, "planet", 0.7,
         "Terk edilmiş bir uzay istasyonunda uyanan mürettebat, dünyaya "
         "dönmenin tek yolunu arar.", 6009, [6003, 6004, 6005], 7001),
    Film(9004, "Demir Yıldız: Yörünge", "2025-07-04", [878, 28], 141, 7.8,
         "orbit", 0.73, "İstasyondan kurtulanlar, yörüngedeki gizemli sinyalin "
         "kaynağına doğru yola çıkar.", 6009, [6003, 6004, 6010], 7001),
    Film(9017, "Demir Yıldız: Uyanış", _day(150), [878, 28], 0, 0.0, "planet",
         0.78, "Serinin final filmi.", 6009, [6003, 6004], 7001),
    Film(9005, "Gece Treni", "2022-11-04", [53, 80], 99, 7.1, "rails", 0.02,
         "Ankara'dan kalkan gece treninde kaybolan bir çanta, yolcuları "
         "birbirine düşürür.", 6001, [6007, 6008, 6010]),
    Film(9006, "Bozkırda Bir Ev", "2021-03-12", [18], 112, 8.1, "steppe", 0.1,
         "Kasabaya dönen bir mimar, çocukluğunun evini yeniden kurmaya karar verir.",
         6006, [6005, 6002]),
    Film(9007, "Mavi Saat", "2024-09-27", [9648, 53], 107, 7.3, "moon", 0.62,
         "Gün batımından sonraki o kısa mavi saatte çekilen bir fotoğraf, bir "
         "kayıp vakasını yeniden açar.", 6001, [6004, 6008]),
    Film(9008, "Kayıp Harita", "2023-04-07", [12, 10751], 96, 7.0, "mountains",
         0.3, "Dedelerinin bıraktığı haritayı bulan üç çocuk, yaz tatilini bir "
         "hazine avına çevirir.", 6009, [6010, 6007], 7002),
    Film(9009, "Sessiz Liman", "2020-01-17", [80, 18], 121, 7.7, "harbor", 0.55,
         "Küçük bir balıkçı kasabasında herkesin bildiği ama kimsenin "
         "konuşmadığı bir suç.", 6006, [6003, 6005]),
    Film(9010, "Rüzgârın Kızı", "2025-02-14", [14, 12], 124, 7.5, "wind", 0.88,
         "Rüzgârla konuşabilen bir kız, köyünü kuraklıktan kurtarmak için "
         "dağlara yürür.", 6001, [6002, 6010]),
    Film(9011, "Kırık Pusula", "2019-08-30", [12, 28], 109, 6.8, "compass",
         0.15, "Batık bir geminin izini süren dalgıçlar fırtınaya yakalanır.",
         6009, [6007, 6003], 7002),
    Film(9012, "Çatıdaki Kedi", "2024-12-06", [16, 35, 10751], 88, 7.2, "cat",
         0.11, "Şehrin çatılarında yaşayan meraklı bir kedinin komik maceraları.",
         6006, [6008, 6005]),
    Film(9013, "Ayna Labirenti", "2026-04-03", [53, 9648], 115, 7.0, "mirror",
         0.8, "Eski bir lunaparkın ayna labirentine giren gazeteci çıkış yolunu "
         "bulamaz.", 6001, [6002, 6004]),
    Film(9014, "Son Perde", "2022-05-20", [18], 128, 8.0, "curtain", 0.98,
         "Emekliliğinden önceki son oyununa hazırlanan bir tiyatro oyuncusu.",
         6006, [6005, 6008]),
    Film(9015, "Uzak Kıyılar", "2023-08-11", [10749, 18], 101, 6.9, "sea",
         0.48, "Bir yaz boyunca Ege'de karşılaşan iki eski arkadaş.", 6009,
         [6004, 6007]),
    Film(9016, "Gölge Avcısı", "2025-10-31", [28, 53], 117, 7.1, "city", 0.68,
         "Şehrin elektrik kesintilerinin ardında bir hacker çetesi vardır.",
         6009, [6003, 6010]),
    Film(9018, "Fener", _day(40), [18, 9648], 0, 0.0, "lighthouse", 0.57,
         "Bir deniz fenerine atanan genç bekçinin yalnız kışı.", 6001,
         [6002, 6005]),
]

SHOWS = [
    Show(8001, "Liman Sokağı", "2022-03-01", [18], [8, 8, 8], 46, 8.2, "harbor",
         0.58, "Bir liman kentinde aynı sokakta yaşayan dört ailenin hikâyesi.",
         6006, [6002, 6005, 6008], next_season=(4, 8, _day(3))),
    Show(8002, "Kod Adı: Martı", "2024-01-12", [80, 9648], [6, 6], 52, 7.9,
         "city", 0.03, "Emekli bir istihbaratçı eski bir operasyonun izini "
         "yeniden sürmek zorunda kalır.", 6009, [6003, 6004],
         airing=(2, _day(-26))),
    Show(8003, "Yıldız Tozu", "2023-09-08", [10765, 18], [10, 10], 49, 8.4,
         "planet", 0.75, "Uzak bir koloni gezegeninde büyüyen ilk kuşak.",
         6001, [6004, 6010, 6007], status="Ended"),
    Show(8004, "Mahalle Mutfağı", _day(-60), [35], [12], 28, 7.6, "cat", 0.09,
         "Mahallenin en küçük lokantasında her gün yeni bir kriz.", 6006,
         [6008, 6007], airing=(1, _day(-60))),
    Show(8005, "Sis Dağı", "2021-10-04", [9648, 53], [8, 8, 8], 50, 8.0,
         "mountains", 0.63, "Dağ köyünde kaybolan turistler ve sisin sakladıkları.",
         6001, [6002, 6003], status="Ended"),
    Show(8006, "Kuyu", "2026-10-02", [27, 9648], [8], 44, 7.3, "moon", 0.0,
         "Bir köy kuyusunun dibinden gelen sesler.", 6009, [6005, 6010],
         status="Ended"),
]

COLLECTIONS = {
    7001: ("Demir Yıldız Serisi", [9003, 9004, 9017], 0.72),
    7002: ("Kaşifler Serisi", [9011, 9008], 0.2),
}

FILM_BY_ID = {film.id: film for film in FILMS}
SHOW_BY_ID = {show.id: show for show in SHOWS}
EPISODE_TITLES = [
    "Başlangıç", "Gece Yarısı", "İz", "Eski Dostlar", "Fırtına Öncesi",
    "Karşılaşma", "Sessizlik", "Dönüş", "Yol Ayrımı", "Son Mektup",
    "Yeni Sabah", "Kapanış",
]


def _summary_movie(film: Film) -> dict:
    return {
        "id": film.id, "title": film.title, "original_title": film.title,
        "overview": film.overview, "poster_path": f"/poster-m{film.id}.png",
        "backdrop_path": f"/backdrop-m{film.id}.png",
        "release_date": film.released, "vote_average": film.vote,
        "vote_count": int(film.vote * 900), "genre_ids": film.genres,
    }


def _summary_tv(show: Show) -> dict:
    return {
        "id": show.id, "name": show.name, "original_name": show.name,
        "overview": show.overview, "poster_path": f"/poster-t{show.id}.png",
        "backdrop_path": f"/backdrop-t{show.id}.png",
        "first_air_date": show.first_air, "vote_average": show.vote,
        "vote_count": int(show.vote * 700), "genre_ids": show.genres,
    }


def _released(value: str) -> bool:
    return date.fromisoformat(value) <= TODAY


def _season_dates(show: Show, number: int, count: int) -> list[str]:
    if show.airing and show.airing[0] == number:
        start = date.fromisoformat(show.airing[1])
    elif show.next_season and show.next_season[0] == number:
        start = date.fromisoformat(show.next_season[2])
    else:
        first = date.fromisoformat(show.first_air)
        start = first.replace(year=first.year + number - 1)
    return [(start + timedelta(weeks=index)).isoformat() for index in range(count)]


def _seasons(show: Show) -> list[tuple[int, int]]:
    seasons = list(enumerate(show.seasons, start=1))
    if show.next_season:
        seasons.append(show.next_season[:2])
    return seasons


def _episodes(show: Show, number: int) -> list[dict]:
    count = dict(_seasons(show))[number]
    return [
        {
            "id": show.id * 1000 + number * 100 + index,
            "episode_number": index,
            "name": EPISODE_TITLES[(index - 1) % len(EPISODE_TITLES)],
            "overview": "",
            "air_date": aired,
            "runtime": show.runtime,
            "still_path": f"/still-{show.id}-{number}-{index}.png",
        }
        for index, aired in enumerate(_season_dates(show, number, count), start=1)
    ]


def _tv_detail(show: Show) -> dict:
    seasons = _seasons(show)
    upcoming = None
    for number, _count in seasons:
        for episode in _episodes(show, number):
            if episode["air_date"] > TODAY.isoformat():
                upcoming = dict(episode, season_number=number)
                break
        if upcoming:
            break
    last = [
        episode["air_date"]
        for number, _ in seasons for episode in _episodes(show, number)
        if episode["air_date"] <= TODAY.isoformat()
    ]
    return {
        **_summary_tv(show),
        "episode_run_time": [show.runtime],
        "number_of_seasons": len(seasons),
        "number_of_episodes": sum(count for _, count in seasons),
        "seasons": [
            {"id": show.id * 10 + number, "season_number": number,
             "name": f"{number}. Sezon", "episode_count": count,
             "poster_path": f"/poster-t{show.id}.png",
             "air_date": _season_dates(show, number, 1)[0]}
            for number, count in seasons
        ],
        "genres": [{"id": g, "name": GENRES[g]} for g in show.genres],
        "original_language": "tr",
        "last_air_date": max(last) if last else None,
        "status": show.status,
        "next_episode_to_air": upcoming,
        "created_by": [{"id": show.creator, "name": PEOPLE[show.creator].name}],
        "production_companies": [{"id": 1, "name": "Demo Yapım"}],
        "production_countries": [{"iso_3166_1": "TR", "name": "Türkiye"}],
    }


def _movie_detail(film: Film) -> dict:
    collection = None
    if film.collection:
        name, _parts, _hue = COLLECTIONS[film.collection]
        collection = {"id": film.collection, "name": name,
                      "poster_path": f"/poster-c{film.collection}.png",
                      "backdrop_path": None}
    return {
        **_summary_movie(film),
        "runtime": film.runtime or None,
        "genres": [{"id": g, "name": GENRES[g]} for g in film.genres],
        "original_language": "tr",
        "belongs_to_collection": collection,
        "production_companies": [{"id": 1, "name": "Demo Yapım"}],
        "production_countries": [{"iso_3166_1": "TR", "name": "Türkiye"}],
    }


def _credits(item_id: int, director: int, cast: list[int], job: str) -> dict:
    return {
        "id": item_id,
        "cast": [
            {"id": person, "name": PEOPLE[person].name,
             "character": f"Rol {order + 1}", "order": order,
             "profile_path": f"/profile-{person}.png"}
            for order, person in enumerate(cast)
        ],
        "crew": [{"id": director, "name": PEOPLE[director].name, "job": job,
                  "profile_path": f"/profile-{director}.png"}],
    }


def _person_movie_credits(person: int) -> dict:
    cast = [dict(_summary_movie(f), character="Rol") for f in FILMS
            if person in f.cast]
    crew = [dict(_summary_movie(f), job="Director") for f in FILMS
            if f.director == person]
    return {"id": person, "cast": cast, "crew": crew}


def _person_tv_credits(person: int) -> dict:
    cast = [dict(_summary_tv(s), character="Rol") for s in SHOWS
            if person in s.cast]
    return {"id": person, "cast": cast, "crew": []}


def _page(results: list[dict]) -> dict:
    return {"page": 1, "results": results, "total_pages": 1,
            "total_results": len(results)}


def _fold(text: str) -> str:
    return text.casefold().replace("ı", "i").replace("i̇", "i")


def tmdb_payload(path: str, params: dict[str, str]) -> dict | None:
    """Return the JSON TMDb would send for ``path``, or None for a 404."""
    released_films = [f for f in FILMS if _released(f.released)]
    if path == "/authentication":
        return {"success": True}
    if path == "/configuration":
        return {"images": {
            "secure_base_url": "https://image.tmdb.org/t/p/",
            "poster_sizes": ["w92", "w154", "w185", "w342", "w500", "original"],
            "backdrop_sizes": ["w300", "w780", "w1280", "original"],
            "still_sizes": ["w92", "w185", "w300", "original"],
            "profile_sizes": ["w45", "w185", "h632", "original"],
        }, "change_keys": []}
    if path == "/discover/movie":
        genre = params.get("with_genres")
        found = [f for f in released_films
                 if not genre or int(genre) in f.genres]
        return _page([_summary_movie(f) for f in
                      sorted(found, key=lambda f: -f.vote)])
    if path == "/discover/tv":
        return _page([_summary_tv(s) for s in sorted(SHOWS, key=lambda s: -s.vote)])
    if path in ("/search/movie", "/search/tv", "/search/person"):
        query = _fold(params.get("query", ""))
        if path == "/search/movie":
            return _page([_summary_movie(f) for f in FILMS
                          if query and query in _fold(f.title)])
        if path == "/search/tv":
            return _page([_summary_tv(s) for s in SHOWS
                          if query and query in _fold(s.name)])
        return _page([
            {"id": p.id, "name": p.name, "known_for_department": p.department,
             "profile_path": f"/profile-{p.id}.png"}
            for p in PEOPLE.values() if query and query in _fold(p.name)
        ])
    parts = path.strip("/").split("/")
    if parts[0] == "person" and len(parts) >= 2 and int(parts[1]) in PEOPLE:
        person = PEOPLE[int(parts[1])]
        if len(parts) == 2:
            return {"id": person.id, "name": person.name,
                    "known_for_department": person.department,
                    "profile_path": f"/profile-{person.id}.png"}
        if parts[2] == "movie_credits":
            return _person_movie_credits(person.id)
        if parts[2] == "tv_credits":
            return _person_tv_credits(person.id)
    if parts[0] == "collection" and int(parts[1]) in COLLECTIONS:
        name, members, _hue = COLLECTIONS[int(parts[1])]
        return {"id": int(parts[1]), "name": name,
                "overview": "Demo serisi.",
                "poster_path": f"/poster-c{parts[1]}.png",
                "parts": [_summary_movie(FILM_BY_ID[m]) for m in members]}
    if parts[0] == "movie" and int(parts[1]) in FILM_BY_ID:
        film = FILM_BY_ID[int(parts[1])]
        tail = "/".join(parts[2:])
        if not tail:
            return _movie_detail(film)
        if tail == "credits":
            return _credits(film.id, film.director, film.cast, "Director")
        if tail in ("similar", "recommendations"):
            others = [f for f in released_films if f.id != film.id
                      and set(f.genres) & set(film.genres)]
            return _page([_summary_movie(f) for f in others[:8]])
        if tail == "videos":
            return {"id": film.id, "results": []}
        if tail == "watch/providers":
            return {"id": film.id, "results": {}}
        if tail == "external_ids":
            return {"id": film.id}
    if parts[0] == "tv" and int(parts[1]) in SHOW_BY_ID:
        show = SHOW_BY_ID[int(parts[1])]
        tail = "/".join(parts[2:])
        if not tail:
            return _tv_detail(show)
        if tail.startswith("season/"):
            number = int(parts[3])
            if number not in dict(_seasons(show)):
                return None
            return {"id": show.id * 10 + number, "season_number": number,
                    "name": f"{number}. Sezon", "overview": "",
                    "poster_path": f"/poster-t{show.id}.png",
                    "air_date": _season_dates(show, number, 1)[0],
                    "episodes": _episodes(show, number)}
        if tail == "credits":
            return _credits(show.id, show.creator, show.cast, "Creator")
        if tail in ("similar", "recommendations"):
            return _page([_summary_tv(s) for s in SHOWS if s.id != show.id][:6])
        if tail == "videos":
            return {"id": show.id, "results": []}
        if tail == "watch/providers":
            return {"id": show.id, "results": {}}
        if tail == "external_ids":
            return {"id": show.id}
    if parts[0] == "find":
        return {"movie_results": [], "tv_results": [], "tv_episode_results": []}
    return None


# --------------------------------------------------------------------------
# Pillow artwork
# --------------------------------------------------------------------------

_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


def _font(size: int):
    from PIL import ImageFont

    for candidate in _FONT_CANDIDATES:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size)


def _rgb(hue: float, light: float, sat: float) -> tuple[int, int, int]:
    red, green, blue = colorsys.hls_to_rgb(hue % 1.0, light, sat)
    return int(red * 255), int(green * 255), int(blue * 255)


def _gradient(size: tuple[int, int], top, bottom):
    from PIL import Image

    width, height = size
    column = Image.new("RGB", (1, height))
    column.putdata([
        tuple(int(a + (b - a) * y / max(height - 1, 1))
              for a, b in zip(top, bottom, strict=True))
        for y in range(height)
    ])
    image = column.resize(size)
    return image


def _motif(draw, motif: str, size: tuple[int, int], hue: float, seed: int) -> None:
    width, height = size
    rng = random.Random(seed)
    glow = _rgb(hue + 0.08, 0.72, 0.85)
    dark = _rgb(hue, 0.12, 0.5)
    mid = _rgb(hue, 0.3, 0.55)
    horizon = int(height * 0.62)
    if motif in ("aurora", "planet", "orbit", "moon", "wind", "mirror", "lighthouse"):
        for _ in range(60):
            x, y = rng.randrange(width), rng.randrange(int(height * 0.55))
            r = rng.choice((1, 1, 2))
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 240))
    if motif == "aurora":
        for band in range(5):
            colour = _rgb(hue + band * 0.04, 0.55, 0.8)
            points = [(x, int(height * 0.18 + band * 22 + 40 *
                       __import__("math").sin(x / width * 6 + band)))
                      for x in range(0, width + 20, 20)]
            draw.line(points, fill=colour, width=10)
    if motif in ("planet", "orbit"):
        r = int(width * (0.32 if motif == "planet" else 0.22))
        cx, cy = int(width * 0.58), int(height * 0.36)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=glow)
        draw.ellipse((cx - r * 1.7, cy - r * 0.35, cx + r * 1.7, cy + r * 0.35),
                     outline=_rgb(hue + 0.1, 0.85, 0.6), width=5)
    if motif in ("moon", "lighthouse", "harbor", "sea", "steppe"):
        r = int(width * 0.14)
        cx, cy = int(width * 0.7), int(height * 0.24)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=glow)
    if motif in ("mountains", "steppe", "wind", "aurora"):
        for layer, colour in enumerate((mid, dark)):
            points = [(0, height)]
            x = 0
            while x <= width:
                points.append((x, horizon - rng.randint(20, 160) + layer * 70))
                x += rng.randint(width // 6, width // 3)
            points += [(width, horizon + layer * 60), (width, height)]
            draw.polygon(points, fill=colour)
    if motif in ("sea", "harbor", "lighthouse", "compass"):
        draw.rectangle((0, horizon, width, height), fill=dark)
        for row in range(10):
            y = horizon + 14 + row * 22
            draw.line((rng.randrange(width // 3), y, rng.randrange(width), y),
                      fill=mid, width=3)
    if motif == "harbor":
        for index in range(3):
            x = int(width * (0.18 + index * 0.25))
            draw.polygon([(x, horizon - 70), (x + 8, horizon - 70),
                          (x + 8, horizon), (x, horizon)], fill=dark)
            draw.polygon([(x - 60, horizon), (x + 70, horizon),
                          (x + 50, horizon + 26), (x - 40, horizon + 26)], fill=dark)
    if motif == "lighthouse":
        x = int(width * 0.3)
        draw.polygon([(x - 34, horizon), (x + 34, horizon), (x + 18,
                     horizon - 260), (x - 18, horizon - 260)], fill=(235, 235, 235))
        draw.polygon([(x + 20, horizon - 240), (width, horizon - 330),
                      (width, horizon - 160)], fill=_rgb(hue + 0.1, 0.8, 0.9))
    if motif in ("city", "rails", "curtain", "mirror", "cat"):
        x = 0
        while x < width:
            w = rng.randint(width // 12, width // 6)
            h = rng.randint(int(height * 0.18), int(height * 0.48))
            draw.rectangle((x, horizon - h, x + w, height), fill=dark)
            for wy in range(horizon - h + 14, horizon, 26):
                for wx in range(x + 8, x + w - 10, 18):
                    if rng.random() < 0.35:
                        draw.rectangle((wx, wy, wx + 7, wy + 10), fill=glow)
            x += w + rng.randint(2, 10)
    if motif == "rails":
        for offset in (-1, 1):
            draw.line((width // 2 + offset * 30, horizon, width // 2 + offset * 260,
                       height), fill=(200, 200, 200), width=6)
        for step in range(8):
            y = horizon + step * step * 6
            draw.line((width // 2 - 40 - step * 28, y, width // 2 + 40 + step * 28, y),
                      fill=mid, width=5)
    if motif == "curtain":
        for index in range(7):
            x = int(width * index / 7)
            draw.rectangle((x, 0, x + width // 14, height),
                           fill=_rgb(hue, 0.28 + 0.06 * (index % 2), 0.7))
    if motif == "cat":
        cx, cy = int(width * 0.55), horizon - int(height * 0.48) - 40
        draw.ellipse((cx - 50, cy - 40, cx + 50, cy + 60), fill=(20, 20, 24))
        draw.polygon([(cx - 46, cy - 10), (cx - 38, cy - 70), (cx - 10, cy - 34)],
                     fill=(20, 20, 24))
        draw.polygon([(cx + 46, cy - 10), (cx + 38, cy - 70), (cx + 10, cy - 34)],
                     fill=(20, 20, 24))
        for ex in (-20, 20):
            draw.ellipse((cx + ex - 8, cy, cx + ex + 8, cy + 14), fill=glow)
    if motif == "compass":
        cx, cy, r = width // 2, int(height * 0.34), int(width * 0.26)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=glow, width=8)
        draw.polygon([(cx, cy - r + 16), (cx + 22, cy), (cx, cy + r - 16),
                      (cx - 22, cy)], fill=glow)
    if motif == "mirror":
        for index in range(4):
            inset = 30 + index * 34
            draw.rectangle((inset, inset, width - inset, int(height * 0.6) - inset),
                           outline=_rgb(hue + 0.05 * index, 0.7, 0.6), width=4)


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(trial, font=font) <= width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def render_art(kind: str, key: str, title: str, hue: float, motif: str,
               caption: str = "") -> bytes:
    from PIL import Image, ImageDraw, ImageFilter

    size = {"poster": (500, 750), "backdrop": (1280, 720),
            "still": (640, 360), "profile": (300, 450)}[kind]
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    top = _rgb(hue, 0.16, 0.55)
    bottom = _rgb(hue + 0.06, 0.42, 0.6)
    image = _gradient(size, top, bottom)
    draw = ImageDraw.Draw(image)
    width, height = size
    if kind == "profile":
        cx = width // 2
        draw.ellipse((cx - 70, 110, cx + 70, 250), fill=_rgb(hue, 0.78, 0.35))
        draw.ellipse((cx - 140, 270, cx + 140, 560), fill=_rgb(hue, 0.7, 0.3))
        initials = "".join(part[0] for part in title.split()[:2])
        font = _font(46)
        draw.text((cx, 400), initials, font=font, fill=top, anchor="mm")
    else:
        _motif(draw, motif, size, hue, seed)
        if kind == "poster":
            shade = Image.new("L", size, 0)
            ImageDraw.Draw(shade).rectangle((0, int(height * 0.58), width, height),
                                            fill=210)
            shade = shade.filter(ImageFilter.GaussianBlur(60))
            image = Image.composite(Image.new("RGB", size, (8, 10, 16)), image, shade)
            draw = ImageDraw.Draw(image)
            font = _font(64 if len(title) < 14 else 52)
            lines = _wrap(draw, title.upper(), font, width - 70)
            y = height - 70 - 66 * len(lines)
            for line in lines:
                draw.text((width // 2, y), line, font=font, fill=(250, 248, 240),
                          anchor="mm")
                y += 66
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def image_payload(path: str) -> bytes | None:
    match = re.search(r"/(poster|backdrop|still|profile)-([a-z]?)(\d+)(?:-\d+-\d+)?"
                      r"\.png$", path)
    if not match:
        return None
    kind, letter, raw = match.group(1), match.group(2), int(match.group(3))
    if kind == "profile":
        person = PEOPLE[raw]
        return render_art("profile", path, person.name, person.hue, "")
    if kind == "still":
        show = SHOW_BY_ID[raw]
        return render_art("still", path, show.name, show.hue + 0.03, show.motif)
    if letter == "c":
        name, _members, hue = COLLECTIONS[raw]
        return render_art(kind, path, name, hue, "planet", "SERİ")
    if letter == "m":
        film = FILM_BY_ID[raw]
        return render_art(kind, path, film.title, film.hue, film.motif,
                          film.released[:4])
    show = SHOW_BY_ID[raw]
    return render_art(kind, path, show.name, show.hue, show.motif, "DİZİ")


def transport():
    import httpx

    cache: dict[str, bytes] = {}
    # Draw the artwork up front so the window never waits on Pillow.
    warm = [f"/{kind}-m{f.id}.png" for f in FILMS for kind in ("poster", "backdrop")]
    warm += [f"/{kind}-t{s.id}.png" for s in SHOWS for kind in ("poster", "backdrop")]
    warm += [f"/poster-c{key}.png" for key in COLLECTIONS]
    warm += [f"/profile-{key}.png" for key in PEOPLE]
    for path in warm:
        cache[path] = image_payload(path) or b""

    def handler(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.host == "image.tmdb.org":
            if url.path not in cache:
                cache[url.path] = image_payload(url.path) or b""
            body = cache[url.path]
            if not body:
                return httpx.Response(404)
            return httpx.Response(200, content=body,
                                  headers={"content-type": "image/png"})
        if url.host == "api.themoviedb.org":
            path = url.path.removeprefix("/3")
            payload = tmdb_payload(path, dict(url.params))
            if payload is None:
                return httpx.Response(404, json={"status_code": 34})
            return httpx.Response(200, content=json.dumps(payload).encode(),
                                  headers={"content-type": "application/json"})
        return httpx.Response(404)

    return httpx.MockTransport(handler)

def _framed(path: Path, width: int):
    from PIL import Image, ImageDraw

    shot = Image.open(path).convert("RGB")
    shot = shot.resize((width, round(shot.height * width / shot.width)),
                       Image.Resampling.LANCZOS)
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *shot.size), 16, fill=255)
    return shot, mask


def compose_hero(out: Path) -> Path:
    """Lay two screenshots over a soft background for the top of the README."""
    from PIL import Image, ImageDraw, ImageFilter

    canvas = _gradient((1600, 900), (12, 17, 27), (16, 52, 56)).convert("RGBA")
    layers = (
        (out / "shows.png", 1080, (70, 60)),
        (out / "movie-detail.png", 700, (850, 430)),
    )
    for path, width, (x, y) in layers:
        shot, mask = _framed(path, width)
        shadow = Image.new("L", canvas.size, 0)
        ImageDraw.Draw(shadow).rounded_rectangle(
            (x + 10, y + 24, x + shot.width + 10, y + shot.height + 24), 18, fill=170)
        shadow = shadow.filter(ImageFilter.GaussianBlur(26))
        canvas.paste((0, 0, 0, 255), (0, 0), shadow)
        canvas.paste(shot, (x, y), mask)
        ImageDraw.Draw(canvas).rounded_rectangle(
            (x, y, x + shot.width - 1, y + shot.height - 1), 16,
            outline=(255, 255, 255, 40), width=2)
    target = out / "hero.png"
    canvas.convert("RGB").save(target, optimize=True)
    print(f"saved {target}")
    return target


# --------------------------------------------------------------------------
# Demo library
# --------------------------------------------------------------------------

WATCHED_FILMS = {  # tmdb id: (days ago, personal rating)
    9001: (12, 9), 9002: (40, 8), 9003: (210, 8), 9004: (95, 9),
    9005: (150, 7), 9006: (300, 10), 9009: (250, 8), 9011: (330, 6),
    9012: (20, 7), 9014: (180, 9), 9015: (70, 7), 9013: (55, 8),
}
PLANNED_FILMS = [9007, 9008, 9010, 9016, 9017, 9018]
FAVORITE_FILMS = [9006, 9001, 9004, 9014]
DEMO_STATE: dict[str, int] = {}
FOLLOWED = [(6001, "director"), (6002, "actor"), (6009, "director"),
            (6004, "actor")]


def seed_library(client) -> None:
    """Fill the throwaway library through the app's own services."""
    from izlek.db.engine import create_session_factory, initialize_database
    from izlek.db.models import EpisodeProgress, MediaItem, MediaType, UserMedia
    from izlek.services.custom_lists import CustomListsService
    from izlek.services.movie_detail import MovieDetailService
    from izlek.services.people_follow import FollowedPeopleService
    from izlek.services.personal_media import PersonalMediaService
    from izlek.services.tv_detail import TvDetailService

    engine = initialize_database()
    with engine.connect() as connection:
        # Many services read at once while the window opens; WAL keeps the
        # throwaway demo database from making readers wait on each other.
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    factory = create_session_factory(engine)
    movies = MovieDetailService(client, factory)
    shows = TvDetailService(client, factory)
    personal = PersonalMediaService(factory)
    # Load order becomes the library's own order: rated favourites first.
    ordered = sorted(FILMS, key=lambda f: (f.id not in WATCHED_FILMS,
                                           -WATCHED_FILMS.get(f.id, (0, 0))[1]))
    for film in reversed(ordered):
        movies.load(film.id)
    for film_id in WATCHED_FILMS:
        movies.set_status(film_id, "WATCHED")
        personal.save_review("movie", film_id, WATCHED_FILMS[film_id][1], "")
    for film_id in PLANNED_FILMS:
        movies.set_status(film_id, "PLANNED")
    for film_id in FAVORITE_FILMS:
        movies.set_favorite(film_id, True)

    # How far into each show the demo viewer is: (season, last episode seen).
    progress = {8001: (3, 8), 8002: (2, 3), 8003: (2, 10), 8004: (1, 7),
                8005: (2, 4)}
    for show in SHOWS:
        shows.load(show.id)
        for number, _count in _seasons(show):
            shows.load_season(show.id, number)
    for show_id, (last_season, last_episode) in progress.items():
        show = SHOW_BY_ID[show_id]
        for number, count in _seasons(show):
            if number > last_season:
                break
            upto = last_episode if number == last_season else count
            for episode in range(1, upto + 1):
                shows.set_episode_watched(show_id, number, episode, True)
    shows.set_status(8006, "PLANNED")
    shows.set_favorite(8003, True)
    shows.set_favorite(8001, True)
    personal.save_review("tv", 8003, 10, "")
    personal.save_review("tv", 8001, 9, "")

    lists = CustomListsService(factory)
    weekend = lists.create("Hafta sonu")
    DEMO_STATE["weekend_list"] = weekend
    for kind, item in (("movie", 9007), ("movie", 9010), ("tv", 8006),
                       ("movie", 9016)):
        lists.add(weekend, kind, item)
    family = lists.create("Aileyle")
    for item in (9008, 9012, 9010):
        lists.add(family, "movie", item)

    people = FollowedPeopleService(factory)
    for person_id, role in FOLLOWED:
        people.follow(person_id, PEOPLE[person_id].name, role,
                      f"/profile-{person_id}.png")
    people.sync(client, force=True)

    # Spread watch dates over the past year so statistics have a shape.
    rng = random.Random(7)
    with factory.begin() as session:
        for film_id, (days, _rating) in WATCHED_FILMS.items():
            media = session.query(MediaItem).filter_by(
                tmdb_id=film_id, media_type=MediaType.MOVIE).one()
            user = session.get(UserMedia, media.id)
            user.watched_at = datetime.combine(
                TODAY - timedelta(days=days), datetime.min.time()
            ) + timedelta(hours=21)
        rows = session.query(EpisodeProgress).filter_by(watched=True).all()
        for row in rows:
            row.watched_at = datetime.combine(
                TODAY - timedelta(days=rng.randint(1, 360)), datetime.min.time()
            ) + timedelta(hours=rng.randint(18, 23))
    movies.close()
    shows.close()
    engine.dispose()


# --------------------------------------------------------------------------
# Capture
# --------------------------------------------------------------------------

def _show_list(window, context) -> None:
    from PySide6.QtCore import QTimer

    window.navigate(3)
    controller = context.contextProperty("customListsController")
    QTimer.singleShot(1200, lambda: controller.selectList(DEMO_STATE["weekend_list"]))


PAGES = (
    ("home", lambda w, c: w.navigate(0)),
    ("movies", lambda w, c: w.navigate(1)),
    ("shows", lambda w, c: w.navigate(2)),
    ("lists", _show_list),
    ("statistics", lambda w, c: w.navigate(4)),
    ("awards", lambda w, c: w.navigate(6)),
    ("upcoming", lambda w, c: w.navigate(7)),
    ("series", lambda w, c: w.navigate(8)),
    ("people", lambda w, c: w.navigate(9)),
    ("movie-detail", lambda w, c: w.openMediaDetail("movie", 9001)),
    ("tv-detail", lambda w, c: w.openMediaDetail("tv", 8003)),
    ("year-review", lambda w, c: w.openYearReview()),
)


def capture(out: Path, only: set[str]) -> int:
    import httpx
    from PySide6.QtCore import QTimer
    from PySide6.QtQuick import QQuickWindow
    from shiboken6 import getCppPointer, wrapInstance

    fake = transport()
    original_init = httpx.Client.__init__

    def offline_init(self, *args, **kwargs):
        kwargs["transport"] = fake
        original_init(self, *args, **kwargs)

    from izlek.security.token_store import StoredToken, TokenStore

    with (
        patch.object(httpx.Client, "__init__", offline_init),
        patch("izlek.security.token_store._system_keyring", return_value=None),
        patch.object(TokenStore, "load", lambda self: StoredToken("demo", "keyring")),
    ):
        from izlek.app import create_application
        from izlek.tmdb.client import TmdbClient
        from izlek.ui.controllers.token_controller import TokenController

        seed_library(TmdbClient(token="demo"))
        # The schema is current now; skip the per-service migration check.
        migrations = patch("izlek.db.engine.upgrade_database", lambda engine: None)
        migrations.start()
        application, engine, window = create_application(
            token_controller=TokenController(store=TokenStore())
        )
        quick = wrapInstance(getCppPointer(window)[0], QQuickWindow)
        saved: list[Path] = []
        queue = [page for page in PAGES if not only or page[0] in only]
        wait = int(os.environ.get("DEMO_WAIT", "7000"))

        # Wait with timers, never QTest.qWait: the event loop must run in
        # application.exec() so worker threads get the interpreter meanwhile.
        def grab(name: str) -> None:
            target = out / f"{name}.png"
            quick.grabWindow().save(str(target))
            saved.append(target)
            print(f"saved {target}", flush=True)
            QTimer.singleShot(0, next_page)

        def next_page() -> None:
            if not queue:
                application.quit()
                return
            name, show = queue.pop(0)
            show(window, engine.rootContext())
            QTimer.singleShot(wait, lambda: grab(name))

        window.showNormal()
        window.resize(WIDTH, HEIGHT)
        QTimer.singleShot(800, next_page)
        application.exec()
    return 0 if saved else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("docs/screenshots"))
    parser.add_argument("--only", nargs="*", default=[])
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if os.environ["QT_QPA_PLATFORM"] == "offscreen":
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="izlek-demo-") as root:
        for name, folder in (("XDG_CONFIG_HOME", "config"),
                             ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache"),
                             ("XDG_STATE_HOME", "state")):
            os.environ[name] = str(Path(root) / folder)
        os.environ["LANG"] = "tr_TR.UTF-8"
        result = capture(args.out.resolve(), set(args.only))
    needed = (args.out / "shows.png", args.out / "movie-detail.png")
    if result == 0 and all(path.exists() for path in needed):
        compose_hero(args.out.resolve())
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    raise SystemExit(main())
