/**
 * Shelf price helpers shared by the POS patches (no dependency on the POS store).
 */

import { roundDecimals } from "@web/core/utils/numbers";

/**
 * Price the shelf promises for ``qty`` units: [price, [[minQty, price], ...]] -> price.
 * ``digits``: decimals quantities are compared at (decimal accuracy of product quantities).
 */
export function shelfPriceForQty(entry, qty, digits) {
    let price = entry[0];
    for (const [minQty, tierPrice] of entry[1] || []) {
        const gap = digits === undefined ? qty - minQty : roundDecimals(qty - minQty, digits);
        if (gap >= 0) {
            price = Math.min(price, tierPrice);
        }
    }
    return price;
}

/** Bonus of a price complaint, as the server computes it (company settings). */
export function complaintBonus(bonus, difference, round) {
    if (!bonus || difference <= 0 || !bonus.factor) {
        return 0;
    }
    let value = Math.max(difference * bonus.factor, bonus.min || 0);
    if (bonus.max) {
        value = Math.min(value, bonus.max);
    }
    return round(value);
}

/** The POS store, for components that do not hold it (the order line). */
export const shelfPos = { store: null };
