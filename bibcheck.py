import bibtexparser
import requests
import difflib
import time
import re

# Path to your .bib file
BIB_FILE = "references.bib"

# Maximum number of search results to check
MAX_RESULTS = 5

# Allowed character difference for title match
CHAR_DIFF = 5

# Time delay between API requests (seconds)
DELAY = 1.0

# APIs
CROSSREF_API = "https://api.crossref.org/works"
PUBMED_API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_SUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

def clean_title(title):
    """Remove curly braces and extra whitespace from a BibTeX title."""
    return re.sub(r"[{}]", "", title).strip()

def is_close_match(a, b):
    """Check if two titles are a close match (±CHAR_DIFF characters and >70% similarity)."""
    return abs(len(a) - len(b)) <= CHAR_DIFF and difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.7

def search_crossref(title):
    """Search CrossRef API for a title and return list of (title, DOI) tuples."""
    try:
        params = {"query.title": title, "rows": MAX_RESULTS}
        response = requests.get(CROSSREF_API, params=params, timeout=10)
        response.raise_for_status()
        items = response.json().get("message", {}).get("items", [])
        results = []
        for item in items:
            item_title = item.get("title", [""])[0]
            doi = item.get("DOI")
            results.append((item_title, doi))
        return results
    except Exception as e:
        print(f"Error searching CrossRef: {e}")
        return []

def search_pubmed(title):
    """Search PubMed for a title and return list of (title, PMID) tuples."""
    try:
        # Search for PMIDs
        params = {
            "db": "pubmed",
            "term": title,
            "retmax": MAX_RESULTS,
            "retmode": "json"
        }
        response = requests.get(PUBMED_API, params=params, timeout=10)
        response.raise_for_status()
        pmids = response.json().get("esearchresult", {}).get("idlist", [])
        results = []
        if pmids:
            # Get summaries for titles
            params_sum = {"db": "pubmed", "id": ",".join(pmids), "retmode": "json"}
            response_sum = requests.get(PUBMED_SUMMARY, params=params_sum, timeout=10)
            response_sum.raise_for_status()
            summaries = response_sum.json().get("result", {})
            for pmid in pmids:
                item = summaries.get(pmid, {})
                if "title" in item:
                    results.append((item["title"], pmid))
        return results
    except Exception as e:
        print(f"Error searching PubMed: {e}")
        return []

def get_best_match(title):
    """Search CrossRef and PubMed, return the highest similarity match."""
    clean = clean_title(title)
    best_match = None
    best_source = None
    best_id = None
    highest_ratio = 0.0

    # CrossRef
    crossref_results = search_crossref(clean)
    for result_title, doi in crossref_results:
        ratio = difflib.SequenceMatcher(None, clean.lower(), result_title.lower()).ratio()
        if ratio > highest_ratio:
            highest_ratio = ratio
            best_match = result_title
            best_source = "CrossRef"
            best_id = doi

    # PubMed
    pubmed_results = search_pubmed(clean)
    for result_title, pmid in pubmed_results:
        ratio = difflib.SequenceMatcher(None, clean.lower(), result_title.lower()).ratio()
        if ratio > highest_ratio:
            highest_ratio = ratio
            best_match = result_title
            best_source = "PubMed"
            best_id = pmid

    return best_match, best_source, best_id, highest_ratio

# Load BibTeX file
with open(BIB_FILE, "r", encoding="utf-8") as f:
    bib_database = bibtexparser.load(f)

missing_titles = []

# Iterate over entries
for i, entry in enumerate(bib_database.entries, start=1):
    if "file" not in entry:
        title = entry.get("title", "")
        if not title:
            continue

        best_match, source, best_id, ratio = get_best_match(title)
        if best_match is None or ratio < 0.7:
            missing_titles.append((entry.get("ID"), clean_title(title), None, 0))
        else:
            print(f"\nEntry: {entry.get('ID')}")
            print(f"Original title: {title}")
            print(f"Best match ({source}): {best_match}")
            print(f"ID/DOI: {best_id}")
            print(f"Similarity: {ratio:.2f}")
            # Optionally generate a minimal BibTeX entry
            if source == "CrossRef" and best_id:
                print(f"BibTeX DOI link: @article{{{entry.get('ID')}, title={{ {best_match} }}, doi={{ {best_id} }} }}")
            elif source == "PubMed" and best_id:
                print(f"BibTeX PMID link: @article{{{entry.get('ID')}, title={{ {best_match} }}, pmid={{ {best_id} }} }}")

        if i % 5 == 0:
            time.sleep(DELAY)

# Report missing
if missing_titles:
    print("\nEntries with no good match (>70% similarity):")
    for idx, (key, title, _, _) in enumerate(missing_titles, start=1):
        print(f"{idx}. {key}: {title}")
