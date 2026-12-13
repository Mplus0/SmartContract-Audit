"""从真实评估报告导出可分享的静态实验图。"""
from pathlib import Path


def plot_evaluation(report, output, view='common'):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    methods = [r['method'] for r in report['resources']]
    selected = {r['method']: r for r in report['metrics'] if r['view'] == view and r['category'] == 'all'}
    prefix = '' if view == 'common' else 'available-'
    title = 'Common successful labeled pairs' if view == 'common' else 'Available successful labeled pairs per method'
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout='constrained')
    for i, metric in enumerate(('precision', 'recall', 'f1', 'false_positive_rate')):
        values = [selected[m][metric] for m in methods]
        bars = axes[0].bar([j + (i-1.5)*.19 for j in range(len(methods))],
                          [v if v is not None else 0 for v in values], .19, label=metric)
        for bar, value in zip(bars, values):
            axes[0].text(bar.get_x()+bar.get_width()/2, bar.get_height()+.01,
                         f'{value:.2f}' if value is not None else 'N/A', ha='center', fontsize=7)
    axes[0].set(xticks=range(len(methods)), xticklabels=methods, ylim=(0, 1.2), title=title)
    axes[0].legend(fontsize=7)
    axes[1].bar(methods, [r['total_seconds'] for r in report['resources']])
    axes[1].set(title='Total detector work time (including failures)', ylabel='Seconds')
    for extension in ('png', 'svg'):
        fig.savefig(Path(output)/f'{prefix}comparison.{extension}', dpi=180)
    plt.close(fig)
    categories = ('reentrancy', 'access_control', 'unchecked_external_call')
    matrix = [[next(r['f1'] for r in report['metrics'] if r['view']==view and r['method']==m and r['category']==c) for c in categories] for m in methods]
    fig, ax = plt.subplots(figsize=(8, 3), layout='constrained')
    values = [[float('nan') if v is None else v for v in row] for row in matrix]
    im = ax.imshow(values, vmin=0, vmax=1, cmap='Blues')
    ax.set(xticks=range(3), xticklabels=categories, yticks=range(len(methods)), yticklabels=methods, title='F1 by vulnerability category: ' + view)
    for i, row in enumerate(matrix):
        for j, v in enumerate(row):
            ax.text(j, i, 'N/A' if v is None else f'{v:.2f}', ha='center', va='center', color='orange')
    fig.colorbar(im, ax=ax)
    for extension in ('png','svg'):
        fig.savefig(Path(output)/f'{prefix}category-f1.{extension}', dpi=180)
    plt.close(fig)
