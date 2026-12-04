"""Clean the `year` column of the 114k Spotify Tracks Dataset (with years filled in).

Input: dataset_with_year_filled.csv. It is the Kaggle 'Spotify Tracks Dataset'
(maharshipandya, dataset.csv) plus a `year` column. The year is the release year
of the *album* a track was taken from, so a song on a 2022 compilation
("Workout Hits 2023") is dated 2022 even if it came out in 1985.

What this module does (see eda/year_eda.ipynb for why):
  1. One row per track_id. A track listed under several genres keeps all of them
     in `genres`; its audio features, popularity and year are identical across copies.
  2. Groups versions of the same song: same lead artist and same title once
     " - Remastered 2011", "(Live)", "(feat. X)" and similar suffixes are removed.
  3. orig_year = the earliest plausible year among a song's versions. Versions on
     compilation-style albums and impossible years (> 2022, the dataset's
     collection year) are left out when picking it, and so are 2022 tracks with
     popularity <= 5 (re-uploads: see `reupload` below).
  4. Flags rows that should be left out of year analyses: missing year, year after
     2022, no dateable version, broken audio values.

Usage as a module:
    from clean_years import load_tracks, song_table
    tracks = load_tracks("dataset_with_year_filled.csv")   # one row per track_id
    songs  = song_table(tracks)                             # one row per song
Usage as a script (prints the cleaning summary):
    python3 data/clean_years.py path/to/dataset_with_year_filled.csv
"""
import re
import sys

import numpy as np
import pandas as pd

COLLECTED = 2022          # the Kaggle dataset was scraped in 2022
FEATURES = ["danceability", "energy", "loudness", "speechiness", "acousticness",
            "instrumentalness", "liveness", "valence", "tempo"]

# Genre families: the same grouping as build_key_data.py (key wheel page).
GENRE_FAMILIES = {
    "Pop": ["pop", "indie-pop", "power-pop", "synth-pop", "pop-film", "k-pop", "j-pop",
            "cantopop", "mandopop", "j-idol", "british", "swedish", "french", "german"],
    "Hip-hop & R&B": ["hip-hop", "r-n-b", "soul", "funk", "groove", "gospel"],
    "Rock": ["rock", "alt-rock", "alternative", "indie", "hard-rock", "psych-rock", "grunge",
             "j-rock", "rock-n-roll", "rockabilly", "guitar", "emo", "goth"],
    "Metal & punk": ["metal", "heavy-metal", "black-metal", "death-metal", "metalcore",
                     "grindcore", "hardcore", "punk", "punk-rock", "industrial"],
    "Electronic": ["edm", "electronic", "electro", "house", "deep-house", "progressive-house",
                   "chicago-house", "techno", "detroit-techno", "minimal-techno", "trance",
                   "dubstep", "drum-and-bass", "breakbeat", "hardstyle", "garage", "idm",
                   "club", "dance", "j-dance", "disco", "trip-hop"],
    "Latin": ["latin", "latino", "reggaeton", "salsa", "samba", "pagode", "sertanejo", "forro",
              "mpb", "brazil", "tango", "spanish"],
    "Country & folk": ["country", "honky-tonk", "bluegrass", "folk", "acoustic",
                       "singer-songwriter", "songwriter"],
    "Jazz & blues": ["jazz", "blues", "ska", "reggae", "dub", "dancehall", "afrobeat"],
    "Classical & calm": ["classical", "opera", "piano", "ambient", "new-age", "sleep", "study",
                         "chill", "show-tunes"],
}
FAMILY_OF = {g: f for f, gs in GENRE_FAMILIES.items() for g in gs}

# Album names that mark compilations, playlists and "hits" re-releases.
COMPILATION = re.compile(
    r"\bhits?\b|workout|\bbest of\b|greatest|\btop \d|\bnow that|essentials|classics|"
    r"playlist|\bmix(?:tape)?\b.*\b(?:19|20)\d\d\b|\b(?:19|20)\d\d\b.*\b(?:hits|songs|mix)\b|"
    r"\b(?:19|20)\d0'?s\b|\b[5-9]0'?s\b|anthems|party|summer|fitness|running|gym|"
    r"\bvol(?:ume)?\.? ?\d|compilation|collection|perfect soundtrack|brandneu|upbeat pop|"
    r"oldies|throwback|love songs|chill|relax|sleep|study|focus|music for",
    re.I)

# Title suffixes that name a version, not a different song.
_DASH_SUFFIX = re.compile(r"\s+-\s+.*$")
_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


def song_key(title: str) -> str:
    t = _DASH_SUFFIX.sub("", str(title))
    t = _BRACKETS.sub("", t)
    t = re.sub(r"[^\w\s]", "", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def load_tracks(path: str) -> pd.DataFrame:
    """One row per track_id, with flags and orig_year."""
    raw = pd.read_csv(path, index_col=0)
    raw = raw.dropna(subset=["track_name", "artists"])
    genres = raw.groupby("track_id").track_genre.agg(lambda g: sorted(set(g)))
    t = raw.drop_duplicates("track_id").drop(columns="track_genre").set_index("track_id")
    t["genres"] = genres
    t["n_genres"] = t.genres.str.len()
    t["families"] = t.genres.map(lambda gs: sorted({FAMILY_OF[g] for g in gs if g in FAMILY_OF}))
    t["lead_artist"] = t.artists.str.split(";").str[0].str.strip()
    t["song_id"] = t.lead_artist.str.lower() + "|" + t.track_name.map(song_key)
    t["compilation"] = t.album_name.fillna("").str.contains(COMPILATION)
    t["year_impossible"] = t.year.isna() | (t.year > COLLECTED)
    # Re-uploads: in every year up to 2021, 2-5% of tracks have popularity <= 5;
    # among tracks dated 2022 it is 51%. A track on a 2022 album that almost
    # nobody plays is a copy of an older recording, so its date is not used.
    t["reupload"] = (t.year == COLLECTED) & (t.popularity <= 5)
    t["bad_audio"] = (t.tempo == 0) | (t.time_signature == 0) | (t.duration_ms < 30_000)

    usable = t.year.where(~t.year_impossible & ~t.compilation & ~t.reupload)
    t["orig_year"] = usable.groupby(t.song_id).transform("min")
    t["year_source"] = np.select(
        [t.orig_year.isna(), t.orig_year < t.year],
        ["none", "earlier version"], default="own album")
    t["year"] = t.year.astype("Int64")
    t["orig_year"] = t.orig_year.astype("Int64")
    t["decade"] = (t.orig_year // 10 * 10).astype("Int64")
    return t.reset_index()


def song_table(tracks: pd.DataFrame) -> pd.DataFrame:
    """One row per song: its most popular version (features, popularity) with
    the song's orig_year. Leaves out songs with no usable year or broken audio."""
    ok = tracks[tracks.orig_year.notna() & ~tracks.bad_audio]
    s = (ok.sort_values(["popularity", "year"], ascending=[False, True])
           .drop_duplicates("song_id").copy())
    s["n_versions"] = s.song_id.map(tracks.song_id.value_counts())
    # popularity percentile among songs from the same year: the 0-100 score
    # rewards recent streams, so compare songs within their own year
    s["pop_pct_in_year"] = s.groupby("orig_year").popularity.rank(pct=True)
    return s.reset_index(drop=True)


def all_songs(tracks: pd.DataFrame) -> pd.DataFrame:
    """One row per song, for the site: its most popular version, the genres of all
    its versions, and orig_year (missing when no version has a usable date).
    Only broken audio is left out, so search can find every song."""
    ok = tracks[~tracks.bad_audio]
    genres = ok.groupby("song_id").genres.agg(lambda gs: sorted({g for lst in gs for g in lst}))
    s = (ok.sort_values(["popularity", "year"], ascending=[False, True])
           .drop_duplicates("song_id").copy())
    s["genres"] = s.song_id.map(genres)
    s["families"] = s.genres.map(lambda gs: sorted({FAMILY_OF[g] for g in gs if g in FAMILY_OF}))
    return s.reset_index(drop=True)


def summary(path: str) -> pd.DataFrame:
    raw = pd.read_csv(path, index_col=0)
    t = load_tracks(path)
    s = song_table(t)
    rows = [
        ("rows in the CSV", len(raw)),
        ("unique tracks (track_id)", len(t)),
        ("  year missing or after 2022", int(t.year_impossible.sum())),
        ("  on a compilation-style album", int(t.compilation.sum())),
        ("  dated 2022 with popularity <= 5 (re-upload)", int(t.reupload.sum())),
        ("  broken audio (tempo 0, time signature 0, < 30 s)", int(t.bad_audio.sum())),
        ("  dated by an earlier version of the song", int((t.year_source == "earlier version").sum())),
        ("  no usable year (every version is a compilation, re-upload or impossible)", int((t.year_source == "none").sum())),
        ("unique songs (lead artist + title)", t.song_id.nunique()),
        ("songs kept for year analysis", len(s)),
        ("  of which popularity >= 50", int((s.popularity >= 50).sum())),
        ("tracks dated 2022, before cleaning", int((t.year == COLLECTED).sum())),
        ("songs dated 2022, after cleaning", int((s.orig_year == COLLECTED).sum())),
    ]
    return pd.DataFrame(rows, columns=["step", "count"])


if __name__ == "__main__":
    print(summary(sys.argv[1]).to_string(index=False))
