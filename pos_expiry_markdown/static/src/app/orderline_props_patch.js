import { patch } from "@web/core/utils/patch";
import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";

/** Odoo 18 checks the keys of the line data: accept the markdown label. */
patch(Orderline, {
    props: {
        ...Orderline.props,
        line: {
            ...Orderline.props.line,
            shape: {
                ...Orderline.props.line.shape,
                expiryMarkdownLabel: { type: String, optional: true },
            },
        },
    },
});
