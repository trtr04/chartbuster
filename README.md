# Chart Busters: Music Style Explorer

An interactive prototype for exploring music taste by **audio attributes** (mood, energy, danceability, acousticness, tempo) rather than by genre or artist.

Two more pages: **Artist profiles** (`artist-profiles.html`), and **Distributions & keys** (`key-wheel.html`): ridgeline charts of how song attributes are spread out, and *Which keys do songs use?*, a circle of fifths showing which keys songs use.

You search for a song you like, adjust its attributes, get song recommendations, and build a **spider chart** of your style from the songs you choose.

> Status: course prototype (UW, Fall 2026). Static HTML pages, no build step. Every page uses the same data: about 77,000 songs from the Kaggle Spotify Tracks Dataset.

---

## Live demo

**https://trtr04.github.io/chartbuster/** (hosted on GitHub Pages from the `main` branch)

---

## Quick start

The page loads its data from a separate file, so serve the folder rather than double-clicking the HTML:

```bash
git clone https://github.com/trtr04/chartbuster.git
cd chartbuster
python3 -m http.server 8765
```

Then open **http://localhost:8765/style-explorer.html**.

Any static server works (`npx serve`, VS Code Live Server, and so on).

---

## How to use it

The page reads top to bottom: **search → explore (sliders + song map) → recommendations → your style profile**. At first only the search bar shows; the rest appears once you pick a song (or click *"or start exploring without a song"*).

| Step | What you do | Success | Failure |
|---|---|---|---|
| **① Search for a song** | Type in the search box (it autocompletes), e.g. *"Love Story"*. | Sliders animate to that song's values, its album art appears, and the song is ringed on the song map. | A **"Song not found"** screen suggests similar titles, or lets you skip and use the sliders directly. |
| **② Tune the attributes** | Drag the vertical sliders (or use the arrow keys / PageUp / PageDown). Uncheck an attribute to ignore it. Adjust **match tolerance** under *Advanced*. Recommendations come from all songs. | **Our recommendations** lists ranked matches (1, 2, 3, …) and the matches light up on the song map. | **"No songs match"**: the previous results stay in place, greyed out, with buttons to widen the tolerance or jump to the closest song. |
| **③ Build your spider chart** | Tick **Add to chart** on any recommendation, or press ▶ to play it (played songs are added automatically). | The spider chart shows the average of your chosen songs, plus a **genre breakdown** (e.g. *"67% are Pop, 17% Rock and 17% Rap"*) and **More for you, across genres**: one recommendation per genre matched to your profile, with genres you haven't tried marked *new for you*. | Before any song is added, an empty state explains what to do. |

Other interactions:

- **Song map** (scatter plot of the songs you can be recommended): hover a dot for details, click a dot to use that song as your baseline, and switch either axis with the X / Y dropdowns.
- **▶ Play** opens Spotify's embedded player in a dock at the bottom-right (a preview, or the full song if you are logged in to Spotify).
- **Top bar** (on every page, stays pinned while you scroll): switch between *Style Explorer*, *Artist profiles* and *Distributions & keys*. Its **Dark / Light** button switches the theme on all pages and remembers your choice; by default the site follows your system setting.
- **Reset to song** returns every slider to the searched song's values.
- Hover a song in the recommendations or profile list to overlay it on the spider chart.
- A "Show as table" option under the spider chart lists the same values in a table.

### Color legend

Colors mean the same thing everywhere (sliders, song map, spider chart):

| Color | Meaning |
|---|---|
| 🟦 Blue | The **searched song's** value |
| 🟧 Orange | **Your change** / your target range |
| 🟩 Aqua | **Recommendations** and **your chart** (average of chosen songs) |

On a slider, a blue square marks the song's original value. Once you drag away from it, your handle turns orange and an orange line shows the difference.

### Artist profiles (`artist-profiles.html`)

One page for each of the 2,218 artists with 10+ songs: a sound fingerprint (each attribute vs. the average artist, with percentile), a mood map of their top songs, a word cloud of their lyrics, top songs and genres, and "Sounds like" artists you can click through. Search or press *Random artist*.

- Open it from the top bar, or click an **underlined artist name** in the explorer (search pill, recommendations, *More for you*). Names are only linked when that artist has a profile.
- Deep link: `artist-profiles.html?artist=Taylor%20Swift`. An unknown name shows a note and falls back to The Weeknd.
- Every number counts each song once (re-releases and compilation copies are merged), and percentiles compare the artist with every artist that has 5+ songs.
- Data: `data/artist_profiles.js` (about 2.3 MB) and `data/artist_names.js` (which artists have a profile, used by the explorer's links). Both are built by `data/build_artist_profiles.py`.

### Distributions & keys (`key-wheel.html`)

The page has two parts, top to bottom.

**1. Song attribute ridgelines.** One smooth curve (density) per row, every attribute on a 0–1 scale. The color inside each curve is the average popularity of songs at that value; the tick marks the median.

- **View**: all attributes for one genre, one attribute across genres, or one attribute across decades (1960s–2020s, for all songs or one genre family).
- Hover for counts, median, middle half, and the share of songs below the cursor. *How to read this chart* explains the scaling.
- Data: `data/ridgelines.js` (about 3.4 MB, songs binned 50 ways per attribute), built by `data/build_ridgelines.py`. Uses d3 from a CDN.

**2. Which keys do songs use?** (below the ridgelines):

A circle of fifths built from the same 77,291 songs as the other pages (re-releases merged). Open the page from the top bar; the link under the ridgelines jumps to it.

- **Outer ring = major keys, inner ring = their relative minors.** Bar length is the share of songs in that key; both rings use the same scale.
- Every song is counted (the popularity filter was removed to keep the page simple).
- **Genre groups**: Spotify's 114 genres grouped into nine broad groups (Pop, Hip-hop & R&B, Rock, Metal & punk, Electronic, Latin, Country & folk, Jazz & blues, Classical & calm); hover a chip to see which genres it includes. *Every genre group side by side* draws each as a small wheel.
- **Click a key** for its key signature, share, average mood / energy / BPM, the most popular songs in it (links to Spotify), and a ▶ button that plays the chord.
- Three notes under the wheel sum up the current view: most common key, major vs. minor split, and whether minor songs score sadder on mood.

---

## Data

**Source:** [Spotify Tracks Dataset](https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset) on Kaggle (114,000 rows, 114 genres), as `dataset_with_year_filled.csv`: the same file plus a `year` column (see *Release years* below).

- **One entry per song.** The raw file lists many songs several times (once per genre, plus album, single and compilation versions). `data/clean_years.py` merges them, keeping the most popular version's audio features and the genres of every version: **77,291 songs**.
- **Real values.** Mood (Spotify's `valence`, sad → happy), energy, danceability, acousticness and popularity are Spotify's own scores, shown as 0–100. Tempo is real BPM.
- **Popularity** is Spotify's 0–100 score as of 2022, when the dataset was collected.
- The [Spotify Most Popular Songs Dataset](https://www.kaggle.com/datasets/rishabhpancholi1302/spotify-most-popular-songs-dataset) (`songs.csv`, 900 songs) is now used only for its lyrics, in the lyrics word cloud.

### Regenerating the data files

Put the CSV anywhere (it is git-ignored) and run:

```bash
python3 data/build_all_songs.py path/to/dataset_with_year_filled.csv
```

```bash
python3 data/build_artist_profiles.py path/to/dataset_with_year_filled.csv
```

```bash
python3 data/build_ridgelines.py path/to/dataset_with_year_filled.csv
```

These write `data/all_songs.js` (Style Explorer, about 8.9 MB), `data/artist_profiles.js` + `data/artist_names.js` (Artist profiles) and `data/ridgelines.js` (ridgelines).

### Key wheel data

**Source:** [Spotify Tracks Dataset](https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset) on Kaggle (`dataset.csv`, 114,000 rows, 114 genres, 89,741 unique tracks; 77,291 songs once re-releases and compilation copies are merged, which every page uses). It has Spotify's estimated `key` and `mode` (major/minor), real BPM `tempo`, and a 0–100 `popularity` score, but no release dates.

`data/key_wheel.js` (about 150 KB) holds counts per key, mode, popularity band and genre family, plus the top five songs per key. Rebuild it with:

```bash
python3 data/build_key_data.py path/to/dataset_with_year_filled.csv
```

Key and mode are automatic estimates; Spotify often confuses a major key with its relative minor, so the major/minor split is approximate.

### Lyrics word cloud

The *In their lyrics* card on the Artist profiles page shows each artist's most used lyric words. Lyrics come from the 900-song Kaggle set (`songs.csv`) where it has the song, otherwise from [LRCLIB](https://lrclib.net) (free, no API key) for each profiled artist's 15 most popular songs. `data/build_lyrics_words.py` downloads them, keeps them only on the computer that runs it (`lyrics_cache/`, git-ignored), and writes word counts only to `data/lyrics_words.js`. When the parts are merged, it removes common words in 14 languages (`data/stopwords.txt`, from NLTK's Snowball lists), the artist's own name, Chinese/Japanese/Thai phrases it can't split into words, and swear words; artists with fewer than 12 words left get no cloud. 1,776 of the 2,218 artists have one. The download can be split across the team: see **[data/LYRICS_HOWTO.md](data/LYRICS_HOWTO.md)** for step-by-step instructions.

### Release years (EDA)

`dataset_with_year_filled.csv` is the same 114k dataset plus a `year` column. That year is the release year of the **album** a track came from, so old songs on new compilations are dated 2022 (22% of tracks are dated 2022, half of them with popularity ≤ 5). `data/clean_years.py` fixes this: it groups versions of the same song (lead artist + title without "Remastered", "Live", "feat." and similar) and keeps the earliest year that is not from a compilation, a 2022 re-upload or an impossible date. That leaves 68,408 songs with a usable year. The same song grouping is what merges duplicates for every page.

The analysis is in `eda/year_eda.ipynb`: how to clean the year, how many songs there are per decade, how the features changed from 1960 to 2022, what goes with popularity in each decade, and genre and key trends. Its last section lists what this means for the site. To rerun it, put the CSV in the repo root (it is git-ignored) or set `SPOTIFY_YEAR_CSV`:

```bash
python3 data/clean_years.py path/to/dataset_with_year_filled.csv
```

```bash
cd eda && SPOTIFY_YEAR_CSV=path/to/dataset_with_year_filled.csv jupyter nbconvert --to notebook --execute --inplace year_eda.ipynb
```

---

## Project structure

```
.
├── index.html                 # Redirects to style-explorer.html (GitHub Pages entry)
├── style-explorer.html        # Style Explorer: HTML, CSS and JS
├── artist-profiles.html       # Artist profiles page
├── key-wheel.html             # Distributions & keys: ridgelines, circle of fifths
├── data/
│   ├── clean_years.py         # Shared cleaning: one row per song, cleaned release year
│   ├── all_songs.js           # Every song (window.SONG_DATA), for the Style Explorer
│   ├── build_all_songs.py     # CSV → all_songs.js
│   ├── artist_profiles.js     # Artist profile data (window.ARTIST_DATA)
│   ├── artist_names.js        # Artists that have a profile (for explorer links)
│   ├── build_artist_profiles.py  # CSV → artist_profiles.js + artist_names.js
│   ├── ridgelines.js          # Binned ridgeline data, by genre and by decade
│   ├── build_ridgelines.py    # CSV → ridgelines.js
│   ├── key_wheel.js           # Key/mode aggregates (window.KEY_DATA)
│   ├── build_key_data.py      # CSV → key_wheel.js
│   ├── lyrics_words.js        # Word counts for the lyrics word cloud
│   ├── build_lyrics_words.py  # Downloads lyrics, writes word counts (see LYRICS_HOWTO.md)
│   └── LYRICS_HOWTO.md        # How the team splits the lyrics download
├── eda/
│   └── year_eda.ipynb         # EDA of release years: cleaning, trends 1960-2022, popularity by decade
├── Concept_proposal_Nov5.docx # Original concept proposal
└── .claude/launch.json        # Local dev-server config (optional)
```

### How matching works

There are two modes. Every song can be recommended.

**Exploring with the sliders (no song picked).** For every attribute that is checked, a song matches if it is within **± tolerance** of your slider value. Matches are ranked by root-mean-square distance across the checked attributes, with popularity as the tie-breaker.

**Similar to a picked song.** Once you pick a song, the 30 most similar songs are listed, using more than the five slider attributes:

- Eight audio features, each z-scored over all songs so they count on the same scale, with weights: mood, energy, danceability, acousticness and instrumentalness ×1, speechiness ×1.5 (rapped vs. sung), tempo and loudness ×0.5 (tempo is often reported at double or half speed; loudness overlaps with energy).
- Penalties: different genre family +4 (same family +1); songs that share any Spotify genre label get neither (a song keeps all its labels, so "dance + pop" and "pop" share one, and so do Despacito's "pop + latin" and Latin songs), explicit differs +2, different regional label +3 (e.g. Hindi film vs. English pop; see `data/build_all_songs.py`), and +0.5 per decade apart (at most +2).
- Genre labels are cleaned first (`data/build_all_songs.py`): the source's "k-pop" label also held ~400 Indian film songs and some US rap, so k-pop songs by artists with Indian labels become `pop-film` (plus a short hand-checked list), and children's music goes to the *Other* family. A song's region comes from its own label or its **lead** artist (a featured BTS doesn't make a Charlie Puth song Korean). Much Punjabi and Hindi pop is labelled only "pop" or "hip-hop", so songs are also tagged South Asian when the title uses common Hindi/Punjabi words or is written in Indic, Korean or Japanese script, when the lead artist is on a short hand-checked list (AP Dhillon, Karan Aujla, DIVINE…), or when the artist mostly records with artists of one region. Some source labels are misleading and are ignored for region: *j-dance* is Jamaican dancehall, *german* is mostly Hans Zimmer and Bach, *malay* is Malayalam (so South Asian). Instrumental songs get no region.
- Distance = √(weighted squared differences + penalties); the match % is `100 × e^(−d²/8)`. The picked song and other versions of it are left out.
- Moving a slider replaces that feature with your value, so "this song, but happier" works; unchecking a slider ignores that feature. The **± tolerance** (*Advanced → How close a match*, the orange dashed box on the song map) still applies: only songs within ± tolerance of the target on every checked slider are ranked, so a narrower box gives fewer, closer songs.
- **Match most on** (buttons above the list) lets you say which fields matter most: *Genre*, *Language / region* and *Era (±10 years)* become must-match filters; *Mood*, *Energy*, *Danceability*, *Acoustic sound*, *Rapped vs. sung* and *Tempo* count 4× as much. Every other field still counts normally, and candidates are first limited to the 400 songs closest to the picked song overall (widened to 1,500, then all, only if the filters leave fewer than 10), so focusing on one field never brings in songs that are otherwise far from it. *Language / region* is approximate: it comes from Spotify's regional genre labels, so songs without one (including most English-language music) count as the same region.

The *More for you, across genres* picks use the same score against the average of the songs you added, without the genre penalty (they are one per family on purpose).

---

## Not yet built / known limitations

- **Time-series view of popular songs** (part 1 of the original whiteboard plan) is not implemented yet.
- The dataset was collected in 2022, so newer songs are missing, and popularity is a 2022 snapshot.
- About 8,900 songs have no usable release year; they show no year in the explorer and are left out of the decades view.
- Spotify's embedded player needs an internet connection; album art is looked up through Spotify's oEmbed service.
- Taste profiles are not saved; reloading the page clears them.
