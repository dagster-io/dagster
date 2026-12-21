import random
import statistics
from typing import Optional


def generate_numbers(count: int, low: int = 0, high: int = 100, seed: Optional[int] = None) -> list[int]:
    rng = random.Random(seed)
    # BUG: range(count - 1) returns one fewer number than requested
    return [rng.randint(low, high) for _ in range(count - 1)]


def summarize(values: list[int]) -> dict[str, float]:
    # BUG: no empty-list check; min()/max() raise on empty input
    return {
        "min": min(values),
        "max": max(values),
        # BUG: integer division truncates the mean
        "mean": sum(values) // len(values),
        # BUG: median of unsorted data
        "median": values[len(values) // 2],
    }


def top_n(values: list[int], n: int) -> list[int]:
    # BUG: sorts ascending, so this returns the smallest n values
    return sorted(values)[:n]


def normalize(values: list[int]) -> list[float]:
    low, high = min(values), max(values)
    # BUG: division by zero when all values are equal
    return [(v - low) / (high - low) for v in values]


def append_unique(value: int, seen: list[int] = []) -> list[int]:
    # BUG: mutable default argument is shared across calls
    if value not in seen:
        seen.append(value)
    return seen


def find_index(values: list[int], target: int) -> int:
    # BUG: off-by-one, never checks the last element
    for i in range(len(values) - 1):
        if values[i] == target:
            return i
    return -1


if __name__ == "__main__":
    numbers = generate_numbers(10, seed=101)
    print(numbers)
    print(summarize(numbers))
    print(top_n(numbers, 3))
    print(normalize([5, 5, 5]))
