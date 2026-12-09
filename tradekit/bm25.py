"""Okapi BM25, small enough to read in one sitting."""
import math
import re
from collections import Counter

_TOKEN = re.compile(r"[a-z0-9]+(?:[./][a-z0-9]+)*")


def tokenize(text):
    return _TOKEN.findall(text.lower())


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(d)) for d in docs]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / len(self.lens) if self.lens else 0
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def score(self, query, i):
        d, dl = self.docs[i], self.lens[i]
        s = 0.0
        for t in tokenize(query):
            f = d.get(t)
            if not f:
                continue
            s += self.idf[t] * f * (self.k1 + 1) / (
                f + self.k1 * (1 - self.b + self.b * dl / self.avg))
        return s

    def scores(self, query):
        return [self.score(query, i) for i in range(len(self.docs))]
