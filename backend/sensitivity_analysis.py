"""
Sensitivity analysis of the smoothing factor alpha (learner model, EMA).

Run from the backend/ folder:
    python3 sensitivity_analysis.py

Uses exactly the same update rule as the running app (learner_model.py)
and compares several alpha values with the earlier additive rule (+10 / -15).
No server, API key or randomness is needed: every run gives the same results.

Output (in backend/results/):
    sensitivity_summary.csv     one row per model, the four measures below
    sensitivity_summary.md      the same as a Markdown table for the thesis
    trajectory_scenario_ab.csv  score after each answer in Scenarios A and B
    trajectory_scenario_ab.png  line chart of the trajectories (only if matplotlib is installed)

Measures
    detection   Scenario A: a previously strong category (score 80) is answered
                wrong repeatedly while the others stay at 50. How many wrong
                answers until it becomes the weakest category?
    recovery    Scenario B: after 5 wrong answers from the start value of 50,
                how many correct answers until it is no longer the weakest
                (score back at 50 or above)?
    slip        Drop in points caused by ONE wrong answer at a score of 80
                (a single careless mistake by a strong learner).
    fluctuation A learner who is right 4 times out of 5 (pattern C C C C W,
                repeated): range between highest and lowest score once the
                score has settled. Lower = more stable.
    weight_last_5  Share of the score determined by the last 5 answers.
"""

import csv
from pathlib import Path

from learner_model import START_SCORE, update_score

ALPHAS = [0.1, 0.2, 0.3, 0.5]
OTHER_SCORE = 50.0      # untouched categories in Scenario A
STRONG_SCORE = 80.0     # previously strong category in Scenario A
MAX_STEPS = 50
RESULTS = Path(__file__).resolve().parent / "results"


# The models being compared

def ema(alpha):
    return lambda score, correct: update_score(score, correct, alpha)


def additive(score, correct):
    """The earlier rule: +10 for correct, -15 for wrong, limited to 0-100."""
    return min(100.0, score + 10) if correct else max(0.0, score - 15)


MODELS = [(f"EMA alpha={a}", a, ema(a)) for a in ALPHAS] + [("Additive +10/-15", None, additive)]


# Measures

def detection(update):
    score = STRONG_SCORE
    for n in range(1, MAX_STEPS + 1):
        score = update(score, False)
        if score < OTHER_SCORE:   # equal scores: tie-break favours the less practised others
            return n
    return None


def recovery(update):
    score = START_SCORE
    for _ in range(5):
        score = update(score, False)
    for n in range(1, MAX_STEPS + 1):
        score = update(score, True)
        if score >= OTHER_SCORE:
            return n
    return None


def slip(update):
    return round(STRONG_SCORE - update(STRONG_SCORE, False), 1)


def fluctuation(update):
    pattern = [True, True, True, True, False]
    score, seen = START_SCORE, []
    for i in range(200):
        score = update(score, pattern[i % 5])
        if i >= 100:          # ignore the warm-up phase
            seen.append(score)
    return round(max(seen) - min(seen), 1)


def weight_last_5(alpha):
    return "n/a" if alpha is None else f"{round(100 * (1 - (1 - alpha) ** 5))}%"


def trajectory(update, wrong=5, correct=10):
    score, points = START_SCORE, [START_SCORE]
    for c in [False] * wrong + [True] * correct:
        score = update(score, c)
        points.append(round(score, 1))
    return points


# Run and save

def main():
    RESULTS.mkdir(exist_ok=True)

    header = ["model", "detection (wrong answers)", "recovery (correct answers)",
              "slip (points)", "fluctuation (points)", "weight of last 5 answers"]
    rows = []
    for name, alpha, update in MODELS:
        rows.append([name, detection(update), recovery(update), slip(update),
                     fluctuation(update), weight_last_5(alpha)])

    with open(RESULTS / "sensitivity_summary.csv", "w", newline="") as f:
        csv.writer(f).writerows([header] + rows)

    md = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    md += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
    (RESULTS / "sensitivity_summary.md").write_text("\n".join(md) + "\n")

    trajectories = {name: trajectory(update) for name, _, update in MODELS}
    steps = len(next(iter(trajectories.values())))
    with open(RESULTS / "trajectory_scenario_ab.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["answer no.", "answer"] + list(trajectories))
        for i in range(steps):
            label = "start" if i == 0 else ("wrong" if i <= 5 else "correct")
            w.writerow([i, label] + [trajectories[n][i] for n in trajectories])

    print("\n".join(md))
    print(f"\nResults saved in {RESULTS}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib not installed: no chart. Install with: pip install matplotlib)")
        return

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, points in trajectories.items():
        style = "--" if name.startswith("Additive") else "-"
        ax.plot(range(steps), points, style, marker="o", markersize=3, label=name)
    ax.axvline(5, color="grey", linewidth=0.8, linestyle=":")
    ax.axhline(OTHER_SCORE, color="grey", linewidth=0.8)
    above = ax.get_xaxis_transform()  # x in data units, y relative to the plot area
    ax.text(2.5, 1.02, "5 wrong answers", ha="center", fontsize=9, color="grey", transform=above)
    ax.text(10, 1.02, "10 correct answers", ha="center", fontsize=9, color="grey", transform=above)
    ax.set_xlabel("Answer number")
    ax.set_ylabel("Category score (0-100)")
    ax.set_ylim(0, 100)
    ax.set_title("Score trajectory in Scenarios A and B by update rule", pad=22)
    ax.legend(fontsize=8, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(RESULTS / "trajectory_scenario_ab.png", dpi=200)
    print("Chart saved: trajectory_scenario_ab.png")


if __name__ == "__main__":
    main()
