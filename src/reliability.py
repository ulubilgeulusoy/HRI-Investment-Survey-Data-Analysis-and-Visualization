"""Dependency-free survey reliability calculations and Qualtrics loading."""
import csv
import json
import math
import random


def load_csv(path, metadata='auto'):
    with open(path, newline='', encoding='utf-8-sig') as handle:
        rows = list(csv.reader(handle))
    if not rows:
        raise ValueError('The CSV is empty.')
    headers = rows[0]
    is_qualtrics = len(rows) > 2 and any('ImportId' in cell for cell in rows[2])
    skip = 3 if metadata == 'qualtrics' or (metadata == 'auto' and is_qualtrics) else 1
    questions = rows[1] if skip == 3 and len(rows) > 1 else headers
    data = [row + [''] * (len(headers) - len(row)) for row in rows[skip:] if any(c.strip() for c in row)]
    return headers, questions, data


def mean(values):
    return sum(values) / len(values)


def covariance(x, y):
    a, b = mean(x), mean(y)
    return sum((u-a)*(v-b) for u, v in zip(x, y)) / (len(x)-1)


def correlation(x, y):
    if len(x) < 3:
        return None
    denominator = covariance(x, x) * covariance(y, y)
    if denominator <= 0:
        return None
    return max(-1.0, min(1.0, covariance(x, y) / math.sqrt(denominator)))


def _beta_fraction(a, b, x):
    # Continued fraction for the regularized incomplete beta function.
    tiny = 1e-300
    c, d = 1.0, 1-(a+b)*x/(a+1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 401):
        for coefficient in (m*(b-m)*x/((a+2*m-1)*(a+2*m)),
                            -(a+m)*(a+b+m)*x/((a+2*m)*(a+2*m+1))):
            d = 1 + coefficient*d
            c = 1 + coefficient/c
            d = 1 / (d if abs(d) > tiny else tiny)
            c = c if abs(c) > tiny else tiny
            delta = c*d
            h *= delta
        if abs(delta-1) < 3e-14:
            return h
    raise ValueError('Correlation p-value calculation did not converge.')


def correlation_p(r, n):
    """Two-sided Pearson test, via the Student t distribution."""
    if r is None or n < 3:
        return None
    if abs(r) >= 1:
        return 0.0
    x, a, b = 1-r*r, (n-2)/2, 0.5
    if x >= 1:
        return 1.0
    factor = math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)
                      + a*math.log(x) + b*math.log1p(-x))
    if x < (a+1)/(a+b+2):
        value = factor*_beta_fraction(a, b, x)/a
    else:
        value = 1-factor*_beta_fraction(b, a, 1-x)/b
    return max(0.0, min(1.0, value))


def alpha(matrix):
    k = len(matrix[0])
    if k < 2:
        return None
    columns = list(zip(*matrix))
    totals = [sum(row) for row in matrix]
    variance = covariance(totals, totals)
    if variance <= 0:
        return None
    return k/(k-1) * (1-sum(covariance(c, c) for c in columns)/variance)


def monte_carlo_alpha(rows, items, participant_index, iterations, text_map=None):
    """Resample one complete response per participant and return alpha draws."""
    if len(items) < 2:
        raise ValueError('Select at least two items.')
    if iterations not in (100, 1000, 10000):
        raise ValueError('Iterations must be 100, 1000, or 10000.')
    mapping = {str(k).strip().lower(): float(v) for k, v in (text_map or {}).items()}
    groups = {}
    excluded = 0
    for row_number, row in enumerate(rows, 1):
        participant = row[participant_index].strip()
        if not participant:
            excluded += 1
            continue
        values = []
        complete = True
        for item in items:
            raw = row[item['index']].strip()
            if not raw:
                complete = False
                break
            try:
                value = mapping[raw.lower()] if raw.lower() in mapping else float(raw)
                if not math.isfinite(value) or not item['minimum'] <= value <= item['maximum']:
                    raise ValueError()
            except (ValueError, OverflowError):
                raise ValueError('Response {}: invalid/out-of-range value {!r} for {}.'
                                 .format(row_number, raw, item['label']))
            if item['reverse']:
                value = item['minimum'] + item['maximum'] - value
            values.append(value)
        if complete:
            groups.setdefault(participant, []).append(values)
        else:
            excluded += 1
    if len(groups) < 3:
        raise ValueError('At least three participants with complete selected-item responses are required.')
    draws = []
    group_rows = list(groups.values())
    for _ in range(iterations):
        value = alpha([random.choice(group) for group in group_rows])
        if value is not None and math.isfinite(value):
            draws.append(value)
    if not draws:
        raise ValueError('Alpha was undefined for every resample. Check whether selected items vary.')
    ordered = sorted(draws)

    def percentile(percent):
        position = (len(ordered)-1) * percent
        low, high = int(position), math.ceil(position)
        return ordered[low] if low == high else ordered[low] + (ordered[high]-ordered[low]) * (position-low)

    average = mean(draws)
    return dict(draws=draws, participants=len(groups), eligible_responses=sum(len(group) for group in group_rows),
                excluded_responses=excluded, iterations=iterations, undefined=iterations-len(draws),
                mean=average, sd=math.sqrt(sum((value-average)**2 for value in draws) / len(draws)),
                minimum=ordered[0], maximum=ordered[-1], p025=percentile(.025),
                median=percentile(.5), p975=percentile(.975))


def analyze(rows, items, score='mean', missing='complete', split='odd-even', text_map=None):
    """Items contain index, label, reverse, minimum, maximum, weight, half."""
    if len(items) < 2:
        raise ValueError('Select at least two items.')
    if score not in ('sum', 'mean', 'weighted sum', 'weighted mean'):
        raise ValueError('Unknown score definition.')
    if missing not in ('complete', 'item mean'):
        raise ValueError('Unknown missing-data policy.')
    mapping = {str(k).strip().lower(): float(v) for k, v in (text_map or {}).items()}
    matrix, kept, issues = [], [], []
    for row_number, row in enumerate(rows, 1):
        values = []
        for item in items:
            raw = row[item['index']].strip()
            value = None
            if raw:
                try:
                    value = mapping[raw.lower()] if raw.lower() in mapping else float(raw)
                    if not math.isfinite(value) or not item['minimum'] <= value <= item['maximum']:
                        raise ValueError()
                except (ValueError, OverflowError):
                    raise ValueError('Response {}: invalid/out-of-range value {!r} for {}.'
                                     .format(row_number, raw, item['label']))
                if item['reverse']:
                    value = item['minimum'] + item['maximum'] - value
            values.append(value)
        if missing == 'complete' and None in values:
            continue
        if all(v is None for v in values):
            continue
        matrix.append(values)
        kept.append(row_number)
    if len(matrix) < 3:
        raise ValueError('At least three usable responses are required.')
    imputed = 0
    for j, item in enumerate(items):
        observed = [r[j] for r in matrix if r[j] is not None]
        if not observed:
            raise ValueError('No responses for {}.'.format(item['label']))
        replacement = mean(observed)
        for row in matrix:
            if row[j] is None:
                row[j] = replacement
                imputed += 1
    if imputed:
        issues.append('{} cells imputed using item means; inference does not account for imputation.'.format(imputed))
    weights = [item['weight'] if score.startswith('weighted') else 1.0 for item in items]
    if any(not math.isfinite(w) or w < 0 for w in weights) or sum(weights) <= 0:
        raise ValueError('Weights must be finite, nonnegative, and have a positive sum.')

    def total(row, omit=None):
        denominator = sum(w for j, w in enumerate(weights) if j != omit)
        if denominator == 0:
            return None
        value = sum(v*w for j, (v, w) in enumerate(zip(row, weights)) if j != omit)
        return value/denominator if score.endswith('mean') else value

    totals = [total(row) for row in matrix]
    columns = list(zip(*matrix))
    correlations = [[correlation(x, y) for y in columns] for x in columns]
    pairs = [correlations[i][j] for i in range(len(items)) for j in range(i) if correlations[i][j] is not None]
    diagnostics = []
    for j, item in enumerate(items):
        corrected = [total(row, j) for row in matrix]
        r = correlation(columns[j], totals)
        cr = None if None in corrected else correlation(columns[j], corrected)
        diagnostics.append(dict(item=item['label'], mean=mean(columns[j]),
                                sd=math.sqrt(covariance(columns[j], columns[j])),
                                item_total_r=r, item_total_p=correlation_p(r, len(matrix)),
                                corrected_r=cr, corrected_p=correlation_p(cr, len(matrix)),
                                alpha_if_deleted=alpha([row[:j]+row[j+1:] for row in matrix])))
        if covariance(columns[j], columns[j]) == 0:
            issues.append('{} is constant; its correlations are undefined.'.format(item['label']))
    if split == 'custom':
        halves = [item['half'] for item in items]
    elif split == 'first-second':
        halves = ['A' if j < (len(items)+1)//2 else 'B' for j in range(len(items))]
    else:
        halves = ['A' if j % 2 == 0 else 'B' for j in range(len(items))]
    if set(halves) != {'A', 'B'}:
        raise ValueError('Split halves must each contain at least one item (A and B).')
    half_scores = [[sum(row[j] for j, half in enumerate(halves) if half == h) for row in matrix] for h in ('A', 'B')]
    split_r = correlation(*half_scores)
    corrected_split = None if split_r is None or split_r <= -1 else 2*split_r/(1+split_r)
    if halves.count('A') != halves.count('B'):
        issues.append('Unequal half lengths: the Spearman–Brown value uses the conventional equal-length formula; interpret cautiously.')
    issues.append('Alpha and split-half metrics use unweighted, reverse-scored items. Item–total correlations use the configured score.')
    issues.append('P-values are two-sided Pearson tests, unadjusted for multiple comparisons, assuming independent responses.')
    return dict(n=len(matrix), excluded=len(rows)-len(matrix), alpha=alpha(matrix),
                average_inter_item_r=mean(pairs) if pairs else None, valid_item_pairs=len(pairs),
                split_r=split_r, spearman_brown=corrected_split, split_assignment=halves,
                items=diagnostics, correlations=correlations, totals=totals, matrix=matrix,
                retained_response_numbers=kept, notes=issues)
