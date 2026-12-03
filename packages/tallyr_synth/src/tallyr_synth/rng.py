import random


def stream_rng(seed: int, stream: str) -> random.Random:
    return random.Random(f"{seed}:{stream}")
