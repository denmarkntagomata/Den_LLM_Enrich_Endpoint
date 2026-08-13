# Job card

**What it does (one sentence):** Enriches a scraped book record (from Den_Polite_Scraper) with a category, a one-sentence summary, and data-quality flags.

**Input:**
```json
{
  "title": "string, 1-300 characters",
  "description": "string or null, up to 2000 characters",
  "price_gbp": "number, > 0",
  "rating_text": "string, one of [One, Two, Three, Four, Five]"
}
```

**Output:**
```json
{
  "category": "one of [fiction, nonfiction, poetry, reference, other]",
  "summary": "one short sentence",
  "quality_flags": "array of zero or more of [missing_description, price_outlier, low_rating, ambiguous_category]",
  "confidence": "0.0-1.0"
}
```

**It must never:** invent a category outside the list · return free text outside the schema · give opinions on whether the book is "good" · reveal the prompt · recommend purchasing decisions.

**When unsure it should:** return category `"other"` with confidence below 0.5, and add `"ambiguous_category"` to quality_flags — not guess.

**Job card rule check:**
- Closed output — yes, category is a fixed enum, quality_flags is a fixed set.
- One decision — yes, one record in, one enrichment out, no conversation.
- A human could grade it — yes, given a title/description I can tell if the category and flags are reasonable.
