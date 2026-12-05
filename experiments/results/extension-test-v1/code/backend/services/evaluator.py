"""按样本与类别评价；失败、缺失、未知标签不视为阴性。"""
from __future__ import annotations

from statistics import mean, median
from backend.models import AuditResult, BASELINE_METHODS, DETECTION_METHODS, VULNERABILITY_TYPES
from experiments.metrics import confusion_metrics


def evaluate(samples, results, methods=BASELINE_METHODS):
    methods = tuple(methods)
    if not methods or len(set(methods)) != len(methods) or set(methods) - set(DETECTION_METHODS):
        raise ValueError('无效或重复的检测方法')
    by_id = {s['id']: s for s in samples}
    if len(by_id) != len(samples):
        raise ValueError('样本 ID 重复')
    indexed = {}
    for item in results:
        r = item if isinstance(item, AuditResult) else AuditResult.from_dict(item)
        r.validate()
        key = (r.sample_id, r.method)
        if r.sample_id not in by_id or r.method not in methods or key in indexed:
            raise ValueError('未知或重复的样本/方法结果')
        if r.metadata.get('input_sha256') != by_id[r.sample_id]['sha256']:
            raise ValueError('结果源码哈希与冻结样本不一致')
        indexed[key] = r
    rows, cases = [], []
    for s in samples:
        common = all((s['id'], m) in indexed and indexed[s['id'], m].status == 'success' for m in methods)
        for category in VULNERABILITY_TYPES:
            truth = s['ground_truth'][category]
            if truth['status'] not in ('present', 'absent', 'unknown'):
                raise ValueError('无效标签')
            for method in methods:
                r = indexed.get((s['id'], method))
                findings = [vars(f).copy()
                            for f in (r.findings if r else []) if f.vulnerability_type == category]
                reason = ('unknown_label' if truth['status'] == 'unknown' else
                          'missing_result' if r is None else 'detector_error' if r.status == 'error' else None)
                predicted = bool(findings) if r and r.status == 'success' else None
                outcome = None if reason else ('TP' if predicted else 'FN') if truth['status'] == 'present' else ('FP' if predicted else 'TN')
                row = {'sample_id': s['id'], 'method': method, 'category': category,
                       'label': truth['status'], 'predicted': predicted, 'outcome': outcome,
                       'exclusion': reason, 'common_included': common and reason is None,
                       'finding_count': len(findings)}
                rows.append(row)
                if outcome in ('FP', 'FN') or (reason == 'unknown_label' and findings):
                    cases.append({**row, 'label_rationale': truth['rationale'],
                                  'label_locations': truth['locations'], 'label_evidence': truth['evidence'],
                                  'findings': findings, 'error': r.error if r else None})
    metrics = []
    for view in ('common', 'available'):
        for method in methods:
            for category in ('all', *VULNERABILITY_TYPES):
                selected = [r['outcome'] for r in rows if r['method'] == method and
                            (category == 'all' or r['category'] == category) and
                            (view == 'available' or r['common_included'])]
                metrics.append({'view': view, 'method': method, 'category': category,
                                **confusion_metrics(selected)})
    resources = []
    for method in methods:
        selected = [r for r in indexed.values() if r.method == method]
        durations = [r.elapsed_seconds for r in selected]
        attempts = [a for r in selected for a in r.metadata.get('attempts', [])]
        costs = [a.get('estimated_cost', {}) for a in attempts]
        unknown = sum(c.get('lower_usd') is None or c.get('upper_usd') is None for c in costs)
        usage = [a.get('usage') or {} for a in attempts]
        resources.append({'method': method, 'expected': len(samples), 'executed': len(selected),
            'success': sum(r.status == 'success' for r in selected),
            'success_rate': sum(r.status == 'success' for r in selected) / len(samples) if samples else None,
            'error': sum(r.status == 'error' for r in selected), 'missing': len(samples) - len(selected),
            'total_seconds': sum(durations), 'mean_seconds': mean(durations) if durations else None,
            'median_seconds': median(durations) if durations else None, 'api_attempts': len(attempts),
            'prompt_tokens': sum(u.get('prompt_tokens', 0) for u in usage),
            'completion_tokens': sum(u.get('completion_tokens', 0) for u in usage),
            'cache_hit_tokens': sum(u.get('prompt_cache_hit_tokens', (u.get('prompt_tokens_details') or {}).get('cached_tokens', 0)) for u in usage),
            'reasoning_tokens': sum((u.get('completion_tokens_details') or {}).get('reasoning_tokens', 0) for u in usage),
            'unknown_cost_attempts': unknown,
            'known_cost_lower_usd': sum(c.get('lower_usd') or 0 for c in costs),
            'known_cost_upper_usd': sum(c.get('upper_usd') or 0 for c in costs),
            'total_cost_known': unknown == 0 and len(selected) == len(samples),
            'cost_kind': 'api_estimate_only_compute_not_priced'})
    return {'schema_version': '1.0', 'unit': 'sample_category',
            'primary_view': 'common_successful_labeled_pairs', 'sample_count': len(samples),
            'metrics': metrics, 'predictions': rows, 'resources': resources, 'error_cases': cases}
