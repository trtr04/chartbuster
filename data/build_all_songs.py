"""Build data/all_songs.js for the Style Explorer from the 114k Spotify Tracks Dataset.

Usage:  python3 data/build_all_songs.py path/to/dataset_with_year_filled.csv

One row per song (versions and compilation copies merged by data/clean_years.py),
real Spotify values (not rescaled):
  window.SONG_DATA = [[title, artists, year, mood, energy, dance, acoustic, bpm,
                       popularity, family, genre, trackId,
                       speechiness, instrumentalness, loudness, explicit, region, labels], ...]
  mood (valence), energy, danceability, acousticness: Spotify's 0-1 score x 100
  bpm: tempo in beats per minute;  popularity: Spotify's 0-100 score (2022)
  year: cleaned release year (orig_year), or null when no version has a usable date
  family: index into window.SONG_FAMILIES (genre families, as on the key wheel)
  genre: index into window.SONG_GENRES (Spotify's genre label, the most specific one)
  speechiness, instrumentalness: Spotify's 0-1 score x 100 (rap/spoken vs. sung; instrumental vs. vocal)
  loudness: decibels, rounded (about -60 to 0);  explicit: 1 or 0
  labels: every (cleaned) genre label of the song, as indexes into window.SONG_GENRES; `genre`
          above is the rarest of these. The Style Explorer uses them to tell whether two songs
          share a genre (e.g. "dance" + "pop" and plain "pop" do).
  region: index into window.SONG_REGIONS, a rough language/market hint taken from Spotify's
          regional genre labels (e.g. pop-film, k-pop, latin); 0 = none (mostly English-language,
          and every instrumental song). REGION_OF_LABEL lists which labels count and why.
          Many regional songs carry only "pop" or "hip-hop" (e.g. most Punjabi pop), so a song
          without a regional label is also checked, in this order:
            1. text_region(): its title/album/artists are written in Indic, Korean or Japanese
               script, or the title/album uses common Hindi/Punjabi words (HINDI_PUNJABI_WORDS);
            2. its lead artist's region: the region at least a third of the lead artist's songs
               carry (or two songs with Hindi/Punjabi titles), SOUTH_ASIAN_ARTISTS (a hand-checked
               list), or the region of the artists they mostly work with;
            3. featured artists, only when the lead artist has too few songs to tell, so
               "Left and Right" (Charlie Puth feat. BTS) stays unlabelled.

The source's genre labels are search results, not Spotify's artist genres, so some are wrong.
clean_kpop() fixes the worst case: "k-pop" also holds ~400 Indian film songs and some US rap.
Sorted by popularity, most popular first.
"""
import collections
import re
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from clean_years import GENRE_FAMILIES, FAMILY_OF, load_tracks, all_songs  # noqa: E402

FAMILIES = list(GENRE_FAMILIES) + ["Other"]

# Regional genre labels -> region. Used only as a "same language" hint for recommendations.
# Left out on purpose, after checking each label's top artists: "j-dance" (Jamaican dancehall:
# Vybz Kartel, Popcaan), "german" (mostly Hans Zimmer, Bach, Zedd, Robin Schulz). "malay" is
# mostly Malayalam film music (Sujatha, K. S. Harisankar), so it counts as South Asian.
REGION_OF_LABEL = {
    "indian": "South Asian", "pop-film": "South Asian", "malay": "South Asian",
    "k-pop": "Korean",
    "j-pop": "Japanese", "j-rock": "Japanese", "j-idol": "Japanese", "anime": "Japanese",
    "cantopop": "Chinese", "mandopop": "Chinese",
    "latin": "Latin", "latino": "Latin", "reggaeton": "Latin", "salsa": "Latin", "tango": "Latin", "spanish": "Latin",
    "brazil": "Brazilian", "mpb": "Brazilian", "sertanejo": "Brazilian", "forro": "Brazilian",
    "pagode": "Brazilian", "samba": "Brazilian",
    "french": "French", "swedish": "Swedish",
    "turkish": "Turkish", "iranian": "Iranian",
}
# Lead artists whose regional labels are wrong (the "j-pop" search also returned Western jazz).
NOT_REGIONAL = {"Norah Jones", "Jamie Cullum", "Michael Bublé", "Gregory Porter", "Jack Jones",
                "Diana Krall", "Fetty Wap", "Sertab Erener", "Reginaldo Rossi"}
PARTNER_SHARE = 0.4             # see the collaborator rule in main(); 1/3 let Tom Walker turn German
# Well-known Indian/Pakistani artists (mostly Punjabi pop and Indian hip-hop) whose songs carry
# only "pop"/"hip-hop" labels and English titles, so nothing in the source marks them. Checked by
# hand; the collaborator rule in main() spreads the region from them to the artists they work with.
SOUTH_ASIAN_ARTISTS = {
    "AP Dhillon", "Gurinder Gill", "Shinda Kahlon", "Sidhu Moose Wala", "Sunny Malton", "Karan Aujla",
    "King", "DIVINE", "MC STAN", "Raftaar", "Emiway Bantai", "KR$NA", "Seedhe Maut", "Ikka",
    "Badshah", "Yo Yo Honey Singh", "Diljit Dosanjh", "Guru Randhawa", "Bohemia", "Imran Khan",
    "Jordan Sandhu", "Tegi Pannu", "Jass Manak", "Shubh", "Prem Dhillon", "Amrit Maan", "The PropheC",
    "Garry Sandhu", "Jasmine Sandlas", "Gur Sidhu", "Kaptaan", "Baani Sandhu", "Arjan Dhillon",
    "Harnoor", "Chani Nattan", "Vicky", "Tyson Sidhu", "Zack Knight", "Akhil", "Aditya A",
    "Manan Bhardwaj", "Dino James", "Talwiinder", "Bilal Saeed", "Young Stunners", "Hasan Raheem",
    "Asim Azhar", "Atif Aslam", "Yohani", "Stephen Zechariah", "Nucleya", "Ritviz", "Prateek Kuhad",
    "Anuv Jain",
}
INSTRUMENTAL = 0.5              # songs at least this instrumental have no language, so no region
REGIONS = ["", *sorted(set(REGION_OF_LABEL.values()))]

SOUTH_ASIAN_LABELS = {"indian", "pop-film"}
# Common romanised Hindi/Punjabi/Urdu words in song titles. Checked by hand against the matches:
# almost all are Indian or Pakistani songs (a few are electronic tracks that sample one). "mera" and
# "meri" are left out: they are also Spanish and Finnish words.
HINDI_PUNJABI_WORDS = set("""
tera teri tere dil ishq pyaar pyar jaan yaar yaara sajna sajni mahi mainu tainu kudi kudiye
munda munde zindagi mohabbat tujhe mujhe tujhko mujhko humko nahi nahin hain hoon kyun kaise kabhi
sapne aankhein ankhiyan dilbar raataan lambiyan mitti chann soniye sohniye jind jatt jatti yaariyan
gallan kithe balle naina nainon bulleya channa dholna kaun hua hoke laung lachi
""".split())
SCRIPT_REGION = [(re.compile(r"[\u0900-\u0DFF]"), "South Asian"),     # Devanagari, Gurmukhi, Tamil, ...
                 (re.compile(r"[\uAC00-\uD7AF]"), "Korean"),           # Hangul
                 (re.compile(r"[\u3040-\u30FF]"), "Japanese")]         # kana (kanji alone could be Chinese)
KIDS_LABELS = {"children", "kids"}     # children's music goes to "Other", whatever else it is labelled
# k-pop mistakes the rule in clean_kpop() cannot see (no other Indian label), checked by hand:
# artist -> label to use instead (None = just drop "k-pop")
KPOP_FIXES = {"Jack Harlow": None, "Vidyasagar": "pop-film", "T. M. Soundararajan": "pop-film", "All Ok": "pop-film"}
ARTIST_REGION_SHARE = 1 / 3     # share of an artist's songs that must carry a region for it to be theirs
KNOWN_ARTIST_SONGS = 3          # a lead artist with this many songs and no region is non-regional


def credits(artists):
    return [x.strip() for x in artists.split(";") if x.strip()]


def text_region(title, album, artists):
    """A region read from the song's text, or "" (see the region notes at the top)."""
    for rx, region in SCRIPT_REGION:
        if rx.search(f"{title} {album} {artists}"):
            return region
    words = set(re.findall(r"\w+", f"{title} {album}".lower()))
    return "South Asian" if words & HINDI_PUNJABI_WORDS else ""


def clean_kpop(songs):
    """In the source, "k-pop" was filled by a search that also returned Indian film music
    (46% of the label) and a few US artists. Relabel k-pop songs whose artists also have Indian
    labels as "pop-film", and apply KPOP_FIXES. Returns the cleaned genre lists."""
    sa_artist = {x for a, gs in zip(songs.artists, songs.genres) if set(gs) & SOUTH_ASIAN_LABELS for x in credits(a)}
    other = collections.defaultdict(collections.Counter)      # artist -> their non-k-pop labels
    for a, gs in zip(songs.artists, songs.genres):
        for x in credits(a):
            other[x].update(g for g in gs if g != "k-pop")
    out = []
    for a, gs in zip(songs.artists, songs.genres):
        cs = credits(a)
        fix = next((x for x in cs if x in KPOP_FIXES), None)
        if "k-pop" in gs and (fix or any(x in sa_artist for x in cs)):
            new = set(gs) - {"k-pop"}
            repl = KPOP_FIXES[fix] if fix else "pop-film"
            if repl:
                new.add(repl)
            if not new:                                      # e.g. a Jack Harlow song labelled only k-pop
                new = {other[cs[0]].most_common(1)[0][0]} if other[cs[0]] else {"pop"}
            gs = sorted(new)
        out.append(gs)
    return out


def main(src, out=os.path.join(HERE, "all_songs.js")):
    songs = all_songs(load_tracks(src)).sort_values("popularity", ascending=False)
    songs["genres"] = clean_kpop(songs)
    genre_count = collections.Counter(g for gs in songs.genres for g in gs)
    genres = sorted(genre_count)
    gi = {g: i for i, g in enumerate(genres)}

    def family(gs):
        if set(gs) & KIDS_LABELS:            # Peppa Pig is also labelled "british"; keep it out of Pop
            return FAMILIES.index("Other")
        fams = collections.Counter(FAMILY_OF[g] for g in gs if g in FAMILY_OF)
        if not fams:
            return FAMILIES.index("Other")
        return FAMILIES.index(max(fams, key=lambda f: (fams[f], -FAMILIES.index(f))))

    def genre(gs):                       # the rarest label is usually the most specific
        return gi[min(gs, key=lambda g: (genre_count[g], g))]

    def region_of(gs):
        rs = collections.Counter(REGION_OF_LABEL[g] for g in gs if g in REGION_OF_LABEL)
        return max(rs, key=lambda r: (rs[r], r)) if rs else ""

    # Each song's own region: its regional label, else what its text says.
    label = [("" if credits(a)[0] in NOT_REGIONAL else region_of(gs)) for a, gs in zip(songs.artists, songs.genres)]
    seed = [lab or text_region(t, al, a)
            for lab, t, al, a in zip(label, songs.track_name, songs.album_name, songs.artists)]
    from_text = [bool(r) and not lab for r, lab in zip(seed, label)]

    # An artist's region: the region at least ARTIST_REGION_SHARE of their songs carry
    # (so one Latin collaboration does not make Ed Sheeran "Latin").
    n_songs = collections.Counter()
    by_artist = collections.defaultdict(collections.Counter)
    by_text = collections.defaultdict(collections.Counter)    # the same, from text cues only
    for a, r, txt in zip(songs.artists, seed, from_text):
        cs = credits(a)
        for x in cs:
            n_songs[x] += 1
            if r:
                by_artist[x][r] += 1
                if txt:
                    by_text[x][r] += 1
    artist_region = {}
    for x, rs in by_artist.items():
        top, n = max(rs.items(), key=lambda kv: (kv[1], kv[0]))
        # one song is enough only when the text says so (a single genre label is often a stray)
        if (n >= 2 or by_text[x][top]) and n / n_songs[x] >= ARTIST_REGION_SHARE:
            artist_region[x] = top
        # Text cues are precise, so two songs titled in Hindi/Punjabi (or written in a script) are
        # enough when nothing points elsewhere: AP Dhillon has only 4 such titles out of 28 songs.
        elif len(rs) == 1 and by_text[x][top] >= 2:
            artist_region[x] = top
    artist_region.update((x, "South Asian") for x in SOUTH_ASIAN_ARTISTS)
    # Artists with no region of their own take the region of the artists they mostly work with:
    # at least two songs, and PARTNER_SHARE of their songs, in that region or made with artists of it, and no
    # other region more often. Unknown partners are ignored. Repeated so it can spread along
    # chains (Jasmine Sandlas -> Gur Sidhu). Charlie Puth (1 of 24 songs with BTS) stays unlabelled.
    song_credits = [credits(a) for a in songs.artists]
    by_partner = collections.defaultdict(list)
    for i, cs in enumerate(song_credits):
        for x in cs:
            by_partner[x].append(i)
    for _ in range(4):
        found = {}
        for x, idx in by_partner.items():
            if x in artist_region:
                continue
            with_partner, votes = collections.Counter(), collections.Counter()
            for i in idx:                     # songs that are, or are made with artists of, a region
                rs = {artist_region[y] for y in song_credits[i] if y != x and y in artist_region}
                with_partner.update(rs)
                votes.update(rs | ({seed[i]} if seed[i] else set()))
            votes = collections.Counter({r: c for r, c in votes.items() if with_partner[r]})  # own labels alone are not enough
            if votes:
                (top, c), *rest = votes.most_common(2)
                if c >= 2 and c / n_songs[x] >= PARTNER_SHARE and (not rest or rest[0][1] < c):
                    found[x] = top
        if not found:
            break
        artist_region.update(found)

    def region(r, own):
        cs = credits(r.artists)
        lead = cs[0]
        if float(r.instrumentalness) >= INSTRUMENTAL or lead in NOT_REGIONAL:
            return 0
        if own and lead in artist_region and region_of(r.genres):   # a stray label (RADWIMPS tagged k-pop) gives way
            own = artist_region[lead]
        if not own:
            if lead in artist_region:
                own = artist_region[lead]
            elif n_songs[lead] < KNOWN_ARTIST_SONGS:  # lead artist too little known: ask the others
                votes = collections.Counter(artist_region[x] for x in cs[1:] if x in artist_region)
                own = max(votes, key=lambda k: (votes[k], k)) if votes else ""
        return REGIONS.index(own)

    pct = lambda v: round(float(v) * 100)
    rows = [[r.track_name, r.artists.replace(";", ", "), None if pd.isna(r.orig_year) else int(r.orig_year),
             pct(r.valence), pct(r.energy), pct(r.danceability), pct(r.acousticness), round(float(r.tempo)),
             int(r.popularity), family(r.genres), genre(r.genres), r.track_id,
             pct(r.speechiness), pct(r.instrumentalness), round(float(r.loudness)), int(bool(r.explicit)), region(r, own),
             [gi[g] for g in r.genres]]
            for r, own in zip(songs.itertuples(), seed)]
    hdr = ("// Source: Kaggle 'Spotify Tracks Dataset' (maharshipandya) with release years, one row per song.\n"
           "// Generated by data/build_all_songs.py; see that file for the fields. Real Spotify values, not rescaled.\n")
    with open(out, "w", encoding="utf-8") as f:
        f.write(hdr)
        f.write("window.SONG_FAMILIES = " + json.dumps(FAMILIES) + ";\n")
        f.write("window.SONG_GENRES = " + json.dumps(genres) + ";\n")
        f.write("window.SONG_REGIONS = " + json.dumps(REGIONS) + ";\n")
        f.write("window.SONG_DATA = " + json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n[") + ";\n")
    fam = collections.Counter(FAMILIES[r[9]] for r in rows)
    print(f"{len(rows)} songs ({sum(r[2] is None for r in rows)} without a year); "
          f"{os.path.getsize(out) / 1e6:.1f} MB; families: {dict(fam.most_common())}")
    reg = collections.Counter(REGIONS[r[16]] or "(none)" for r in rows)
    print(f"regions: {dict(reg.most_common())}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
