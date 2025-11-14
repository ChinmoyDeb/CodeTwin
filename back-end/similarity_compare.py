"""
Simple similarity comparator for two code files or code strings.

Outputs:
 - syntactic similarity (difflib.SequenceMatcher ratio * 100)
 - semantic similarity (TF-IDF + cosine similarity * 100)
 - weighted final score: 0.4*syntactic + 0.6*semantic

Usage (CLI):
 python similarity_compare.py --file1 path/to/a --file2 path/to/b

Or import compare_texts(file_a, file_b) and use programmatically.
"""
from __future__ import annotations
import argparse
import os
import sys
from typing import Tuple, Dict
import difflib

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except Exception as e:
    TfidfVectorizer = None  # type: ignore
    cosine_similarity = None  # type: ignore


def read_input(path_or_text: str) -> str:
    """If path_or_text is a file path that exists, read and return its contents.
    Otherwise return the input string unchanged.
    """
    if os.path.isfile(path_or_text):
        with open(path_or_text, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    return path_or_text


def syntactic_similarity(a: str, b: str) -> float:
    """Return syntactic similarity percentage using difflib.SequenceMatcher."""
    # Token-based syntactic similarity that normalizes identifiers to 'ID'.
    # This helps match code with renamed variables/functions while keeping
    # punctuation and structure intact.
    import re

    def remove_comments(text: str) -> str:
        pattern = r"//.*?$|/\*.*?\*/"
        return re.sub(pattern, '', text, flags=re.DOTALL | re.MULTILINE)

    def tokens_and_spans(text: str):
        # keywords to leave as-is
        keywords = {
            'auto','break','case','char','const','continue','default','do','double','else','enum','extern',
            'float','for','goto','if','int','long','register','return','short','signed','sizeof','static',
            'struct','switch','typedef','union','unsigned','void','volatile','while',
            'printf','scanf','main'
        }
        toks = []
        spans = []
        for m in re.finditer(r"[A-Za-z_]\w*|[{}();=+\-*/<>]", text):
            t = m.group(0)
            if re.match(r"^[A-Za-z_]\w*$", t):
                if t in keywords:
                    toks.append(t)
                else:
                    toks.append('ID')
            else:
                toks.append(t)
            spans.append((m.start(), m.end()))
        return toks, spans

    a = remove_comments(a)
    b = remove_comments(b)
    a_toks, _ = tokens_and_spans(a)
    b_toks, _ = tokens_and_spans(b)

    if not a_toks or not b_toks:
        # fallback to line-based if tokenization failed
        return difflib.SequenceMatcher(None, a.splitlines(), b.splitlines(), autojunk=False).ratio() * 100.0

    matcher = difflib.SequenceMatcher(None, a_toks, b_toks, autojunk=False)
    return matcher.ratio() * 100.0


def semantic_similarity(a: str, b: str) -> float:
    """Return semantic similarity percentage using TF-IDF + cosine similarity.

    Parameters set as requested: ngram_range=(1,1), stop_words=None, lowercase=False
    """
    if TfidfVectorizer is None:
        raise RuntimeError("scikit-learn is required for semantic similarity. Install scikit-learn")
    # EXACT parameters required by the baseline model. Do not alter text.
    vect = TfidfVectorizer(ngram_range=(1, 1), stop_words=None, lowercase=False, use_idf=True)
    tfidf = vect.fit_transform([a, b])
    # pairwise cosine similarity between the two vectors
    sim = cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0]
    return float(sim) * 100.0


def compare_texts(a: str, b: str, weight_syntactic: float = 0.4, weight_semantic: float = 0.6) -> Dict[str, float]:
    """Compare two code texts and return similarity metrics.

    Returns a dict with keys: syntactic, semantic, final
    """
    syn = syntactic_similarity(a, b)
    sem = semantic_similarity(a, b)
    final = weight_syntactic * syn + weight_semantic * sem
    # Round values to two decimals to match output contract
    return {"syntactic": round(syn, 2), "semantic": round(sem, 2), "final": round(final, 2)}


def print_summary(results: Dict[str, float]):
    syn = results['syntactic']
    sem = results['semantic']
    final = results['final']
    # Output format requested: XX.XX% (two decimals)
    print(f"Syntactic: {syn:0.2f}%")
    print(f"Semantic:  {sem:0.2f}%")
    print(f"Final:     {final:0.2f}%")

    # Verdict rules
    if final >= 85.0:
        verdict = 'IDENTICAL'
    elif final >= 60.0:
        verdict = 'SIMILAR'
    else:
        verdict = 'DIFFERENT'

    print(f"Verdict:   {verdict}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare two code files/texts for syntactic and semantic similarity")
    parser.add_argument('--file1', '-a', required=True, help='path to first file or code string')
    parser.add_argument('--file2', '-b', required=True, help='path to second file or code string')
    parser.add_argument('--weight-syn', type=float, default=0.4, help='weight for syntactic similarity')
    parser.add_argument('--weight-sem', type=float, default=0.6, help='weight for semantic similarity')
    args = parser.parse_args(argv)

    a = read_input(args.file1)
    b = read_input(args.file2)

    try:
        results = compare_texts(a, b, weight_syntactic=args.weight_syn, weight_semantic=args.weight_sem)
    except Exception as e:
        print("Error computing similarity:", e)
        sys.exit(2)

    print_summary(results)


if __name__ == '__main__':
    main()
