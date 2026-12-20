"""Local lexical alternative for small runs without a model download."""
import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

# These tokens are frequent across unrelated calls and swamp short requests.
FILLER = "hello hi good morning thank thanks okay yeah calling want need please like right".split()


def lexical_clusters(calls: list[str], routes: list[str]):
    """Fit a shared vocabulary, then cluster only calls, never the intended routes."""
    if not routes:
        raise ValueError("The flow needs at least one non-utility node.")
    if len(calls) > 3000:
        raise ValueError("Offline mode uses a pairwise distance matrix. Split into batches of at most 3000 calls.")
    model = TfidfVectorizer(stop_words=sorted(ENGLISH_STOP_WORDS.union(FILLER)),
                            sublinear_tf=True, max_features=12000, dtype=np.float32)
    matrix = model.fit_transform(calls + routes)
    vectors = matrix[:len(calls)]
    usable = np.flatnonzero(vectors.getnnz(axis=1))
    labels = np.full(len(calls), -1, dtype=int)
    if len(usable) >= 3:
        distances = np.clip(1 - (vectors[usable] @ vectors[usable].T).toarray(), 0, 1)
        np.fill_diagonal(distances, 0)
        groups = AgglomerativeClustering(metric="precomputed", linkage="average",
                                         n_clusters=None, distance_threshold=0.91).fit_predict(distances)
        labels[usable] = np.where(np.bincount(groups)[groups] >= 3, groups, -1)
    return vectors.toarray(), labels, matrix[len(calls):].toarray()
