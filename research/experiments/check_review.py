"""Recalculate the December review's illustrations. No benchmark or host data."""

from math import ceil, isclose, log, log1p, sqrt


def alerts():
    for fraud, fpr, precision_pct in [
        (30, 0.001, 2.34),
        (100, 0.01, 0.79),
        (100, 0.001, 7.41),
        (100, 0.0001, 44.45),
        (1000, 0.001, 44.47),
        (1000, 0.0001, 88.90),
    ]:
        tp = fraud * 0.8
        fp = (1_000_000 - fraud) * fpr
        assert round(100 * tp / (tp + fp), 2) == precision_pct
        print("TP FN FP PPV%", tp, fraud - tp, round(fp, 2), precision_pct)
    rate = (80 + 999_900 * 0.001) * 200 * 3600 / 1_000_000
    capacity = 60 / 6 * 0.8
    assert ceil(rate * 0.1 / capacity) == 10
    print(
        "FPR cap, flags/h, backlog/h, review fraction",
        80 / 999_900,
        rate,
        rate * 0.1 - 4 * capacity,
        4 * capacity / rate,
    )
    tp = 7112 * 0.964
    fp = (1_839_560 - 7112) * 0.111
    print(
        "SynSEPA inferred TP FP PPV F1",
        tp,
        fp,
        tp / (tp + fp),
        2 * tp / (tp + fp + 7112),
    )


def planning():
    paired = [
        ceil((1.96 + 0.842) ** 2 * (q - 0.05**2) / (0.05 - 0.03) ** 2)
        for q in (0.1, 0.2)
    ]
    zero = int(log(0.05) / log1p(-1e-5)) + 1
    p = (0.2 + 0.15) / 2
    behavior = ceil(
        ((1.96 * sqrt(2 * p * (1 - p)) + 0.842 * sqrt(0.2 * 0.8 + 0.15 * 0.85)) / 0.05)
        ** 2
    )
    guardrail = ceil(2 * (1.645 + 0.842) ** 2 * 0.95 * 0.05 / 0.01**2)
    assert (paired, zero, behavior, guardrail) == ([1914, 3877], 299572, 906, 5876)
    print(
        "positives, zero-error negatives, participants/arm",
        paired,
        zero,
        behavior,
        guardrail,
    )


def buyer():
    cost = 3 + (36 / 12 + 1) + 300 * 0.1 * 0.15 + 100 * 0.1 * 0.12 + 90 * 0.01
    assert isclose(cost, 13.6)
    for fraud, coverage, recall, stop, retry, loss, share, expected in [
        (100, 0.05, 0.4, 0.25, 0.2, 3, 0.1, -13.54),
        (500, 0.10, 0.6, 0.50, 0.2, 5, 0.2, -7.60),
        (1000, 0.20, 0.6, 0.60, 0.1, 8, 0.3, 64.16),
    ]:
        detected = fraud * 0.5 * coverage * recall
        avoided = detected * stop * (1 - retry) * loss
        net = avoided * share - cost
        assert isclose(net, expected)
        print(
            "detections, avoided, buyer benefit, net",
            detected,
            avoided,
            avoided * share,
            round(net, 2),
        )
    needed = cost / (0.5 * 0.8 * 5 * 0.2)
    print(
        "base break-even share, detections, coverage, hours",
        cost / 30,
        needed,
        needed / (250 * 0.6),
        (cost - 6) / 0.15,
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    alerts()
    planning()
    buyer()
