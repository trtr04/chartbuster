# Data cleaning

This document describes, step by step, how the two datasets behind the site are cleaned and prepared:

| | Dataset | Raw size | Cleaning code | Used by |
|---|---|---|---|---|
| **A** | Kaggle *Spotify Tracks Dataset* (maharshipandya), with a `year` column added: `dataset_with_year_filled.csv` | 114,000 rows, 21 columns | [`clean_years.py`](clean_years.py), analysis in [`../eda/year_eda.ipynb`](../eda/year_eda.ipynb) | Year analysis (EDA); planned: ridgelines by decade, time-series view |
| **B** | Kaggle *Spotify Most Popular Songs Dataset* (rishabhpancholi1302): `songs.csv` | 900 rows | [`build_data.py`](https://github.com/trtr04/chartbuster/blob/9353a679bea735d4e2f69c18ef043ee7b7ccb327/data/build_data.py) (removed in a9cc189) | Style Explorer (`spotify_songs.js`, since replaced by `all_songs.js`), 900-song ridgelines |

Dataset A needed real cleaning, mainly because its `year` column does not mean what it seems to mean. Dataset B is already clean; its script only trims and reformats it.

All counts below come from running the code on the actual files (December 2026). The raw CSVs are git-ignored; see the [README](../README.md#data) for where to get them.

---

## Dataset A: Spotify Tracks Dataset with release years

### A.0 What the raw file looks like

Columns: `track_id, artists, album_name, track_name, popularity, duration_ms, explicit, danceability, energy, key, loudness, mode, speechiness, acousticness, instrumentalness, liveness, valence, tempo, time_signature, track_genre, year` (plus an unnamed index column, read with `index_col=0`).

Problems found during the EDA (sections 1–2 of the notebook):

| Problem | Size | How it is handled |
|---|---|---|
| A track appears once per genre it is listed under | 114,000 rows, but 89,741 unique `track_id`s (24,259 repeated rows) | Step A.2 |
| Missing `track_name`, `artists` and `album_name` | 1 row (`track_id 1kR4gIb7nGxHPI3D2ifs59`, k-pop) | Step A.1 |
| Missing `year` | 7 tracks | Step A.6 |
| `year` after 2022, although the data was collected in 2022 (max 2026) | 392 tracks | Step A.6 |
| `year` is the release year of the **album**, not the song: old songs on new compilations are dated 2022 | 2022 has 19,572 tracks, 2.5× as many as 2021 | Steps A.4–A.9 |
| Broken audio analysis: tempo 0, time signature 0, very short tracks | 174 tracks | Step A.10 |
| Popularity reflects plays around 2022, so it is not comparable across release years | all | Step A.12 |

What is **not** a problem: a track's audio features, popularity and year are identical across its repeated genre rows (checked: 0 tracks have different years between copies), so collapsing them loses nothing. The features are in real units (tempo in BPM, loudness in dB), not min-max scaled like dataset B.

### Evidence that `year` is the album's year

From section 2 of the notebook:

- *Take On Me* (a-ha) appears with 1985 on *Hunting High and Low* (popularity 85), and again on an album called *80's*, dated 2022, with popularity 0.
- *Mr. Brightside* (The Killers) appears on *Hot Fuss* (2004) and on *Workout Hits 2023* and *Rock Workout 2023*, both dated 2022, both with popularity 2.
- The share of tracks with popularity ≤ 5 is 2–5% in every year up to 2021 (2021: 1.7%) and **50.7% in 2022**.
- Median popularity of tracks dated 2022 is 4; for all other years it is 36.

So most of the 2022 spike is old songs re-released on compilations and playlist-style albums that hardly anyone plays. Left in, they would make every trend jump in 2022 and make 2022 look like the year of 1980s synth-pop.

### Pipeline overview

```
114,000 rows
  │ A.1 drop rows with no title/artist                   → 113,999 rows
  │ A.2 one row per track_id, genres kept as a list      → 89,740 tracks
  │ A.3 lead artist, genre families
  │ A.4 song_id: group versions of the same song         → 77,440 songs
  │ A.5–A.8 flag dates we don't trust
  │ A.9 orig_year = earliest trusted year of the song    → 68,501 songs with a year
  │ A.10 flag broken audio
  │ A.11 keep one version per song (song_table)          → 68,408 songs
  │ A.12 popularity percentile within release year
  ▼
68,408 songs (18,676 with popularity ≥ 50)
```

Two functions do all of this:

```python
from clean_years import load_tracks, song_table
tracks = load_tracks("dataset_with_year_filled.csv")  # A.1–A.10: one row per track_id, with flags
songs  = song_table(tracks)                            # A.11–A.12: one row per song, ready for year analysis
```

`python3 data/clean_years.py path/to/dataset_with_year_filled.csv` prints the counts for each step.

Nothing is deleted in `load_tracks()` except the one empty row: problems are recorded as boolean **flag columns** so that any analysis can see what was excluded and why. Rows are only removed in `song_table()`.

---

### A.1 Drop rows with no title or artist

```python
raw = raw.dropna(subset=["track_name", "artists"])
```

One row has no `track_name`, `artists` or `album_name`. It cannot be grouped with other versions of a song (A.4), so it is dropped. **114,000 → 113,999 rows** (89,741 → 89,740 tracks).

### A.2 One row per track, keeping every genre

```python
genres = raw.groupby("track_id").track_genre.agg(lambda g: sorted(set(g)))
t = raw.drop_duplicates("track_id").drop(columns="track_genre").set_index("track_id")
t["genres"] = genres
t["n_genres"] = t.genres.str.len()
```

The dataset was built by collecting about 1,000 tracks for each of 114 genres, so a track found under several genres is repeated. Counting rows would count those tracks several times in every year total and median.

- The first copy of each `track_id` is kept (all copies are identical apart from `track_genre`).
- Every genre the track was listed under is kept in a sorted list, `genres`, and `n_genres` counts them.
- **113,999 rows → 89,740 tracks.** 73,441 tracks have one genre, 11,424 have two, 2,955 have three, and one track has nine.

### A.3 Lead artist and genre families

```python
t["families"]    = t.genres.map(lambda gs: sorted({FAMILY_OF[g] for g in gs if g in FAMILY_OF}))
t["lead_artist"] = t.artists.str.split(";").str[0].str.strip()
```

- **Genre families.** The 114 genres are mapped into nine families (Pop, Hip-hop & R&B, Rock, Metal & punk, Electronic, Latin, Country & folk, Jazz & blues, Classical & calm). The mapping (`GENRE_FAMILIES`) is copied from `build_key_data.py`, so the key wheel and the year analysis group genres the same way. A track gets every family that any of its genres belongs to.
  14 genres are deliberately left without a family because they describe a language, mood or audience rather than a sound: `anime, children, comedy, disney, happy, indian, iranian, kids, malay, party, romance, sad, turkish, world-music`. 11,857 tracks have only such genres; they have an empty `families` list but stay in the data.
- **Lead artist.** `artists` lists every credited artist separated by `;` (e.g. `Shakira;Wyclef Jean`). The first one is the lead artist, used to identify the song in A.4.

### A.4 Group versions of the same song (`song_id`)

```python
_DASH_SUFFIX = re.compile(r"\s+-\s+.*$")             # " - Remastered 2011", " - Live", " - Radio Edit"
_BRACKETS    = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")  # "(feat. X)", "(Live)", "[Remix]"

def song_key(title):
    t = _DASH_SUFFIX.sub("", str(title))       # 1. cut everything after " - "
    t = _BRACKETS.sub("", t)                   # 2. remove (...) and [...]
    t = re.sub(r"[^\w\s]", "", t.lower())      # 3. lower case, drop punctuation
    return re.sub(r"\s+", " ", t).strip()      # 4. collapse whitespace

t["song_id"] = t.lead_artist.str.lower() + "|" + t.track_name.map(song_key)
```

The same recording often appears several times: original album, deluxe edition, remaster, live album, compilation. To date a song by its *first* release, these versions have to be recognised as one song. `song_id` = lower-cased lead artist + `|` + normalised title.

Examples:

| `track_name` | `song_key` |
|---|---|
| `Hotel California - 2013 Remaster` | `hotel california` |
| `Don't Stop Me Now - Remastered 2011` | `dont stop me now` |
| `Bohemian Rhapsody - Live Aid` | `bohemian rhapsody` |
| `Shape of You (feat. X) [Live]` | `shape of you` |

Result: **89,740 tracks → 77,440 songs**. 6,960 songs have more than one version (19,260 tracks between them); the most is 54 versions of Brenda Lee's *Rockin' Around the Christmas Tree*.

Choices and their trade-offs:
- The **lead artist** is part of the key, so covers by other artists stay separate songs (Weezer's *Africa* is not dated by Toto's).
- Removing everything in brackets or after " - " also merges **remixes** with the original (e.g. *Goosebumps - Remix* is grouped with Travis Scott's *Goosebumps*). For dating this is what we want: the song dates from the original.
- Two different songs by the same artist whose titles differ only in a bracketed part would be merged. This is rare and was not seen in the spot checks.

### A.5 Flag compilation-style albums

```python
COMPILATION = re.compile(
    r"\bhits?\b|workout|\bbest of\b|greatest|\btop \d|\bnow that|essentials|classics|"
    r"playlist|\bmix(?:tape)?\b.*\b(?:19|20)\d\d\b|\b(?:19|20)\d\d\b.*\b(?:hits|songs|mix)\b|"
    r"\b(?:19|20)\d0'?s\b|\b[5-9]0'?s\b|anthems|party|summer|fitness|running|gym|"
    r"\bvol(?:ume)?\.? ?\d|compilation|collection|perfect soundtrack|brandneu|upbeat pop|"
    r"oldies|throwback|love songs|chill|relax|sleep|study|focus|music for",
    re.I)
t["compilation"] = t.album_name.fillna("").str.contains(COMPILATION)
```

A compilation's year is when the compilation came out, not when the song did. The pattern (case-insensitive) looks for words typical of compilation and playlist album names:

| Kind | Patterns | Example album names |
|---|---|---|
| Hits and best-ofs | `hit(s)`, `best of`, `greatest`, `top <n>`, `now that`, `essentials`, `classics`, `collection`, `compilation`, `anthems` | *Greatest Hits*, *Mega Hits Autumn/Fall 2022*, *The Ultimate Collection* |
| Decades | `1980s`, `80's`, `70s` … | *80's*, *Best 70s Rock Tunes*, *On air 70's Hits* |
| Year + list words | `mix … 2022`, `2022 … hits/songs/mix` | *Christmas Best Hits 2022* |
| Activity and mood playlists | `workout`, `fitness`, `running`, `gym`, `party`, `summer`, `chill`, `relax`, `sleep`, `study`, `focus`, `music for`, `love songs`, `oldies`, `throwback`, `upbeat pop`, `brandneu` | *Workout Hits 2023*, *Halloween Party 2022*, *Weihnachten Playlist* |
| Numbered series | `vol 3`, `volume 2` | *The Best Of Earth, Wind & Fire Vol. 1* |

**8,795 tracks** are flagged. Their median album year is 2020.

Known false positives: some ordinary studio albums match too, for example *WHEN WE ALL FALL ASLEEP, WHERE DO WE GO?* ("sleep"), *The Midsummer Station* ("summer"), *Oral Fixation, Vol. 2* ("vol 2") and singles such as *Quevedo: Bzrp Music Sessions, Vol. 52*. This only matters when **every** version of a song is flagged (see A.9 and the limitations section).

### A.6 Flag impossible years

```python
COLLECTED = 2022
t["year_impossible"] = t.year.isna() | (t.year > COLLECTED)
```

The dataset was collected from Spotify in 2022, so a release year after 2022 cannot be right. **399 tracks** are flagged: 7 with no year and 392 with years 2023–2026. Very old years (the earliest is 1905) are not flagged: they are rare (104 tracks before 1950 keep a year) and analyses start at 1960 anyway.

### A.7 Flag 2022 re-uploads

```python
t["reupload"] = (t.year == COLLECTED) & (t.popularity <= 5)
```

Compilation names do not catch every re-release; many are uploaded under plain names. The popularity pattern does catch them: across 1990–2021 only 2–5% of tracks per year have popularity ≤ 5, but in 2022 it is 51%. A track on a 2022 album that almost nobody plays is a copy of an older recording, so its date is not trusted.

**9,932 tracks** are flagged. 2,839 of them are also flagged as compilations.

Why ≤ 5 and only 2022: the threshold sits where the normal years are flat at a few percent and 2022 is not; earlier years show no such jump, so the rule is limited to 2022 to avoid removing obscure but genuine older releases. Genuinely new 2022 tracks with very low popularity are also caught; that costs a few true 2022 songs but removes thousands of misdated ones.

### A.8 Which dates are trusted

```python
usable = t.year.where(~t.year_impossible & ~t.compilation & ~t.reupload)
```

A track's year is used only if none of the three flags applies. **15,981 tracks** have a date we don't trust; **73,759** keep a usable date. The tracks themselves are not removed: their audio features are fine, and their song can still be dated by another version (A.9).

### A.9 The song's original year (`orig_year`)

```python
t["orig_year"]   = usable.groupby(t.song_id).transform("min")
t["year_source"] = np.select([t.orig_year.isna(), t.orig_year < t.year],
                             ["none", "earlier version"], default="own album")
t["decade"]      = (t.orig_year // 10 * 10).astype("Int64")
```

`orig_year` is the **earliest trusted year among all versions of the song**, and every version of the song gets it. `year_source` records where it came from:

| `year_source` | Meaning | Tracks |
|---|---|---|
| `own album` | the track's own album year is the earliest trusted year | 71,801 |
| `earlier version` | another version of the song is older (e.g. a 2013 deluxe edition dated by the 2012 original) | 5,811 |
| `none` | every version of the song has an untrusted date | 12,128 |

Examples of `earlier version`: *Another Love* (Tom Odell) on *Long Way Down (Deluxe)*, 2013 → 2012; *Goosebumps - Remix*, 2021 → 2016; *Rude* (MAGIC!), 2014 → 2013.

Of the 12,128 undated tracks, 7,356 are 2022 re-uploads, 6,792 are on compilations (some are both) and 135 only have impossible years. They belong to **8,939 songs**, which are left out of year analyses. That leaves **68,501 songs** with a year.

`decade` is `orig_year` rounded down to the decade (1985 → 1980).

### A.10 Flag broken audio analysis

```python
t["bad_audio"] = (t.tempo == 0) | (t.time_signature == 0) | (t.duration_ms < 30_000)
```

Spotify's analysis failed or does not apply for these tracks: tempo 0 (157 tracks), time signature 0 (162) or shorter than 30 seconds (14), **174 tracks** in total (the conditions overlap). Their audio features would distort medians, so they are excluded in A.11.

### A.11 One row per song (`song_table`)

```python
ok = tracks[tracks.orig_year.notna() & ~tracks.bad_audio]
s = (ok.sort_values(["popularity", "year"], ascending=[False, True])
       .drop_duplicates("song_id").copy())
s["n_versions"] = s.song_id.map(tracks.song_id.value_counts())
```

1. Keep tracks whose song has an `orig_year` and whose audio is not broken.
2. For each song keep **one version**: the most popular one (ties go to the earlier album year). Its audio features and popularity represent the song; the date is the song's `orig_year`, not that version's album year.
3. `n_versions` records how many versions the song has in the data.

Why one row per song: otherwise a song with 54 versions would count 54 times in its year. Why the most popular version: it is the one people actually listen to, and its popularity is the song's real popularity (a compilation copy has popularity near 0).

68,501 songs with a year, minus 93 whose only dated versions have broken audio → **68,408 songs**, 18,676 with popularity ≥ 50.

### A.12 Popularity within the release year

```python
s["pop_pct_in_year"] = s.groupby("orig_year").popularity.rank(pct=True)
```

Spotify's popularity score (0–100) is based on recent plays, here as of 2022. Older songs that are still in the data are mostly classics: the median popularity of 1960s songs is about 55, against about 30 for the 1990s–2000s. So a 1975 song with popularity 60 is far more remarkable than a 2021 song with popularity 60. `pop_pct_in_year` is a song's percentile among songs released in the same year (0–1), which can be compared across years. The notebook's "what goes with popularity" analysis uses it.

### Before and after

| | Before | After |
|---|---|---|
| Unit | 114,000 rows (track × genre) | 68,408 songs |
| Tracks / songs dated 2022 | 19,572 tracks | 7,940 songs, in line with 2021 |
| Years after 2022 | 392 tracks | 0 |
| *Take On Me* | 1985 and 2022 | 1985 |
| *Mr. Brightside* | 2004 and 2022 (×2) | 2004 |
| *Hotel California - 2013 Remaster* | 1976 | 1976 |

Songs per decade after cleaning: 1960s 654, 1970s 1,079, 1980s 2,034, 1990s 5,166, 2000s 11,029, 2010s 27,729, 2020s 20,449. Before 1960 there are only a few hundred songs, so analyses start in 1960 and use decades (5-year bins work from 1990).

### Output columns

`load_tracks()` returns one row per track with the original columns (minus `track_genre`) plus:

| Column | Type | Meaning |
|---|---|---|
| `genres` | list | every genre the track was listed under |
| `n_genres` | int | length of `genres` |
| `families` | list | genre families of those genres (may be empty) |
| `lead_artist` | str | first artist in `artists` |
| `song_id` | str | `lead artist|normalised title` |
| `compilation` | bool | album name looks like a compilation or playlist |
| `year_impossible` | bool | year missing or after 2022 |
| `reupload` | bool | dated 2022 with popularity ≤ 5 |
| `bad_audio` | bool | tempo 0, time signature 0 or under 30 s |
| `year` | Int64 | the album year as given |
| `orig_year` | Int64 | the song's earliest trusted year (missing if none) |
| `year_source` | str | `own album`, `earlier version` or `none` |
| `decade` | Int64 | `orig_year` rounded down to the decade |

`song_table()` returns one row per song with the same columns plus `n_versions` and `pop_pct_in_year`.

### Limitations

1. **Later re-releases with no older version stay misdated.** If the only copy of a 1970s song in the data is a 2009 remaster on an album with a different name, the song is dated 2009. Treat single years as approximate, especially before 1990.
2. **The compilation pattern has false positives.** Words like "summer", "sleep", "party" and "vol 2" also appear in ordinary album titles. When every version of a song is flagged, the song loses its year. 48 songs with popularity ≥ 70 lose their year this way or as re-uploads, including Billie Eilish's *wish you were gay*, Shakira's *Hips Don't Lie*, Slipknot's *Duality* and Owl City's *Good Time*. A stricter pattern (for example, only flagging "summer" or "party" when a year or "hits" is also in the name) would keep them.
3. **The re-upload rule also removes some genuine 2022 releases** that have very low popularity.
4. **Song grouping is text-based.** Titles spelled differently are not merged, and different songs whose titles differ only in brackets are merged.
5. **The sample is not random.** It was collected about 1,000 tracks per genre and leans heavily toward recent music, so compare shares and medians across decades, not counts.

---

## Dataset B: Spotify Most Popular Songs (900 songs)

> Commit a9cc189 removed `build_data.py` and `spotify_songs.js`: the Style Explorer now uses every song in dataset A (`all_songs.js`, built by [`build_all_songs.py`](build_all_songs.py)). The `build_data.py` links point to its last version on GitHub. The lyrics word counts still use `songs.csv`.

Source file: `songs.csv` from Kaggle, 900 tracks, about 20 MB (it includes lyrics, tags and embedding vectors). [`build_data.py`](https://github.com/trtr04/chartbuster/blob/9353a679bea735d4e2f69c18ef043ee7b7ccb327/data/build_data.py) does **no filtering**: every one of the 900 rows is kept, and the output has no duplicate songs (see the checks below). The raw `songs.csv` is not in the repository, so the checks here were run on the output file. What it does is select columns, rescale and reformat them, and write a compact JavaScript file.

```bash
python3 data/build_data.py path/to/songs.csv data/spotify_songs.js
```

### B.1 Read the CSV

```python
rows = list(csv.DictReader(open(src, encoding="utf-8", errors="replace")))
```

Read with the standard `csv` module. `errors="replace"` turns any invalid UTF-8 byte in titles or lyrics into a replacement character instead of crashing.

### B.2 Keep only the columns the site uses

Each song becomes a 12-element array:

| # | Field | Source column | Transformation |
|---|---|---|---|
| 0 | title | `track_name` | title case (B.3) |
| 1 | artist | `artist_name` | unchanged |
| 2 | year | `track_album_release_date` | first 4 characters as an integer (B.4) |
| 3 | mood | `valence` | × 100, rounded (B.5) |
| 4 | energy | `energy` | × 100, rounded |
| 5 | danceability | `danceability` | × 100, rounded |
| 6 | acousticness | `acousticness` | × 100, rounded |
| 7 | tempo | `tempo` | × 100, rounded |
| 8 | popularity | `track_popularity` | × 100, rounded |
| 9 | genre | `playlist_genre` | normalised spelling (B.6) |
| 10 | Spotify track ID | `spotify_url` | last path segment (B.7) |
| 11 | album art hash | `image_url` | common prefix removed (B.8) |

Lyrics, tags, vectors and the other columns are dropped, which takes the data from about 20 MB to about 100 KB.

### B.3 Title case for track names

```python
def title(s):
    return re.sub(r"(^|[\s(\[\-/])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)
```

Track names in the source are all lower case (`bad guy (with justin bieber)`). Every lower-case letter at the start of the string or after a space, `(`, `[`, `-` or `/` is capitalised: `Bad Guy (With Justin Bieber)`. Letters that are already upper case are left alone. The rule is simple, so small words are capitalised too (`With`, `Of`).

### B.4 Release year

Only the first four characters of `track_album_release_date` (the year, e.g. `2019` from `2019-03-29`) are kept, as an integer. Years range from 1965 to 2020; most songs are from 2015–2020. As in dataset A, this is the album's release year.

### B.5 Audio features × 100

```python
pct = lambda v: round(float(v) * 100)
```

In the source, valence, energy, danceability, acousticness, tempo and popularity are already **min-max scaled to 0–1 across these 900 songs**. The script multiplies them by 100 and rounds to whole numbers, because the site's sliders work in 0–100. Every value in the output runs from 0 to 100.

Because of the source scaling, all values are **relative to this set**: tempo 0 is the slowest of the 900 songs, not 0 BPM, and popularity 50 is the middle of this set, not Spotify's popularity score of 50. The site's labels say "slower ↔ faster" for that reason.

### B.6 Genre names

```python
x["playlist_genre"].upper() if x["playlist_genre"].lower() in ("edm", "r&b") else x["playlist_genre"]
```

`edm` and `r&b` are written in capitals (`EDM`, `R&B`); the other genres keep their spelling. Result: Pop 428, Rap 184, Latin 125, R&B 79, Rock 68, EDM 16.

### B.7 Spotify track ID

```python
tid = x["spotify_url"].rsplit("/", 1)[-1]
```

From `https://open.spotify.com/track/3yNZ5r3LKfdmjoS3gkhUCT` only `3yNZ5r3LKfdmjoS3gkhUCT` is kept; the site builds the embed-player URL from it. All 900 IDs are unique.

### B.8 Album art

```python
PREFIX = "https://i.scdn.co/image/ab67616d0000b273"
if img.startswith(PREFIX): img = img[len(PREFIX):]
else: nopref += 1
```

All standard Spotify album-cover URLs start with the same 40-character prefix, so only the rest (the hash) is stored and the site adds the prefix back. URLs with a different prefix are kept whole, and the script prints how many there were.

### B.9 Write the JavaScript file

The array of songs is written as `window.SONG_DATA = [...]` with a header comment describing the source and fields, one song per line. The page loads it with a `<script>` tag, so no server-side code or CSV parsing is needed.

### Checks on the output

- 900 songs, 900 unique Spotify IDs, no duplicate title + artist pairs.
- Every feature is between 0 and 100.
- Years 1965–2020.

### Limitations

- Values cannot be compared with dataset A or with Spotify's own numbers, because of the min-max scaling.
- The genre is the playlist genre from the source, one per song.

---

## Related scripts

These scripts also read the raw data, but only aggregate it; they apply no cleaning beyond what is noted:

- [`build_key_data.py`](build_key_data.py) reads Kaggle's `dataset.csv` (dataset A without `year`). It counts each `track_id` once overall and once per genre family (the same de-duplication as A.2), skips tracks with key −1 (no key detected) and aggregates counts by key, mode, popularity band and family.
- [`ridgelines.js`](ridgelines.js) contains the 900 songs as CSV and dataset A binned into 50 bins per genre and attribute. They are built by [`build_ridgelines.py`](build_ridgelines.py).
- `build_honeycomb.py` (kept on the `honeycomb` branch, not on this one) uses `clean_years.all_songs` (A.1–A.10, one row per song). Each song counts once, under its rarest genre label (the same label the Style Explorer shows). A genre's grid position is the average energy and valence of all its songs, assigned to hex cells with the Hungarian algorithm. Decade counts use `orig_year` from 1960 on; the script checks that each decade's genre counts add up to its total.
- [`build_artist_profiles.py`](build_artist_profiles.py) also writes `artist_names.js`, the list of artists that have a profile (used by `artist-profiles.html`, `artists.html` and the galaxy). It replaced `build_artist_names.py`.
