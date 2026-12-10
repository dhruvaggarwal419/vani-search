#!/bin/sh
# Rebuild everything: sheets -> docs -> search index in site/data/
set -e
PY=${PYTHON:-$(command -v python3.11 || command -v python3)}
cd "$(dirname "$0")"
"$PY" build/test_norm.py > /dev/null
[ -f build/out/pdf_docs.jsonl ] || "$PY" build/pdf_ingest.py   # slow (~2 min); delete the file to redo
[ -f build/out/juhu_docs.jsonl ] || ! [ -f ~/Downloads/Juhu_Story_Text_Edition.pdf ] || "$PY" build/pdfbooks_ingest.py   # Brahmachari Reader / Prabhupada Lila books (v1)
"$PY" build/ingest.py
[ -f build/out/hindi_bg.jsonl ] && for b in bg sb cc; do [ -f build/out/hindi_$b.jsonl ] && "$PY" build/hindi_align.py $b; done   # Hindi verses matched to the English ones by the Sanskrit verse
[ -f build/out/hindi_bg.jsonl ] && "$PY" build/hindi_build.py   # Hindi texts of bg / sb / cc -> data/hi + index words
"$PY" build/index.py
[ -f build/out/hindi_bg.jsonl ] && "$PY" build/hindi_build.py   # again: index.py recreates site/data, so the data/hi shards are written after it
"$PY" build/make_vocab.py    # prefix search (devot*)
"$PY" build/make_full.py     # complete passage lists of very common words (strict AND / NOT / phrase)
[ -f build/out/letter_topics.json ] && "$PY" build/letters_export.py   # Letters: Topic-wise
[ -f build/out/cm_structure.json ] && cp build/out/cm_structure.json site/data/cm-structure.json   # Caitanya-maṅgala: Khaṇḍa → chapter → subtopic
[ -f build/out/katha_structure.json ] && "$PY" build/articles_build.py   # Articles: issue / story indexes and title list
[ -f build/out/pastimes.json ] && "$PY" build/pastimes_resolve.py   # Read Related Pastimes
[ -f build/out/juhu_structure.json ] && "$PY" build/pdfbooks_build.py   # index files + 50-page PDF parts of the four PDF books
"$PY" build/stamp.py
