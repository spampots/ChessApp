"""
Combines matches against opponents of known rating into one rating estimate.

    python tools/rating.py 1320:30:8:2 1500:37:35:8      (rating:wins:losses:draws)

Finds the maximum-likelihood rating R under the Elo model, where the expected
score against an opponent rated A is 1 / (1 + 10^((A - R) / 400)).
"""
import math
import sys


def expected(rating, opponent):
    return 1 / (1 + 10 ** ((opponent - rating) / 400))


def estimate(matches):
    """Returns (rating, half-width of the 95% interval)."""
    def surplus(rating):  # points scored beyond what this rating predicts
        return sum(w + d / 2 - (w + l + d) * expected(rating, a) for a, w, l, d in matches)

    low, high = 0.0, 5000.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if surplus(middle) > 0 else (low, middle)

    information = sum((w + l + d) * expected(low, a) * (1 - expected(low, a)) for a, w, l, d in matches)
    return low, 1.96 * 400 / math.log(10) / math.sqrt(information)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    matches = [tuple(int(x) for x in arg.split(":")) for arg in sys.argv[1:]]
    rating, margin = estimate(matches)
    for a, w, l, d in matches:
        n = w + l + d
        print(f"vs {a}: +{w} -{l} ={d}, scored {(w + d / 2) / n:.1%}, this rating predicts {expected(rating, a):.1%}")
    print(f"{sum(w + l + d for _, w, l, d in matches)} games: {rating:.0f} +/- {margin:.0f} "
          f"(95%: {rating - margin:.0f} to {rating + margin:.0f})")
