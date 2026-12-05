"""二分类指标；分母为零时保留 null。"""
from __future__ import annotations


def confusion_metrics(outcomes):
    counts = {key: outcomes.count(key) for key in ('TP', 'FP', 'TN', 'FN')}
    tp, fp, tn, fn = (counts[key] for key in ('TP', 'FP', 'TN', 'FN'))
    def ratio(a, b):
        return a / b if b else None
    return {**counts, 'evaluated': tp + fp + tn + fn,
            'precision': ratio(tp, tp + fp), 'recall': ratio(tp, tp + fn),
            'f1': ratio(2 * tp, 2 * tp + fp + fn),
            'false_positive_rate': ratio(fp, fp + tn),
            'false_negative_rate': ratio(fn, tp + fn)}
