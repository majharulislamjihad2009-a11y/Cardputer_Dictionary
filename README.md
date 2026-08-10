# Cardputer Dictionary

**A fully offline, retro-terminal style English dictionary for the M5Stack Cardputer / Cardputer ADV.**

Developed by **JIHAD**.

Type a word, press ENTER, and get the definition — no wifi, no cloud, no internet at all. Every word lives on a microSD card, so it works completely offline and the word list can be as large as the card allows.

---

## Table of contents

- [Features](#features)
- [Screens & controls](#screens--controls)
- [Hardware requirements](#hardware-requirements)
- [Installation](#installation)
  - [1. Get the dictionary data onto an SD card](#1-get-the-dictionary-data-onto-an-sd-card)
  - [2. Flash the sketch](#2-flash-the-sketch)
- [Using it](#using-it)
- [The menu](#the-menu)
- [Regenerating / extending the dictionary data](#regenerating--extending-the-dictionary-data)
- [Data file format](#data-file-format)
- [Data sources & credits](#data-sources--credits)
- [Limitations](#limitations)
- [License](#license)

---

## Features

- **~100,000+ words**, fully offline — nothing is stored in flash, everything is read directly off the microSD card, so lookups work even in airplane mode.
- Every entry includes: **definition**, **part of speech**, **synonyms**, an **example sentence** (where available), and **antonyms** (where a real antonym exists).
- **Streaming "typewriter" output** — definitions type themselves out on screen with a soft mechanical key-clack sound; press any key to instantly reveal the full text.
- **Smart suggestions** — if your search isn't found, the closest alphabetical neighbors are shown so you can pick one instead of hitting a dead end.
- **8 switchable color themes**: Amber Terminal, Green Matrix, Blue Cyberpunk, Classic Paper, Mono Slate, Crimson Rose, Forest Ink, Violet Dusk.
- **Adjustable content text size** (Small / Normal / Large).
- **Proper volume control** — cycles through 0% / 20% / 40% / 60% / 80% / 100%, instead of a plain on/off toggle.
- All settings (theme, volume, text size) are remembered automatically on the SD card between power cycles.
- **Battery percentage** shown in the top-right corner, refreshed periodically.
- **Power-saving**: lower default brightness, auto-dim after 20 seconds idle.
- **Friendly on-device error screens** — if the SD card isn't detected, or the dictionary files are missing, the app shows a clear explanation of exactly what's wrong and what to do about it (instead of a blank screen or a crash).

## Screens & controls

On boot, a splash screen explains the controls and waits for ENTER; after that, the search screen itself stays clean with no on-screen clutter.

| Key | Action |
|---|---|
| letters / numbers | type your search query |
| **ENTER** | search, or select a highlighted suggestion / menu item |
| **BACKSPACE** | delete a character, or go back to editing from a result/suggestion screen |
| **TAB** | open the settings menu (Theme / Volume / Text Size / About) |
| **;** | scroll up / move the cursor up in a list |
| **.** | scroll down / move the cursor down in a list |
| **`** (ESC) | clear the input, or go back |
| any key, while a definition is typing out | instantly reveal the full text |

## Hardware requirements

- M5Stack **Cardputer** or **Cardputer ADV**
- A microSD card (FAT32 formatted) — a few hundred MB is plenty for the full ~100k-word dataset

## Installation

### 1. Get the dictionary data onto an SD card

1. Format a microSD card as **FAT32**.
2. Create a folder named `dict` at the **root** of the card.
3. Copy [index.idx](https://github.com/majharulislamjihad2009-a11y/Cardputer_Dictionary/blob/main/index.idx) and [data.bin](https://github.com/majharulislamjihad2009-a11y/Cardputer_Dictionary/blob/main/data.bin) into it, so the card looks like:
   ```
   /dict/index.idx
   /dict/data.bin
   ```
4. Insert the card into the Cardputer's microSD slot.

`/dict/settings.cfg` (your theme/volume/text-size choices) is created automatically the first time you change a setting — you don't need to create it yourself.

### 2. Flash the sketch

1. Install [Arduino IDE](https://www.arduino.cc/en/software) if you don't already have it.
2. Add M5Stack board support: **File → Preferences → Additional Board Manager URLs**, add the M5Stack boards URL, then install the **esp32** boards package via **Boards Manager**.
3. Select **M5Cardputer** as the target board.
4. Install these libraries via **Library Manager**: `M5Cardputer`, `M5GFX`, `M5Unified`. (SD card support comes from the ESP32 core's built-in `SD` / `SPI` libraries — no extra install needed.)
5. Open `CardputerDictionary.ino` and upload it to your Cardputer.

## Using it

Power on, read the controls on the splash screen, press ENTER, and start typing. Press ENTER again to search. If the word exists, its definition types itself out; if not, you'll see a scrollable list of the closest alphabetical matches.

## The menu

Press **TAB** from the search screen, a result, or the suggestions list to open the settings menu:

| Item | What it does |
|---|---|
| **Theme** | Pick from 8 color themes. Saved to `/dict/settings.cfg` and reloaded automatically on next boot. |
| **Volume** | Cycles 0% → 20% → 40% → 60% → 80% → 100% → back to 0%. Also saved automatically. |
| **Text Size** | Cycles Small / Normal / Large for the content area. |
| **About** | Shows app name, version, developer, and the total word count loaded from the card. |

## Regenerating / extending the dictionary data

`build_dictionary.py` builds `index.idx` + `data.bin` from source data. You only need this if you want to rebuild the dataset — e.g. to add your own words, pull in a newer copy of wordset-dictionary, or improve antonym coverage.

It expects:
- a local clone of [wordset-dictionary](https://github.com/wordset/wordset-dictionary):
  ```
  git clone https://github.com/wordset/wordset-dictionary
  ```
  placed in the same folder as the script.
- antonym data, either as:
  - a pre-extracted `ant_map.pkl` (a `{word: {antonyms}}` pickle), **or**
  - `nltk`'s WordNet corpus:
    ```
    pip install nltk
    python -c "import nltk; nltk.download('wordnet')"
    ```

Then run:
```
python build_dictionary.py
```

This writes fresh `index.idx` / `data.bin` / `words.txt` into an `out/` folder next to the script. Copy `index.idx` and `data.bin` into `/dict/` on your SD card.

The antonym extraction goes beyond WordNet's raw lemma tags — it also propagates antonyms across synonym sets, links adjective "satellite" clusters (e.g. *damp* → *wet* → *dry*), and applies a prefix heuristic (*un-/in-/im-/il-/ir-/dis-/non-*) for pairs like *happy/unhappy* or *legal/illegal* that WordNet often leaves untagged, as long as both words already exist in the dictionary's own vocabulary.

## Data file format

For anyone who wants to extend the sketch or write their own data pipeline:

**`index.idx`** — sorted array of fixed 38-byte records, one per word, enabling binary search directly off the SD card without loading the whole index into RAM:

| Field | Bytes | Notes |
|---|---|---|
| word | 32 | UTF-8, null-padded, max 31 chars |
| offset | 4 | little-endian `uint32`, offset into `data.bin` |
| length | 2 | little-endian `uint16`, blob length |

**`data.bin`** — one variable-length blob per word (pointed to by the index):

```
uint16   antonym-string length
bytes    antonym string ("word1|word2|...")
uint8    number of meanings (max 6)
  per meaning:
    uint8   part-of-speech code
            (0=noun, 1=verb, 2=adj, 3=adv, 4=pron,
             5=prep, 6=conj, 7=article, 8=interj, 9=phrase)
    uint16  definition length
    bytes   definition (UTF-8)
    uint16  synonym-string length
    bytes   synonym string ("word1|word2|...")
    uint16  example-sentence length
    bytes   example sentence (UTF-8, may be empty)
```

## Data sources & credits

- Definitions, part of speech, synonyms, and example sentences: [wordset-dictionary](https://github.com/wordset/wordset-dictionary) (open source, originally from the Wordset.org project).
- Antonym pairs: derived from **Princeton WordNet** via `nltk`.

Both datasets are open — see their respective repositories/licenses for terms.

## Limitations

- Antonyms mostly exist for adjectives/adverbs and some nouns/verbs — most words genuinely don't have a direct opposite, so a fair number of entries simply won't show one, even with the enrichment described above.
- Example sentences exist for roughly 1 in 5 meanings in wordset-dictionary — not every entry will have one.
- A handful of very long multi-word technical phrases are dropped since the word field caps at 31 characters — this affects virtually no everyday words.
- Search is exact-word (case-insensitive) with alphabetical suggestions as a fallback; it isn't fuzzy/typo-tolerant.

## License
MIT license 
