/**
 * Pure helpers of the expiry markdown (no POS state), mirrored by the server
 * in ``pos.expiry.markdown.rule`` (``_get_tier``) and ``pos.order.line``
 * (``_get_expiry_markdown_check``).
 */

const { DateTime } = luxon;

/** Today's date (ISO) in ``tz``, the company timezone sent by the server. */
export function todayIn(tz) {
    const now = DateTime.now().setZone(tz || "UTC");
    return (now.isValid ? now : DateTime.utc()).toISODate();
}

/** Whole days from ``today`` to ``date`` (ISO dates); negative once passed. */
export function daysBetween(today, date) {
    return Math.round(DateTime.fromISO(date).diff(DateTime.fromISO(today), "days").days);
}

/** Tier with the smallest threshold still >= ``daysLeft`` (tiers sorted ascending). */
export function getTier(rule, daysLeft) {
    return rule?.tiers.find((tier) => tier.days_left >= daysLeft) || null;
}

/**
 * Markdown of a line from the markdown of each of its lots.
 *
 * A blocked lot decides; otherwise the smallest markdown does (a lot without
 * markdown counts as 0), so a line is never marked down more than its
 * freshest item allows.
 *
 * @param {Array<{lotName, date, daysLeft, tier}>} lots
 * @returns {{blocked: boolean, discount: number, date: string|null, daysLeft: number|null, lotName: string|null}}
 */
export function decideLineMarkdown(lots) {
    let decisive = null;
    for (const lot of lots) {
        const blocked = lot.tier?.action === "block";
        const discount = lot.tier?.action === "discount" ? lot.tier.discount : 0;
        const better =
            !decisive ||
            (blocked && !decisive.blocked) ||
            (blocked === decisive.blocked && discount < decisive.discount);
        if (better) {
            decisive = { blocked, discount, date: lot.date, daysLeft: lot.daysLeft, lotName: lot.lotName };
        }
    }
    return decisive || { blocked: false, discount: 0, date: null, daysLeft: null, lotName: null };
}
