# -*- coding: utf-8 -*-
"""Statistical core of the Variance Explainer.

This module has no Odoo dependency, so it can be unit-tested on simulated data
with known answers.

Model (one ingredient, one kitchen)
-----------------------------------
For each interval ``k`` between two consecutive stock counts of the ingredient::

    y_k = a * T_k + sum_j r_j * x_jk + e_k

``y_k``
    Physical usage in the interval that is *not* explained by logged waste or by
    products sold as-is (opening count + other stock flows - closing count
    - waste - direct sales), in the ingredient's unit of measure.
``T_k``
    Length of the interval in days.
``x_jk``
    Number of times recipe line ``j`` was triggered by POS sales in the
    interval (in "BoM units" of the line's bill of materials).
``a``
    Fixed leakage per day: usage that does not follow sales.
``r_j``
    Real quantity used per trigger of recipe line ``j``. Comparing it with the
    recipe quantity gives the portioning drift.

Noise structure
---------------
Two independent noise sources are modelled explicitly:

* **Process noise** (random day-to-day loss), variance ``sp2 * T_k``.
* **Count error** at every count, variance ``sc2``. A count closes one interval
  and opens the next, so its error enters interval ``k`` with one sign and
  interval ``k + 1`` with the other. This makes neighbouring intervals
  negatively correlated: ``Var(e_k) = 2 * sc2``, ``Cov(e_k, e_k+1) = -sc2``.

Ordinary least squares ignores that correlation and reports wrong confidence
intervals. We therefore estimate ``sp2`` and ``sc2`` by restricted maximum
likelihood (REML) and compute the coefficients by generalised least squares
(GLS) with that covariance.

Gross count errors (e.g. 10 kg typed instead of 1 kg) are detected with a
mean-shift outlier test on every count. A rejected count shared by two
intervals is removed by merging them (which is exactly what the data would
look like if that count had never been made). The first and the latest count
only touch one interval each: a rejected one removes that interval. The latest
count matters most, as it is usually the one just entered (e.g. a closing spot
count) and it closes the most recent interval.

Recipe lines whose sales are (nearly) proportional to each other, or to the
interval length, cannot be told apart by any method. They are detected from
the singular values of the whitened design matrix and reported as
"not separable" instead of being guessed.
"""

import math

import numpy as np
from scipy import linalg, optimize, stats

# Columns whose whitened singular value is below this fraction of the largest
# one are treated as linearly dependent (not separable).
RANK_TOLERANCE = 1e-9
# Loading above which a column takes part in a dependency (null-space vector).
NULL_LOADING = 1e-3
# Family-wise significance used to reject a count as a gross error.
OUTLIER_ALPHA = 0.001
# Bounds of log-variances (in the scaled problem) for the REML optimiser.
LOG_VAR_BOUNDS = (-40.0, 10.0)

STATUS_OK = 'ok'
STATUS_INSUFFICIENT = 'insufficient'


class EstimationResult:
    """Plain container returned by :func:`estimate`.

    Attributes are documented in :func:`estimate`.
    """

    __slots__ = (
        'status', 'message', 'dof', 'n_intervals', 'excluded_counts',
        'leakage', 'coefficients', 'sigma_process', 'sigma_count',
    )

    def __init__(self, **values):
        for name in self.__slots__:
            setattr(self, name, values.get(name))


def _coefficient(estimate, std_error, t_quantile, separable=True):
    """Build the result dictionary of one coefficient."""
    if not separable or estimate is None:
        return {'separable': False, 'estimate': None, 'std_error': None,
                'ci_low': None, 'ci_high': None}
    half = t_quantile * std_error
    return {'separable': True, 'estimate': estimate, 'std_error': std_error,
            'ci_low': estimate - half, 'ci_high': estimate + half}


def _count_error_matrix(n):
    """Tridiagonal (-1, 2, -1) covariance pattern of count errors.

    :param int n: number of consecutive intervals
    :return: ``n x n`` numpy array
    """
    matrix = 2.0 * np.eye(n)
    if n > 1:
        idx = np.arange(n - 1)
        matrix[idx, idx + 1] = -1.0
        matrix[idx + 1, idx] = -1.0
    return matrix


def _covariance(log_vars, days, count_matrix):
    """Covariance of the interval errors for the given log-variances."""
    sp2, sc2 = np.exp(log_vars)
    return sp2 * np.diag(days) + sc2 * count_matrix


def _neg_reml(log_vars, y, design, days, count_matrix):
    """Negative restricted log-likelihood (constants dropped).

    REML accounts for the degrees of freedom used by the fixed effects, so the
    variance estimates are not biased downwards on short series.
    """
    sigma = _covariance(log_vars, days, count_matrix)
    try:
        chol = linalg.cho_factor(sigma, lower=True, check_finite=False)
    except linalg.LinAlgError:
        return 1e300
    sigma_inv_design = linalg.cho_solve(chol, design, check_finite=False)
    info = design.T @ sigma_inv_design
    try:
        info_chol = linalg.cho_factor(info, lower=True, check_finite=False)
    except linalg.LinAlgError:
        return 1e300
    beta = linalg.cho_solve(info_chol, sigma_inv_design.T @ y, check_finite=False)
    resid = y - design @ beta
    quad = resid @ linalg.cho_solve(chol, resid, check_finite=False)
    logdet_sigma = 2.0 * np.sum(np.log(np.diag(chol[0])))
    logdet_info = 2.0 * np.sum(np.log(np.diag(info_chol[0])))
    value = 0.5 * (logdet_sigma + logdet_info + quad)
    return value if np.isfinite(value) else 1e300


def _fit_variances(y, design, days, count_matrix):
    """Estimate log(process variance) and log(count variance) by REML."""
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    resid_var = float(np.mean((y - design @ beta) ** 2))
    start_var = max(resid_var, 1e-12)
    mean_days = float(np.mean(days))
    best = None
    # Several starting points: REML surfaces can be flat when one source dominates.
    for share in (0.5, 0.95, 0.05):
        x0 = np.log([max(share * start_var / mean_days, 1e-16),
                     max((1.0 - share) * start_var / 2.0, 1e-16)])
        x0 = np.clip(x0, *LOG_VAR_BOUNDS)
        res = optimize.minimize(
            _neg_reml, x0, args=(y, design, days, count_matrix),
            method='L-BFGS-B', bounds=[LOG_VAR_BOUNDS, LOG_VAR_BOUNDS])
        if best is None or res.fun < best.fun:
            best = res
    return best.x


def _gls(y, design, sigma):
    """Generalised least squares.

    :return: (beta, covariance of beta, whitened design, whitened residuals)
    """
    chol = np.linalg.cholesky(sigma)
    design_w = linalg.solve_triangular(chol, design, lower=True, check_finite=False)
    y_w = linalg.solve_triangular(chol, y, lower=True, check_finite=False)
    q, r = np.linalg.qr(design_w)
    beta = linalg.solve_triangular(r, q.T @ y_w, check_finite=False)
    r_inv = linalg.solve_triangular(r, np.eye(r.shape[0]), check_finite=False)
    cov = r_inv @ r_inv.T
    return beta, cov, design_w, y_w - design_w @ beta


def _small_sample_inference(design, sigma, variances, days, count_matrix):
    """Kenward-Roger adjusted variances and Satterthwaite degrees of freedom.

    Plain GLS treats the estimated variance components as if they were known,
    which makes confidence intervals too narrow on short series. Our covariance
    is linear in its two parameters (``sigma = sp2 * D + sc2 * M``), so the
    derivatives needed by the Kenward-Roger correction are exact: ``D`` and ``M``.

    :param design: ``n x k`` design matrix (scaled units)
    :param sigma: ``n x n`` fitted covariance
    :param variances: fitted ``(sp2, sc2)``
    :return: (adjusted covariance ``k x k``, array of ``k`` degrees of freedom)
    """
    n, k = design.shape
    chol = linalg.cho_factor(sigma, lower=True, check_finite=False)
    sigma_inv = linalg.cho_solve(chol, np.eye(n), check_finite=False)
    a = sigma_inv @ design
    phi = np.linalg.inv(design.T @ a)
    proj = sigma_inv - a @ phi @ a.T
    derivatives = (np.diag(days), count_matrix)
    # Expected REML information of the variance parameters.
    proj_g = [proj @ g for g in derivatives]
    info = np.array([[0.5 * np.trace(pi @ pj) for pj in proj_g] for pi in proj_g])
    # Parameters stuck at their lower bound carry no information: leave them out.
    free = [i for i, v in enumerate(variances) if v > 1e-12 * max(max(variances), 1e-300)]
    w = np.zeros((2, 2))
    if free:
        sub = info[np.ix_(free, free)]
        w[np.ix_(free, free)] = np.linalg.pinv(sub)
    b = [a.T @ g @ a for g in derivatives]
    lam = np.zeros((k, k))
    for i in range(2):
        for j in range(2):
            if w[i, j] == 0.0:
                continue
            q_ij = a.T @ derivatives[i] @ sigma_inv @ derivatives[j] @ a
            lam += w[i, j] * (q_ij - b[i] @ phi @ b[j])
    phi_adj = phi + 2.0 * phi @ lam @ phi
    # Guard against a numerically negative adjustment.
    phi_adj = np.where(np.diag(phi_adj)[:, None] >= 0, phi_adj, phi)
    dphi = [phi @ bi @ phi for bi in b]
    dofs = np.empty(k)
    for c in range(k):
        g = np.array([d[c, c] for d in dphi])
        denom = float(g @ w @ g)
        if denom <= 0.0:
            dofs[c] = n - k
        else:
            dofs[c] = 2.0 * phi[c, c] ** 2 / denom
    return phi_adj, np.clip(dofs, 1.0, float(n - k))


def _dependent_groups(design):
    """Find groups of columns that are linearly dependent.

    :return: list of sets of column indexes (empty when full rank)
    """
    _u, singular, vt = np.linalg.svd(design, full_matrices=False)
    if not singular.size or singular[0] == 0.0:
        return [set(range(design.shape[1]))]
    null_vectors = vt[singular < RANK_TOLERANCE * singular[0]]
    groups = []
    for vector in null_vectors:
        members = set(np.flatnonzero(np.abs(vector) > NULL_LOADING).tolist())
        merged = [g for g in groups if g & members]
        for group in merged:
            members |= group
            groups.remove(group)
        groups.append(members)
    return groups


def _merge_intervals(y, days, regressors, index):
    """Merge interval ``index`` with interval ``index + 1`` (drop the count between)."""
    y = np.concatenate([y[:index], [y[index] + y[index + 1]], y[index + 2:]])
    days = np.concatenate([days[:index], [days[index] + days[index + 1]], days[index + 2:]])
    regressors = np.vstack([
        regressors[:index], regressors[index:index + 2].sum(axis=0, keepdims=True),
        regressors[index + 2:]])
    return y, days, regressors


def estimate(y, days, regressors, confidence=0.95, min_dof=5, detect_outliers=True):
    """Estimate fixed leakage per day and real usage per recipe line.

    :param y: sequence of ``n`` unexplained usages (see module docstring),
        ordered by time; intervals must be consecutive (each starts at the count
        that ended the previous one).
    :param days: sequence of ``n`` interval lengths in days (all > 0).
    :param regressors: ``n x p`` array of recipe-line triggers (``p`` may be 0).
    :param float confidence: two-sided confidence level of the intervals.
    :param int min_dof: minimal residual degrees of freedom to report anything.
    :param bool detect_outliers: run the gross count-error test.
    :return: :class:`EstimationResult` with

        * ``status``: ``'ok'`` or ``'insufficient'``
        * ``message``: human readable reason when insufficient
        * ``dof``: residual degrees of freedom used for the t-quantile
        * ``n_intervals``: intervals used after merging rejected counts
        * ``excluded_counts``: counts rejected as gross count errors, as
          indexes in the input: ``i`` is the count that closes interval ``i``
          (``0`` to ``n - 1``), ``-1`` the count that opens interval ``0``
        * ``leakage``: coefficient dict for the fixed leakage per day
        * ``coefficients``: list of ``p`` coefficient dicts (real usage per trigger)
        * ``sigma_process``: std of random loss for one day
        * ``sigma_count``: std of one count error
    """
    y = np.asarray(y, dtype=float)
    days = np.asarray(days, dtype=float)
    n = y.size
    regressors = np.asarray(regressors, dtype=float).reshape(n, -1) if n else np.zeros((0, 0))
    p = regressors.shape[1] if n else 0
    k = p + 1
    empty = [_coefficient(None, None, None, separable=False) for _i in range(p)]

    def insufficient(message, count=n):
        return EstimationResult(
            status=STATUS_INSUFFICIENT, message=message, dof=max(count - k, 0),
            n_intervals=count, excluded_counts=[], leakage=_coefficient(None, None, None, False),
            coefficients=empty, sigma_process=None, sigma_count=None)

    if n == 0 or n - k < min_dof:
        return insufficient(
            'At least %s consecutive count intervals are needed; %s available.' % (k + min_dof, n))
    if (days <= 0).any() or not np.isfinite(days).all():
        raise ValueError('Interval lengths must be positive and finite.')
    if not (np.isfinite(y).all() and np.isfinite(regressors).all()):
        raise ValueError('Usages and triggers must be finite numbers.')

    # Counts of the current intervals, as input indexes (see ``excluded_counts``):
    # ``count_ids[j]`` opens interval ``j`` and closes interval ``j - 1``.
    count_ids = list(range(-1, n))
    excluded = []
    columns = np.column_stack([days, regressors])

    while True:
        # --- Scale to unit-sized numbers (conditioning only; undone at the end).
        col_scale = np.linalg.norm(columns, axis=0)
        col_scale[col_scale == 0.0] = 1.0
        y_scale = float(np.max(np.abs(y))) or 1.0
        design = columns / col_scale
        y_s = y / y_scale
        count_matrix = _count_error_matrix(y.size)

        # --- Detect inseparable columns on the raw (unwhitened) design: the
        # covariance is positive definite, so whitening does not change the rank.
        groups = _dependent_groups(design)
        inseparable = set().union(*groups) if groups else set()
        keep = [c for c in range(design.shape[1]) if c not in inseparable]
        # Each dependent group is replaced by the sum of its columns so that the
        # remaining (separable) estimates stay unbiased.
        reduced = [design[:, keep]] + [design[:, sorted(g)].sum(axis=1, keepdims=True) for g in groups]
        reduced = np.column_stack(reduced) if reduced else np.zeros((y.size, 0))
        if _dependent_groups(reduced):
            # Group sums can still be dependent (e.g. two groups proportional):
            # nothing reliable can be said.
            return insufficient('The sales pattern does not allow separating the recipe lines.', y.size)
        dof = y.size - reduced.shape[1]
        if dof < min_dof:
            return insufficient(
                'Not enough independent count intervals (%s degrees of freedom, %s required).'
                % (dof, min_dof), y.size)

        log_vars = _fit_variances(y_s, reduced, days, count_matrix)
        sigma = _covariance(log_vars, days, count_matrix)
        beta, _cov, _design_w, _resid_w = _gls(y_s, reduced, sigma)

        if not detect_outliers or y.size < 3:
            break
        # --- Mean-shift test for each count. A count error enters the interval
        # it closes with one sign and the interval it opens with the other; the
        # first and the latest count touch one interval only.
        chol = np.linalg.cholesky(sigma)
        best = None
        for idx in range(y.size + 1):
            dummy = np.zeros(y.size)
            if idx > 0:
                dummy[idx - 1] = 1.0
            if idx < y.size:
                dummy[idx] = -1.0
            aug = np.column_stack([reduced, dummy])
            aug_w = linalg.solve_triangular(chol, aug, lower=True, check_finite=False)
            y_w = linalg.solve_triangular(chol, y_s, lower=True, check_finite=False)
            q, r = np.linalg.qr(aug_w)
            if abs(r[-1, -1]) < RANK_TOLERANCE * np.max(np.abs(np.diag(r))):
                continue
            coef = linalg.solve_triangular(r, q.T @ y_w, check_finite=False)
            resid = y_w - aug_w @ coef
            dof_aug = y.size - aug.shape[1]
            if dof_aug <= 0:
                continue
            # Scale estimated from the data (robust to a mis-estimated sigma).
            s2 = float(resid @ resid) / dof_aug
            r_inv = linalg.solve_triangular(r, np.eye(r.shape[0]), check_finite=False)
            se = math.sqrt(max(s2 * float(r_inv[-1] @ r_inv[-1]), 1e-300))
            t_stat = abs(coef[-1]) / se
            p_value = 2.0 * stats.t.sf(t_stat, dof_aug)
            if best is None or p_value < best[1]:
                best = (idx, p_value)
        tests = y.size + 1
        if best is None or best[1] * tests >= OUTLIER_ALPHA:
            break
        if y.size - 1 - reduced.shape[1] < min_dof:
            # Removing one more count would leave too little data.
            break
        idx = best[0]
        excluded.append(count_ids.pop(idx))
        if idx == 0:
            # Wrong first count: its interval is dropped.
            y, columns = y[1:], columns[1:]
        elif idx == y.size:
            # Wrong latest count: its interval is dropped.
            y, columns = y[:-1], columns[:-1]
        else:
            y, days, columns = _merge_intervals(y, days, columns, idx - 1)
        days = columns[:, 0]

    # --- Small-sample inference, then back to original units.
    variances = np.exp(log_vars)
    cov, dofs = _small_sample_inference(reduced, sigma, variances, days, count_matrix)
    std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    estimates = {}
    for pos, col in enumerate(keep):
        factor = y_scale / col_scale[col]
        t_quantile = float(stats.t.ppf(0.5 + confidence / 2.0, dofs[pos]))
        estimates[col] = (float(beta[pos] * factor), float(std[pos] * factor), t_quantile)
    leakage = (_coefficient(*estimates[0]) if 0 in estimates
               else _coefficient(None, None, None, separable=False))
    coefficients = [
        _coefficient(*estimates[c + 1]) if c + 1 in estimates
        else _coefficient(None, None, None, separable=False)
        for c in range(p)
    ]
    sp2, sc2 = variances * y_scale ** 2
    return EstimationResult(
        status=STATUS_OK, message='', dof=int(y.size - reduced.shape[1]), n_intervals=int(y.size),
        excluded_counts=sorted(excluded), leakage=leakage, coefficients=coefficients,
        sigma_process=float(math.sqrt(sp2)), sigma_count=float(math.sqrt(sc2)))
