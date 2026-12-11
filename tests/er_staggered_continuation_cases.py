"""Public requests for the explicitly bounded upper-continuation policy."""

TARGET = 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd'
LOWER = 'fixtures/rc41-er-cases/lower-continuation-control.mmd'
POLICY = 'staggered-continuation'


def conditions():
    base = dict(fit='auto', orientation='preserve', erRankPolicy=POLICY)
    rows = [dict(id=f'{role}-{paper}-{floor}', sourceFile=path, paper=paper,
                 minFontSizePt=floor, expectation='observe' if role == 'upper' else 'retain', **base)
            for role, path in (('upper', TARGET), ('lower', LOWER))
            for paper in ('A4', 'A5') for floor in (8, 9, 10)]
    for row in rows:
        if row['id'] == 'upper-A5-10':
            row['expectation'] = 'apply'
    for name, changes in (
        ('fixed', dict(fit='fixed')),
        ('separate', dict(erRankPolicy='separate')),
        ('existing-staggered', dict(erRankPolicy='staggered')),
        ('default', dict(erRankPolicy=None)),
        ('explicit-padding', dict(appearance={'paddingPt': 12})),
        ('required-padding', dict(theme={'schemaVersion': 1, 'id': 'continuation-padding',
             'version': '1', 'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']})),
        ('scale-075', dict(plannedScale=.75)),
        ('scale-125', dict(plannedScale=1.25)),
        ('floor-12', dict(minFontSizePt=12)),
    ):
        row = dict(id=name, sourceFile=TARGET, paper='A5', minFontSizePt=10,
                   expectation='retain', **base)
        row.update(changes)
        if row['erRankPolicy'] is None:
            del row['erRankPolicy']
        rows.append(row)
    for name, path in (
        ('comments', 'fixtures/rc33-er-cases/four-table-comments.mmd'),
        ('authored-break', 'fixtures/rc33-er-cases/four-table-authored-break-control.mmd'),
        ('three-tables', 'fixtures/rc32-er-cases/branch-unbroken-control.mmd'),
        ('reversed', 'fixtures/rc32-er-cases/branch-rl.mmd'),
        ('chain', 'fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd'),
    ):
        rows.append(dict(id=name, sourceFile=path, paper='A5', minFontSizePt=10,
                         expectation='retain', **base))
    return rows
