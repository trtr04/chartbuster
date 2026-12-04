# Lyrics word cloud: how to build the data (split across the team)

The **"In their lyrics"** word cloud on the Artist profiles page needs word counts from song lyrics for 2,218 artists (every artist with a profile).
Downloading the lyrics means about 30,000 lookups on [LRCLIB](https://lrclib.net), a free lyrics service. On one computer
that takes about 75–80 minutes, so we split it into **4 parts**: each person runs one part (about 20 minutes), shares one small
file, and one person merges them.

Everything here is free:

| What | Cost | Account? |
|---|---|---|
| LRCLIB lyrics API | Free, run by volunteers | No account, no API key |
| Kaggle datasets | Free | A free Kaggle account, to download |
| Python 3 | Free | No |

**Copyright:** lyrics are copyrighted. The script keeps the downloaded lyrics only on your computer (in `lyrics_cache/`,
which git ignores) and the file you share contains **only word counts**. Don't commit or send `lyrics_cache/`.

---

## Who runs which part

| Part | Person |
|---|---|
| 1 | |
| 2 | |
| 3 | |
| 4 | |

Every part has a similar mix of artists, so each takes about the same time (about 7,500 songs and 20 minutes each).

---

## Steps for each person

> **Already started on an older version?** The artist list grew from 1,035 to 2,218 artists. Run `git pull` first, then
> run your part again: songs you already downloaded are reused from `lyrics_cache/`.

### 1. Check that Python 3 is installed

Open a terminal (Mac: **Terminal** app; Windows: **Command Prompt** or **PowerShell**) and run:

```bash
python3 --version
```

On Windows, use `python` instead of `python3` here and in every command below.
Anything from **3.8** up works. If it says "command not found", install Python from <https://www.python.org/downloads/>
(on Windows, tick **"Add python.exe to PATH"** in the installer), then open a new terminal.
Nothing else needs installing: the script only uses Python's built-in libraries.

### 2. Get the code

If you already have the repo:

```bash
cd path/to/chartbuster
git fetch
git switch year-eda-and-artist-fixes
git pull
```

If you don't have it yet:

```bash
git clone https://github.com/trtr04/chartbuster.git
cd chartbuster
git switch year-eda-and-artist-fixes
```

(No git? On the GitHub page, switch the branch to `year-eda-and-artist-fixes`, then **Code → Download ZIP** and unzip it.
You'll send your result file to the person merging instead of pushing it; see step 6.)

### 3. Download the two datasets from Kaggle

Sign in to Kaggle (free), open each page, click **Download**, and unzip:

1. **Spotify Tracks Dataset**: <https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset> → gives `dataset.csv`
2. **Spotify Most Popular Songs Dataset**: <https://www.kaggle.com/datasets/rishabhpancholi1302/spotify-most-popular-songs-dataset> → gives `songs.csv` (it has the lyrics we use first)

Put both CSV files **in the `chartbuster` folder** (the repo root). Git ignores them, so they won't be uploaded.

### 4. Run your part

From the `chartbuster` folder, run this with **your part number** after `--part`:

```bash
python3 data/build_lyrics_words.py run --dataset dataset.csv --songs songs.csv --part 1 --of 4
```

You'll see progress every 200 songs. It looks like this (your numbers will differ):

```
Part 1 of 4: 555 artists
Looking up 7467 songs on LRCLIB (about 19 min)...
  200/7467 songs  {'found': 181, 'no lyrics on LRCLIB': 19}
  ...
Done. 540 of 555 artists have a word cloud (3+ songs with lyrics); 24 use songs.csv lyrics.
Wrote data/lyrics_parts/part-1-of-4.json  <- share this file (word counts only, no lyrics)
```

- Keep the terminal open until it says **Done**. Closing the laptop lid or losing Wi-Fi pauses it.
- **If it stops or you close it:** run the same command again. Songs already downloaded are skipped, so it picks up where it left off.
- **If it ends with "WARNING: N songs could not be reached":** LRCLIB had a hiccup. Run the same command again to retry just those.
- "no lyrics on LRCLIB" is normal for instrumentals and less-known songs.

### 5. Check the result (optional)

```bash
python3 data/build_lyrics_words.py merge
python3 -m http.server 8765
```

Open <http://localhost:8765/artist-profiles.html> and try a few artists from your part (the "In their lyrics" card).
Artists from other parts show "Not enough lyrics" until everything is merged. Press **Ctrl+C** in the terminal to stop the server.
Don't commit `data/lyrics_words.js` from this check; the person merging makes the real one.

### 6. Share your part file

**With git** (from the `chartbuster` folder):

```bash
git add data/lyrics_parts/part-1-of-4.json
git commit -m "Lyrics word counts, part 1 of 4"
git pull --rebase
git push
```

Use your own part number. Only add your part file: not `lyrics_cache/`, not the CSVs.
If `git push` is refused, run `git pull --rebase` and `git push` again (someone else pushed their part first).

**Without git:** send `data/lyrics_parts/part-1-of-4.json` to the person merging (Slack, email, Drive). It's a small file
(a few hundred KB) with word counts only.

---

## Steps for the person merging (after all 4 parts are in)

1. Get everyone's part files into `data/lyrics_parts/` (`git pull`, or copy in the files people sent).
2. Combine them:

   ```bash
   python3 data/build_lyrics_words.py merge
   ```

   It should say `Merged 4 of 4 parts`. If it lists missing parts, someone still needs to share theirs.
   If it notes a part "was made without songs.csv", that person should rerun with `--songs songs.csv` (quick: the lyrics are already downloaded).
3. Check a few artists in the browser (step 5 above), then commit the result:

   ```bash
   git add data/lyrics_words.js data/lyrics_parts
   git commit -m "Lyrics word cloud data for all artists"
   git push
   ```

## Doing it all on one computer

Leave out `--part` and `--of`. It runs all 2,218 artists (75–80 minutes) and writes `data/lyrics_words.js` directly:

```bash
python3 data/build_lyrics_words.py run --dataset dataset.csv --songs songs.csv
```

## Cleaning up

Once your part is shared, you can delete `lyrics_cache/` and the two CSV files; nothing else needs them.
