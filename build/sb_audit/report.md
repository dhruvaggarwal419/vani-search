# Śrīmad-Bhāgavatam audit — Vāṇī Search v1 (Task 1)

Run: `python3 audit.py` (then `trunc_check.py`, `restore_plan_dryrun.py`). All scripts only READ site data. Nothing in `site/`, `worker/`, `build/out/` or the database was changed.
Progress log: `work/progress.log`. Cached PDF parse: `work/pdf_verses.json` (re-runs resume from it).

## What the data is
- Site SB = collection `sb`, 8,056 passages. Fields: `dv` (Devanagari), `tr` (transliteration), `sy` (word meanings), `tl` (translation), `b` (purport), `s` (AI summary), `g` (tags). (`p` is unused.)
- `Acharyas Folio.pdf` (raw/f2): PDF pages 1863–22602 are SB. Per verse it has: Sanskrit in a legacy font (unreadable, the site already drops it), transliteration, word meanings, Prabhupāda's translation, then ācārya commentaries (Viśvanātha etc.) and the heading **PURPORT** with Prabhupāda's purport. So this PDF does hold Prabhupāda's text for every verse, in the same file as the commentaries. The existing `com-sb` documents keep only tr/sy/tl + ācārya text, so they do not show the purport.
- Independent check: I parsed the verse markers (`C.C.V #dvn`) directly from the PDF text (12,993 passages, 14,082 verses) and compared with `com-sb` (12,995 passages): 0 differences in the verse lists.
- Second check: GRETIL BhP (Sanskrit text, 14,067 verses in 335 chapters). Licence: CC BY-NC-SA 4.0 (non-commercial, share-alike) — needs your decision. Sanskrit Wikisource opens with a browser User-Agent (plain curl gets a bot error); not yet used. GRETIL is Roman (IAST) only; Devanagari would come from Wikisource or from a rule-based IAST→Devanagari conversion.

## Counts
| Item | Number |
|---|---|
| Cantos / chapters examined | 12 / 335 (all chapters exist on the site) |
| Verses in Prabhupāda's text (PDF) | 14,082 (12,993 passages incl. grouped verses) |
| Verses on the site | 8,770 (8,056 passages) |
| **Missing verses (not on site at all)** | **5,315 verses = 4,947 passages, in 281 of 335 chapters** (canto 10: 81 chapters, canto 3: 31, 11: 27, 4: 25 …) |
| Pattern | Site chapters stop around verse 28–30; the rest of long chapters is absent (e.g. 1.7 has 29 of 58) |
| Missing verses whose PDF text has a real purport (≥200 letters) | 3,272 verses (3,154 candidate records with a purport) |
| Sanskrit (Devanagari) missing | all 5,315 missing verses + 9 existing site passages (`site_missing_dv.csv`) |
| Transliteration / word meanings / translation missing on existing site passages | 0 / 0 / 0 |
| Purport empty on existing site passages | 2,863 (most are verses that have no purport; only **1** has a ≥200-letter purport in the PDF: SB 10.17.1, see `purport_absent_on_site_present_in_pdf.csv`) |
| Truncated purports on site | 2 end mid-sentence (review) + 23 whose ending differs from the PDF (review). The other 941 PDF/site length differences are not truncations (PDF segment also contains following ācārya text). `purport_truncation_check.csv` |
| Very short purports (<120 letters) | 174 (`very_short_purports.csv`; usually genuine one-line purports — not auto-flagged as errors) |
| Duplicates / overlapping passages | 0 / 0 |
| Grouped verses (e.g. 1.2.28-29) | 495 on site; 0 grouping differences with the PDF — treated as intentional, not missing |
| Numbering anomalies | 8: 7 passages labelled `Bg. N.N` (Bhagavad-gītā verses quoted inside SB chapters 5.18, 5.26, 7.14 ×2, 8.6, 8.24, 10.2) and 1 `SB 2.1.Invocation`. Kept as is, flagged. |
| Site verses not in PDF | 3 (SB 10.8.1, 10.11.21, 10.17.2: markers missing in the PDF text, present on the site) |
| PDF numbering gaps (markers lost in PDF text) | 8.5:39 · 10.8:1,28 · 10.11:21 · 10.17:2 · 11.2:46,48 (look in GRETIL/site) |
| PDF vs GRETIL verse count differs | 37 chapters (edition differences, e.g. 3.31: 48 vs 21). Prabhupāda's numbering = the PDF, so GRETIL is only a cross-check. |
| Unresolved | 195 of 4,947 candidate records need review (81 purports with another ācārya's heading inside; others lack tr/tl); the 37 chapters above; Sanskrit not yet sourced |

## Files here
`missing_verses.csv` (5,315 rows) · `chapters.csv` (335 rows: site/PDF/GRETIL counts) · `site_missing_*.csv` · `purport_*.csv` · `numbering_anomalies.csv` · `pdf_numbering_gaps.csv` · `site_verses_not_in_pdf.csv` · `duplicates.csv` · `summary.json` · `restore_candidates.jsonl` (dry run).

## Restoration design (not executed)
1. Back up: copy `build/out/docs.jsonl`, `build/out/pdf_docs.jsonl` and `site/data/` to a dated folder (D1 is not touched: SB is static data).
2. Records come from `restore_candidates.jsonl` (copied from the PDF: translit, synonyms, translation, purport; nothing generated). Sanskrit: fetch Wikisource (Devanagari) or GRETIL (IAST → Devanagari by a fixed rule), match by canto.chapter.verse, keep a source column; skip and flag when numbering differs.
3. Insert **in verse order inside the existing `sb` collection**. Problem to decide: doc ids are line numbers of `docs.jsonl` and the site's `sb` block is contiguous. Inserting 4,947 passages in the middle would shift every later id and break bookmarks/deep links. Safe options: (A) append the restored passages at the END of docs.jsonl (like Katha/Pune) under the same collection key `sb` with a `reorder` list so that reader/prev-next uses verse order, or (B) accept id shift and migrate bookmarks. **Needs your approval — this is the "major architectural change" you asked me to consult about.** I recommend (A).
4. Reader prev/next must follow the `r` order (canto.chapter.verse) not the id; refs.json (`SB 10.14.8`) gets the new ids automatically from the rebuild.
5. Existing 8,056 passages stay byte-identical (check by hash before/after). Log every restored ref + source page in `restoration_log.csv`.
6. Verify: re-run `audit.py` → expect 0 missing; spot-check 100 random restored verses against the PDF page; search for a restored verse and `SB 10.14.8`.
7. Authorship note: Prabhupāda's own text runs to SB 10.13; later Canto 10 chapters and Cantos 11–12 were completed by his disciples from his notes. I believe this is right but have not verified it from a source — please confirm the exact wording to show on those verses.

## Needs from the user
- Decision on option A vs B (ids) and OK to modify the SB data.
- Decision on GRETIL licence (NC-SA) vs Wikisource (CC BY-SA); OK to fetch ~335 Wikisource chapter pages.
- Confirmation that BBT text (translation/purport) from the supplied PDF may be published for the 5,315 verses (copyright is BBT's; the PDF came from you).
- Wording for disciples' portions.
