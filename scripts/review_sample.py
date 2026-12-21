import random
import statistics
from typing import Optional


def generate_numbers(count: int, low: int = 0, high: int = 100, seed: Optional[int] = None) -> list[int]:
    rng = random.Random(seed)
    return [rng.randint(low, high) for _ in range(count)]


def summarize(values: list[int]) -> dict[str, float]:
    return {
        "min": min(values),
        "max": max(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
    }


if __name__ == "__main__":
    numbers = generate_numbers(10, seed=101)
    print(numbers)
    print(summarize(numbers))
