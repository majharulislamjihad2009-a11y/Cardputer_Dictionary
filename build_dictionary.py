#!/usr/bin/env python3
"""
Builds SD-card dictionary files (index.idx + data.bin) for the
Cardputer Dictionary sketch, from:
  - wordset-dictionary (definitions, part of speech, synonyms, examples)
  - WordNet via nltk (antonyms) -- OR a pre-extracted antonym map
    (ant_map.pkl) so this script never needs network/nltk access.

Output:
  index.idx  -> fixed-width sorted records for binary search
  data.bin   -> variable length definition blobs
  words.txt  -> plain word list (debug/reference)

Data format version 2: adds an example-sentence field per meaning.
"""
import json, glob, struct, sys, os, pickle

# All paths are relative to wherever this script lives, so you can just
# drop the wordset-dictionary folder (and optionally nltk_data /
# ant_map.pkl) next to this file and run it - no path editing needed.
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
WORDSET_DIR = os.path.join(BASE_DIR, "wordset-dictionary", "data")
NLTK_DATA   = os.path.join(BASE_DIR, "nltk_data")                # optional custom location
ANT_MAP_PKL = os.path.join(BASE_DIR, "ant_map.pkl")               # optional pre-extracted antonyms
OUT_DIR     = os.path.join(BASE_DIR, "out")

WORD_FIELD  = 32           # bytes, includes null terminator -> max 31 chars
RECORD_FMT  = "<32sIH"     # word[32], offset(u32), length(u16)
RECORD_SIZE = struct.calcsize(RECORD_FMT)

POS_CODE = {
    "noun": 0, "verb": 1, "adjective": 2, "adverb": 3,
    "pronoun": 4, "preposition": 5, "conjunction": 6,
    "article": 7, "interjection": 8, "phrase": 9,
}

def load_antonyms(vocab):
    """
    Builds a word -> set(antonyms) map, much richer than a plain
    lemma.antonyms() walk (which is what the old version did and is why
    so many common words came back with none).

    WordNet only tags antonyms on individual *lemmas*, not synsets, so a
    perfectly good synonym of a word that IS tagged often comes back
    empty (e.g. "glad" may have no direct antonym tag even though its
    synonym "happy" is tagged against "unhappy"). This version:

      1. Direct lemma-level antonyms (the original behaviour).
      2. Synonym propagation: every lemma in a synset shares that
         synset's meaning, so if ANY lemma in the synset has a tagged
         antonym, every lemma in the synset gets it too.
      3. Adjective satellite clusters: "similar_to" satellite adjectives
         (e.g. "damp" is similar_to "wet") inherit the head adjective's
         antonym ("wet" <-> "dry", so "damp" also gets linked to "dry").
      4. A prefix heuristic: for words that already both exist in our
         own vocabulary, common negating prefixes (un-, in-, im-, il-,
         ir-, dis-, non-) are treated as antonym pairs (happy/unhappy,
         legal/illegal, honest/dishonest, complete/incomplete, ...).
         This alone catches a large chunk of everyday words WordNet
         doesn't explicitly tag.
    """
    pairs = {}
    def add(a, b):
        a = (a or "").lower().strip()
        b = (b or "").lower().strip()
        if not a or not b or a == b:
            return
        pairs.setdefault(a, set()).add(b)
        pairs.setdefault(b, set()).add(a)

    if os.path.exists(ANT_MAP_PKL):
        with open(ANT_MAP_PKL, "rb") as f:
            base = pickle.load(f)
        for w1, s in base.items():
            for w2 in s:
                add(w1, w2)
    else:
        # Only force a custom nltk_data folder if you've actually put one
        # next to the script; otherwise let nltk find the corpus wherever
        # `nltk.download('wordnet')` normally puts it on your machine.
        if os.path.isdir(NLTK_DATA):
            sys.path.insert(0, NLTK_DATA)
        import nltk
        if os.path.isdir(NLTK_DATA):
            nltk.data.path.append(NLTK_DATA)
        from nltk.corpus import wordnet as wn

        for syn in wn.all_synsets():
            lemmas = syn.lemmas()

            # 1 + 2: direct antonyms, propagated to every lemma in the synset
            direct_ants = set()
            for lemma in lemmas:
                for ant in lemma.antonyms():
                    direct_ants.add(ant.name().replace('_', ' '))
            if direct_ants:
                for lemma in lemmas:
                    w = lemma.name().replace('_', ' ')
                    for a in direct_ants:
                        add(w, a)

            # 3: adjective satellite clusters inherit the head's antonym
            if syn.pos() in ('a', 's'):
                for head in syn.similar_tos():
                    head_ants = set()
                    for lemma in head.lemmas():
                        for ant in lemma.antonyms():
                            head_ants.add(ant.name().replace('_', ' '))
                    if head_ants:
                        for lemma in lemmas:
                            w = lemma.name().replace('_', ' ')
                            for a in head_ants:
                                add(w, a)

    # 4: prefix heuristic, restricted to our own vocabulary so we never
    # invent a pairing with a word that isn't actually in the dictionary
    PREFIXES = ["un", "in", "im", "il", "ir", "dis", "non"]
    for w in vocab:
        wl = w.lower()
        for pre in PREFIXES:
            if wl.startswith(pre) and len(wl) > len(pre) + 2:
                base_word = wl[len(pre):]
                if base_word in vocab:
                    add(wl, base_word)

    return pairs

def load_wordset():
    words = {}
    json_files = glob.glob(os.path.join(WORDSET_DIR, "*.json"))
    print(f"  Looking in: {WORDSET_DIR}")
    print(f"  Found {len(json_files)} json file(s) there")
    for f in json_files:
        d = json.load(open(f, encoding="utf-8"))
        for w, entry in d.items():
            if len(w.encode("utf-8")) > WORD_FIELD - 1:
                continue
            meanings = entry.get("meanings", [])
            if not meanings:
                continue
            words[w] = meanings
    return words

def pack_blob(meanings, antonyms):
    out = bytearray()
    ant_bytes = "|".join(sorted(antonyms))[:65535].encode("utf-8")
    out += struct.pack("<H", len(ant_bytes))
    out += ant_bytes

    use_meanings = meanings[:6]  # cap meanings per word (screen/space sanity)
    out += struct.pack("<B", len(use_meanings))
    for m in use_meanings:
        pos = POS_CODE.get(m.get("speech_part", ""), 255)
        out += struct.pack("<B", pos)
        d = (m.get("def") or "").strip().encode("utf-8")[:65535]
        out += struct.pack("<H", len(d))
        out += d
        syns = [s for s in (m.get("synonyms") or []) if s]
        s = "|".join(syns).encode("utf-8")[:65535]
        out += struct.pack("<H", len(s))
        out += s
        ex = (m.get("example") or "").strip().encode("utf-8")[:65535]
        out += struct.pack("<H", len(ex))
        out += ex
    return bytes(out)

def main():
    print(f"Script folder: {BASE_DIR}")
    if not os.path.isdir(WORDSET_DIR):
        print(f"ERROR: wordset-dictionary data folder not found at:\n  {WORDSET_DIR}")
        print("Make sure you cloned it right next to this script:")
        print("  git clone https://github.com/wordset/wordset-dictionary")
        print(f"So that this exact path exists: {WORDSET_DIR}")
        sys.exit(1)

    os.makedirs(OUT_DIR, exist_ok=True)
    print("Loading wordset-dictionary ...")
    words = load_wordset()
    print(f"  {len(words)} words loaded")

    print("Loading antonyms ...")
    vocab = set(w.lower() for w in words.keys())
    ant_map = load_antonyms(vocab)
    print(f"  {len(ant_map)} words with antonyms")

    sorted_words = sorted(words.keys(), key=lambda w: w.lower())

    data_path = os.path.join(OUT_DIR, "data.bin")
    index_path = os.path.join(OUT_DIR, "index.idx")
    words_path = os.path.join(OUT_DIR, "words.txt")

    with open(data_path, "wb") as fdata, \
         open(index_path, "wb") as fidx, \
         open(words_path, "w", encoding="utf-8") as ftxt:

        offset = 0
        n = 0
        for w in sorted_words:
            meanings = words[w]
            ants = ant_map.get(w.lower(), set())
            blob = pack_blob(meanings, ants)
            fdata.write(blob)

            wbytes = w.encode("utf-8")[:WORD_FIELD - 1]
            wbytes = wbytes + b"\x00" * (WORD_FIELD - len(wbytes))
            fidx.write(struct.pack(RECORD_FMT, wbytes, offset, len(blob)))
            ftxt.write(w + "\n")

            offset += len(blob)
            n += 1

    print(f"Wrote {n} records")
    print(f"  index.idx: {os.path.getsize(index_path):,} bytes ({RECORD_SIZE} bytes/record)")
    print(f"  data.bin : {os.path.getsize(data_path):,} bytes")

if __name__ == "__main__":
    main()
