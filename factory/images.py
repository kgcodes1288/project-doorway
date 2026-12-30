#!/usr/bin/env python3
"""Doorway photo library from Pixabay (Pixabay Content License: free for commercial use, no attribution).

  images.py fetch [category ...]   download candidates and build a numbered contact sheet per category
  images.py pick CATEGORY 1,4,7    process the chosen candidates into hosting/public/_img/CATEGORY/
  images.py status                 show how many photos each category has

Photos are stored once under /_img/ and shared by every preview site.
"""
import io
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HOME = Path.home()
PROJECT = HOME / "project-doorway"
LIB = PROJECT / "hosting/public/_img"
MANIFEST = PROJECT / "factory/images.json"
CAND = HOME / ".local/share/doorway/img-candidates"
KEY = (HOME / ".config/pixabay/api_key").read_text().strip()

# category -> (trades it is offered to, Pixabay query, label shown to Claude)
CATEGORIES = {
    "kitchen": (["home_services"], "modern kitchen interior", "kitchens, kitchen remodels, cabinets, countertops"),
    "bathroom": (["home_services"], "modern bathroom interior", "bathrooms, bathroom remodels, tile, showers"),
    "handyman": (["home_services"], "hand tools workbench", "handyman work, general repairs, carpentry"),
    "electrical": (["home_services"], "circuit breaker panel electrician", "electrical repairs, wiring, panels, outlets"),
    "lighting": (["home_services"], "pendant lights interior", "light fixtures, ceiling fans, lighting"),
    "hvac": (["home_services"], "air conditioner outdoor unit", "air conditioning, heating, HVAC"),
    "plumbing": (["home_services"], "plumbing pipes", "plumbing, pipes, leaks, water heaters, drains"),
    "faucet": (["home_services"], "kitchen faucet sink", "faucets, sinks, fixtures"),
    "painting": (["home_services"], "paint roller wall", "interior and exterior painting"),
    "flooring": (["home_services"], "hardwood floor living room", "flooring, hardwood, tile floors"),
    "roofing": (["home_services"], "roof shingles house", "roofing, roof repair, gutters"),
    "cleaning": (["home_services"], "cleaning supplies home", "house cleaning, janitorial"),
    "landscaping": (["home_services"], "landscaped garden lawn", "landscaping, lawn care, gardens"),
    "tree": (["home_services"], "tree trimming chainsaw arborist", "tree trimming, tree removal, stump grinding, storm cleanup"),
    "construction": (["home_services"], "house construction framing", "construction, additions, framing, remodeling"),
    "house": (["home_services"], "suburban house exterior", "homes in general, exteriors"),
    "food": (["restaurant"], "restaurant food dish plate", "food in general, dishes"),
    "pizza": (["restaurant"], "pizza", "pizza, Italian"),
    "tacos": (["restaurant"], "mexican food tacos", "Mexican food, tacos, burritos"),
    "burger": (["restaurant"], "burger fries", "burgers, fries, American food"),
    "coffee": (["restaurant"], "coffee latte cafe", "coffee, cafes, espresso drinks"),
    "bakery": (["restaurant"], "bakery bread pastries", "bakeries, bread, pastries"),
    "sushi": (["restaurant"], "sushi", "sushi, Japanese"),
    "noodles": (["restaurant"], "asian noodles bowl", "Asian food, noodles, ramen, pho"),
    "indian": (["restaurant"], "indian curry food", "Indian food, curry"),
    "bbq": (["restaurant"], "barbecue ribs grill", "barbecue, grilled meat, smokehouse"),
    "seafood": (["restaurant"], "seafood platter shrimp", "seafood, fish, shrimp"),
    "dessert": (["restaurant"], "dessert cake slice", "desserts, cakes, ice cream"),
    "dining": (["restaurant"], "restaurant interior tables", "dining rooms, restaurant interiors"),
    "breakfast": (["restaurant"], "breakfast pancakes eggs", "breakfast, brunch, pancakes, eggs, diners"),
    "latin": (["restaurant"], "cuban sandwich latin food", "Cuban, Latin American, Caribbean food"),
    "bar": (["restaurant"], "tropical cocktails bar", "bars, cocktails, tiki bars, drinks"),
    "hair": (["salon"], "hair salon interior chairs", "hair salons, haircuts, styling, color"),
    "barber": (["salon"], "barbershop chair", "barbers, men's cuts, shaves"),
    "nails": (["salon"], "manicure nail polish", "nails, manicures, pedicures"),
    "spa": (["salon"], "spa stones towels", "spas, massage, facials, relaxation"),
    "beauty": (["salon"], "makeup brushes cosmetics", "makeup, lashes, brows, beauty"),
    "auto_shop": (["auto"], "auto repair shop garage", "auto repair shops, garages, general repair"),
    "engine": (["auto"], "car engine bay", "engines, diagnostics, tune ups, oil changes, maintenance"),
    "tires": (["auto"], "car tires wheel", "tires, wheels, alignment, brakes"),
    "detailing": (["auto"], "car detailing polish", "detailing, car wash, paint care"),
    "dental": (["health"], "dental clinic chair", "dentists, teeth cleaning, dental care"),
    "clinic": (["health"], "medical clinic room", "clinics, doctors, exams, general care"),
    "therapy": (["health"], "physiotherapy treatment room", "chiropractic, physical therapy, massage therapy"),
    "wellness": (["health"], "stethoscope health care", "health and wellness in general"),
    "gym": (["fitness"], "gym equipment weights", "gyms, weights, strength training"),
    "yoga": (["fitness"], "yoga studio mat", "yoga, pilates, stretching"),
    "martial": (["fitness"], "martial arts dojo", "martial arts, boxing, self defense"),
    "cardio": (["fitness"], "treadmill fitness", "cardio, conditioning, group classes"),
    "boutique": (["retail"], "clothing boutique store", "clothing, boutiques, fashion"),
    "gifts": (["retail"], "gift shop shelves", "gifts, home goods, decor"),
    "florist": (["retail"], "flower shop bouquets", "flowers, florists, plants"),
    "jewelry": (["retail"], "jewelry rings necklace display", "jewelry, watches, rings, repairs"),
    "grocery": (["retail"], "fresh produce market", "grocery stores, markets, produce"),
}


def load_manifest():
    try:
        return json.loads(MANIFEST.read_text())
    except FileNotFoundError:
        return {}


def save_manifest(m):
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "doorway-images"}), timeout=60) as r:
        return r.read()


def fetch(cat, n=15):
    _, query, _ = CATEGORIES[cat]
    params = {"key": KEY, "q": query, "image_type": "photo", "orientation": "horizontal", "min_width": 1600,
              "safesearch": "true", "per_page": 40, "order": "popular"}
    hits = json.loads(get("https://pixabay.com/api/?" + urllib.parse.urlencode(params)))["hits"]
    hits = [h for h in hits if "ai generated" not in h.get("tags", "").lower()][:n]
    d = CAND / cat
    d.mkdir(parents=True, exist_ok=True)
    meta = []
    for h in hits:
        p = d / f"{h['id']}.jpg"
        if not p.exists():
            p.write_bytes(get(h["largeImageURL"]))
        meta.append({"id": h["id"], "page": h["pageURL"], "user": h["user"], "tags": h["tags"]})
    (d / "meta.json").write_text(json.dumps(meta, indent=1))
    sheet(cat, meta)
    return len(meta)


def sheet(cat, meta):
    cols, tw, th = 5, 320, 200
    rows = (len(meta) + cols - 1) // cols
    im = Image.new("RGB", (cols * tw, rows * th), "white")
    dr = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
    except OSError:
        font = ImageFont.load_default()
    for i, m in enumerate(meta):
        t = Image.open(CAND / cat / f"{m['id']}.jpg").convert("RGB")
        t.thumbnail((tw - 6, th - 6))
        x, y = (i % cols) * tw, (i // cols) * th
        im.paste(t, (x + 3, y + 3))
        dr.rectangle([x + 3, y + 3, x + 45, y + 38], fill="black")
        dr.text((x + 8, y + 5), str(i + 1), fill="yellow", font=font)
    im.save(CAND / f"sheet-{cat}.jpg", quality=80)


def pick(cat, nums):
    meta = json.loads((CAND / cat / "meta.json").read_text())
    out = LIB / cat
    out.mkdir(parents=True, exist_ok=True)
    m = load_manifest()
    entries = []
    for n in nums:
        h = meta[n - 1]
        src = Image.open(CAND / cat / f"{h['id']}.jpg").convert("RGB")
        for w in (1600, 800):
            im = src.copy()
            im.thumbnail((w, w))
            im.save(out / f"{h['id']}-{w}.webp", "WEBP", quality=72, method=6)
        entries.append({"id": h["id"], "page": h["page"], "user": h["user"], "license": "Pixabay Content License"})
    m[cat] = entries
    save_manifest(m)
    print(f"{cat}: {len(entries)} photos")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "fetch":
        for c in (sys.argv[2:] or CATEGORIES):
            print(c, fetch(c))
    elif cmd == "pick":
        pick(sys.argv[2], [int(x) for x in sys.argv[3].split(",")])
    else:
        m = load_manifest()
        for c in CATEGORIES:
            print(f"{c:14} {len(m.get(c, []))}")
