"""Public coverage for the opt-in staggered three-table ER policy."""

TARGET = 'fixtures/rc32-er-cases/branch-unbroken-control.mmd'


def conditions():
    rows = [dict(id=f'long-word-{paper}-auto-{floor}', sourceFile=TARGET,
                 paper=paper, fit='auto', orientation='preserve', minFontSizePt=floor,
                 erRankPolicy='staggered', improve=paper == 'A5')
            for paper, floors in (('A4', (8, 10)), ('A5', (8, 9, 10)))
            for floor in floors]
    for name, changes in (
        ('fixed', dict(fit='fixed')),
        ('separate', dict(erRankPolicy='separate')),
        ('default', dict(erRankPolicy=None)),
        ('appearance', dict(appearance={'paddingPt': 12})),
        ('required-padding', dict(theme={'schemaVersion': 1, 'id': 'staggered-protected',
             'version': '1', 'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']})),
        ('floor-12-limit', dict(minFontSizePt=12)),
    ):
        row = dict(id='long-word-' + name, sourceFile=TARGET, paper='A5', fit='auto',
                   orientation='preserve', minFontSizePt=8, erRankPolicy='staggered', improve=False)
        row.update(changes)
        if row['erRankPolicy'] is None:
            del row['erRankPolicy']
        rows.append(row)
    for label, scale in (('075', .75), ('125', 1.25)):
        rows.append(dict(id='long-word-scale-' + label, sourceFile=TARGET, paper='A5', fit='auto',
                         orientation='preserve', minFontSizePt=8, plannedScale=scale,
                         erRankPolicy='staggered', improve=False))
    for name, path in (
        ('mirrored', 'fixtures/rc32-er-cases/branch-rl.mmd'),
        ('continuation', 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd'),
        ('comments', 'fixtures/rc33-er-cases/four-table-comments.mmd'),
        ('authored-break', 'fixtures/rc33-er-cases/four-table-authored-break-control.mmd'),
        ('extreme-chain', 'fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd'),
    ):
        rows.append(dict(id=name + '-A5', sourceFile=path, paper='A5', fit='auto',
                         orientation='preserve', minFontSizePt=8, erRankPolicy='staggered', improve=False))
    return rows
