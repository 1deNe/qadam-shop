def recall_at_k(found, relevant, k=5):
    relevant = set(relevant)
    return len(set(found[:k]) & relevant) / len(relevant) if relevant else 0.0


def mrr(found, relevant):
    relevant = set(relevant)
    return next((1 / rank for rank, pk in enumerate(found, 1) if pk in relevant), 0.0)
