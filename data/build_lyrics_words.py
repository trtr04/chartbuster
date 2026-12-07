"""Word counts from song lyrics, for the word cloud on artist-profiles.html.

Step-by-step instructions for the team: data/LYRICS_HOWTO.md

Lyrics come from two places:
  1. songs.csv (Kaggle 'Spotify Most Popular Songs', the 900-song set), which has
     a lyrics column. Used first, for every song of an artist that has a profile.
  2. LRCLIB (https://lrclib.net), a free, open lyrics database with no API key,
     for each artist's 15 most popular songs (by popularity in the 114k dataset).

Lyrics are copyrighted, so they stay on the computer that runs this: LRCLIB answers
are cached in lyrics_cache/ (git-ignored) and the files we share hold only word counts.

The work can be split between people: the profile artists are dealt into N parts like
cards (artist 1 -> part 1, artist 2 -> part 2, ...), so every part has a similar mix.

Usage (Python 3.8+, nothing to install):
  # one part, e.g. part 2 of 5 -> data/lyrics_parts/part-2-of-5.json
  python3 data/build_lyrics_words.py run --dataset path/to/dataset.csv --songs path/to/songs.csv --part 2 --of 5
  # combine all parts -> data/lyrics_words.js (the file the page loads)
  python3 data/build_lyrics_words.py merge
  # everything on one computer: leave out --part and --of (one part of one)

  --dataset  Kaggle 'Spotify Tracks Dataset' dataset.csv (or dataset_with_year_filled.csv)
  --songs    optional: Kaggle 'Spotify Most Popular Songs' songs.csv, for its lyrics

Output (window.LYRICS_WORDS):
  {artist: {"n": songs with lyrics, "src": [songs from songs.csv, songs from LRCLIB],
            "w": [[word, songs using it, times used], ...]}}   (top 60 words)
Size in the cloud = number of the artist's songs that use the word, so one chorus
repeated twenty times does not dominate.
"""
import argparse
import collections
import concurrent.futures as cf
import csv
import glob
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES = os.path.join(ROOT, "data", "artist_profiles.js")
CACHE = os.path.join(ROOT, "lyrics_cache")
PARTS = os.path.join(ROOT, "data", "lyrics_parts")
OUT = os.path.join(ROOT, "data", "lyrics_words.js")
SONGS_PER_ARTIST = 15        # most popular songs looked up on LRCLIB
MIN_SONGS = 3                # fewer songs with lyrics -> no cloud
TOP_WORDS = 60
API = "https://lrclib.net/api/"
UA = "chart-busters-course-project/0.1 (https://github.com/trtr04/chartbuster)"

if hasattr(sys.stdout, "reconfigure"):          # Windows consoles: don't crash on accented names
    sys.stdout.reconfigure(errors="replace")

_DASH_SUFFIX = re.compile(r"\s+-\s+.*$")
_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


def song_key(title):
    """Same as data/clean_years.py: title without ' - Remastered', '(feat. X)' etc."""
    t = _BRACKETS.sub("", _DASH_SUFFIX.sub("", str(title)))
    t = re.sub(r"[^\w\s]", "", t.lower())
    return re.sub(r"\s+", " ", t).strip()


# ---------- inputs ----------

def profile_artists():
    """Artists with a profile page, from data/artist_profiles.js (data/build_artist_profiles.py)."""
    js = open(PROFILES, encoding="utf-8").read()
    return sorted(json.loads(js[js.index("{"):js.rindex("}") + 1])["art"])


def my_artists(part, of):
    return [a for i, a in enumerate(profile_artists()) if i % of == part - 1]


def top_songs(dataset_csv, artists):
    """artist -> list of (title, album, duration_s), most popular first, one per song."""
    wanted = set(artists)
    best = {}                                    # (artist, song_key) -> row
    for r in csv.DictReader(open(dataset_csv, encoding="utf-8")):
        for a in (r["artists"] or "").split(";"):
            a = a.strip()
            if a not in wanted:
                continue
            k = (a, song_key(r["track_name"]))
            if not k[1]:
                continue
            if k not in best or int(r["popularity"]) > int(best[k]["popularity"]):
                best[k] = r
    out = collections.defaultdict(list)
    for (a, _), r in best.items():
        out[a].append((int(r["popularity"]), r["track_name"], r["album_name"], round(int(r["duration_ms"]) / 1000)))
    return {a: [x[1:] for x in sorted(v, reverse=True)[:SONGS_PER_ARTIST]] for a, v in out.items()}


def clean_title(t):
    """'Hotel California - 2013 Remaster' -> 'Hotel California'; keeps the title's own words."""
    t = re.sub(r"\s+-\s+.*$", "", t)
    t = re.sub(r"\s*[\(\[](feat|with|ft)\.?[^\)\]]*[\)\]]", "", t, flags=re.I)
    return t.strip()


# ---------- LRCLIB ----------

def cache_path(artist, title):
    h = hashlib.sha1(f"{artist}\n{song_key(title)}".encode()).hexdigest()[:16]
    return os.path.join(CACHE, h + ".json")


def http_json(endpoint, params):
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429 or e.code >= 500:
                time.sleep(2 ** attempt * 2)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2 ** attempt * 2)
    raise RuntimeError("LRCLIB not reachable")


def lookup(artist, title, album, duration):
    """Best LRCLIB match with plain lyrics, or None."""
    t = clean_title(title)
    hit = http_json("get", {"artist_name": artist, "track_name": t, "album_name": album, "duration": duration})
    if hit and hit.get("plainLyrics") and not hit.get("instrumental"):
        return hit
    found = http_json("search", {"artist_name": artist, "track_name": t}) or []
    a, k = artist.lower(), song_key(t)
    good = [x for x in found if x.get("plainLyrics") and not x.get("instrumental")
            and a in (x.get("artistName") or "").lower() and song_key(x.get("trackName") or "") == k]
    if not good:
        return None
    return min(good, key=lambda x: abs((x.get("duration") or 0) - duration))


def fetch_one(job):
    artist, (title, album, duration) = job
    path = cache_path(artist, title)
    if os.path.exists(path):
        return "already downloaded"
    try:
        hit = lookup(artist, title, album, duration)
    except Exception as e:                      # not saved, so the next run retries it
        print(f"  skipped {artist} - {title}: {e}", flush=True)
        return "failed"
    time.sleep(0.1)                             # stay gentle with a free service
    rec = {"artist": artist, "title": title, "lyrics": hit["plainLyrics"] if hit else None,
           "lrclib_id": hit.get("id") if hit else None}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)
    return "found" if hit else "no lyrics on LRCLIB"


def fetch(top):
    os.makedirs(CACHE, exist_ok=True)
    jobs = [(a, s) for a, lst in top.items() for s in lst]
    print(f"Looking up {len(jobs)} songs on LRCLIB (about {len(jobs) // 400 + 1} min)...", flush=True)
    tally = collections.Counter()
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        for i, res in enumerate(pool.map(fetch_one, jobs), 1):
            tally[res] += 1
            if i % 200 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} songs  {dict(tally)}", flush=True)
    return tally["failed"]


# ---------- word counts ----------

STOP = set("""
a about above after again against all am an and any are aren't as at be because been before being below between both but by
can can't cannot could couldn't did didn't do does doesn't doing don't down during each few for from further had hadn't has
hasn't have haven't having he he'd he'll he's her here here's hers herself him himself his how how's i i'd i'll i'm i've if in
into is isn't it it's its itself let's me more most mustn't my myself no nor not of off on once only or other ought our ours
ourselves out over own same shan't she she'd she'll she's should shouldn't so some such than that that's the their theirs them
themselves then there there's these they they'd they'll they're they've this those through to too under until up very was
wasn't we we'd we'll we're we've were weren't what what's when when's where where's which while who who's whom why why's with
won't would wouldn't you you'd you'll you're you've your yours yourself yourselves
im ive id ill youre dont cant wont aint isnt didnt doesnt wasnt couldnt wouldnt shouldnt thats theres whats lets
oh ooh ohh woah whoa yeah yea yeh ya ah ahh uh huh hey ay ayy eh na nah la da hmm mm mmm ha ho yo uhh ooo oooh
gonna wanna gotta got get gets just like know now one go goes going come comes can't cause cuz 'cause em 'em
will say said says see saw take took make made makes way give gave let put tell told back still ever even every keep kept
really thing things something anything everything around another much many well yes also too
el la los las un una unos unas y o de del al a en con por para que qué se su sus mi mis tu tus te me lo le les nos es son
está estoy eres soy fue ser yo tú él ella pero si sí no ya como cómo más muy cuando donde todo toda todos
eu você ele ela é e o os as um uma do da dos das em no na nos nas com por pra para que se não meu minha seu sua
""".split())
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.U)
SECTION = re.compile(r"^\s*\[.*\]\s*$", re.M)           # [Chorus], [Verse 1: X]


def song_words(lyrics):
    text = SECTION.sub(" ", lyrics.lower().replace("’", "'"))
    return collections.Counter(w for w in WORD.findall(text) if len(w) > 2 and w not in STOP)


def songs_csv_lyrics(path, artists):
    """artist -> {song_key: lyrics} from the 900-song set."""
    wanted, out = set(artists), collections.defaultdict(dict)
    rows = list(csv.DictReader(open(path, encoding="utf-8", errors="replace")))
    col = next((c for c in rows[0] if "lyric" in c.lower()), None)
    if col is None:
        raise SystemExit(f"No lyrics column in {path}. Columns: {list(rows[0])}")
    for r in rows:
        a = r.get("artist_name") or r.get("track_artist") or ""
        if a in wanted and (r[col] or "").strip():
            out[a][song_key(r["track_name"])] = r[col]
    return out


def _stop():
    return stopwords() if os.path.exists(STOPWORDS_FILE) else STOP


def count_words(artists, top, orig):
    data = {}
    for a in artists:
        lyr = dict(orig.get(a, {}))                     # song_key -> lyrics, original set first
        n_orig = len(lyr)
        for title, _, _ in top.get(a, []):
            k, p = song_key(title), cache_path(a, title)
            if k in lyr or not os.path.exists(p):
                continue
            rec = json.load(open(p, encoding="utf-8"))
            if rec["lyrics"]:
                lyr[k] = rec["lyrics"]
        if len(lyr) < MIN_SONGS:
            continue
        df, tf = collections.Counter(), collections.Counter()
        for text in lyr.values():
            w = song_words(text)
            tf.update(w)
            df.update(w.keys())
        stop = _stop()
        top_w = sorted((w for w in df if w not in stop and ELISION.sub("", w) not in stop and not NO_SPACES.search(w)),
                       key=lambda w: (-df[w], -tf[w], w))[:TOP_WORDS]
        data[a] = {"n": len(lyr), "src": [n_orig, len(lyr) - n_orig], "w": [[w, df[w], tf[w]] for w in top_w]}
    return data


# ---------- commands ----------

def run(args):
    if not 1 <= args.part <= args.of:
        raise SystemExit("--part must be between 1 and --of")
    for f in [args.dataset] + ([args.songs] if args.songs else []):
        if not os.path.exists(f):
            raise SystemExit(f"File not found: {f}")
    artists = my_artists(args.part, args.of)
    print(f"Part {args.part} of {args.of}: {len(artists)} artists", flush=True)
    top = top_songs(args.dataset, artists)
    failed = fetch(top)
    orig = songs_csv_lyrics(args.songs, artists) if args.songs else {}
    data = count_words(artists, top, orig)
    os.makedirs(PARTS, exist_ok=True)
    out = os.path.join(PARTS, f"part-{args.part}-of-{args.of}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"part": args.part, "of": args.of, "artists": len(artists), "used_songs_csv": bool(args.songs),
                   "failed": failed, "words": data}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"\nDone. {len(data)} of {len(artists)} artists have a word cloud "
          f"({MIN_SONGS}+ songs with lyrics); {sum(1 for a in data if data[a]['src'][0])} use songs.csv lyrics.")
    print(f"Wrote {os.path.relpath(out, ROOT)}  <- share this file (word counts only, no lyrics)")
    if failed:
        print(f"WARNING: {failed} songs could not be reached. Run the same command again to retry them.")
    if args.of == 1:
        merge(None)


# ---------- cleaning at merge time ----------
# Applied to the shared word counts, so nobody has to download lyrics again.

MIN_CLOUD_WORDS = 12         # fewer words left after cleaning -> no cloud (around 6 words it looks broken)
NAME_COMMON = 0.02           # a word from the artist's name is kept if 2%+ of artists use it ("love", "bad")
STOPWORDS_FILE = os.path.join(ROOT, "data", "stopwords.txt")
# Contractions and slang the stopword lists miss, plus Spanish / Portuguese / French versions of
# the English filler already in STOP ("here", "well", "so", "everything", "now", "when", "like")
FILLER = set("""ain't i'ma imma til 'til gon tryna y'all ya'll bout 'bout somethin em
vo'a pa' ere pa pal aquí acá allá así ahora entonces bien tan tanto todo toda todos todas hace dice voy vas va ver
pro tô tá aqui ali assim agora então bem tão tudo todo toda todos faz vou vai ver
tout toute tous quand comme plus sans très bien fait faut alors aussi là ici ça être avoir cette vais sais puis""".split())
ELISION = re.compile(r"^(?:c|d|j|l|m|n|qu|s|t)'")      # French: c'est, j'ai, qu'on, d'être
PROFANITY = set("""ass asses asshole assholes bitch bitches bitchin cock cocks cunt cunts dick dicks fag fags faggot faggots
hoe hoes nigga niggas nigger niggers pussy pussies retard retarded slut sluts whore whores
puta putas puto putos mierda verga coño pendejo pendeja cabrón cabron caralho porra merda putain merde scheiße""".split())
PROFANE_PREFIX = ("fuck", "motherf", "shit", "bullshit")
NO_SPACES = re.compile(r"[぀-ヿ㐀-鿿豈-﫿฀-๿]")   # Chinese, Japanese, Thai


def stopwords():
    with open(STOPWORDS_FILE, encoding="utf-8") as f:
        return {w.strip() for w in f if w.strip() and not w.startswith("#")} | STOP | FILLER


def clean_clouds(raw):
    """Drop words that say nothing about what songs are about.

    - stopwords in 14 languages (data/stopwords.txt): the run step only knew English,
      so German, French, Portuguese... clouds were full of "und", "pas", "mais"
    - the artist's own name ("daddy", "yankee"), unless it is a common lyric word
    - Chinese, Japanese and Thai: no spaces between words, so a "word" was a whole line
    - profanity and slurs
    The run step uses the same filter before picking the top words, so a rerun keeps TOP_WORDS.
    """
    stop = stopwords()
    used_by = collections.Counter(w for d in raw.values() for w, _, _ in d["w"])
    common = NAME_COMMON * len(raw)
    out, dropped = {}, 0
    for artist, d in raw.items():
        name = {t for t in WORD.findall(artist.lower().replace("’", "'"))}
        keep = [x for x in d["w"]
                if x[0] not in stop and ELISION.sub("", x[0]) not in stop
                and not (x[0] in name and used_by[x[0]] < common)
                and not NO_SPACES.search(x[0])
                and x[0] not in PROFANITY and not x[0].startswith(PROFANE_PREFIX)]
        if len(keep) < MIN_CLOUD_WORDS:
            dropped += 1
            continue
        out[artist] = {**d, "w": keep}
    return out, dropped


def merge(_args):
    files = sorted(glob.glob(os.path.join(PARTS, "part-*-of-*.json")))
    if not files:
        raise SystemExit(f"No part files in {os.path.relpath(PARTS, ROOT)}")
    parts = [json.load(open(f, encoding="utf-8")) for f in files]
    ofs = {p["of"] for p in parts}
    if len(ofs) != 1:
        raise SystemExit(f"Part files were made with different --of values: {sorted(ofs)}. Keep one set.")
    of = ofs.pop()
    have = {p["part"] for p in parts}
    missing = sorted(set(range(1, of + 1)) - have)
    raw = {}
    for p in parts:
        raw.update(p["words"])
    data, dropped = clean_clouds(raw)
    data = dict(sorted(data.items()))
    print(f"Cleaning: {dropped} artists have fewer than {MIN_CLOUD_WORDS} words left and get no cloud.")
    hdr = ("// Generated by data/build_lyrics_words.py. Word counts from song lyrics: the 900-song Kaggle set\n"
           "// (songs.csv) where available, otherwise LRCLIB (lrclib.net). Only counts are stored, not lyrics.\n"
           "// {artist: {n: songs with lyrics, src: [from songs.csv, from LRCLIB], w: [[word, songs using it, times used]]}}\n")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(hdr + "window.LYRICS_WORDS = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"Merged {len(parts)} of {of} parts: {len(data)} artists have a word cloud. Wrote {os.path.relpath(OUT, ROOT)}")
    if missing:
        print(f"WARNING: parts {missing} are missing; those artists show 'not enough lyrics' for now.")
    for p in parts:
        if not p["used_songs_csv"]:
            print(f"Note: part {p['part']} was made without songs.csv.")
        if p["failed"]:
            print(f"Note: part {p['part']} had {p['failed']} songs that could not be reached.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lyrics word counts for the artist profile word cloud.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="download lyrics for one part and count words")
    r.add_argument("--dataset", required=True, help="Kaggle Spotify Tracks Dataset: dataset.csv")
    r.add_argument("--songs", help="Kaggle Spotify Most Popular Songs: songs.csv (optional, for its lyrics)")
    r.add_argument("--part", type=int, default=1, help="which part you run (1, 2, ...)")
    r.add_argument("--of", type=int, default=1, help="how many parts the work is split into")
    sub.add_parser("merge", help="combine all part files into data/lyrics_words.js")
    a = ap.parse_args()
    run(a) if a.cmd == "run" else merge(a)
