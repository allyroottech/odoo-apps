import { registry } from "@web/core/registry";

const PENDING = "div[name='reply_watch_pending']";
const AWAY = "div[name='reply_watch_away']";

registry.category("web_tour.tours").add("sale_absent_reply_watch_tour", {
    steps: () => [
        {
            content: "Away banner names the salesperson and the cover",
            trigger: `${AWAY}:visible:contains(SARW Salesperson):contains(is away):contains(SARW Cover)`,
        },
        {
            content: "Customer reply banner",
            trigger: `${PENDING}:visible:contains(waiting for an answer)`,
        },
        {
            content: "Mark as handled",
            trigger: `${PENDING} button[name='action_mark_reply_handled']`,
            run: "click",
        },
        {
            content: "Reply banner is gone, away banner stays",
            trigger: `.o_form_view:not(:has(${PENDING}:visible)):has(${AWAY}:visible)`,
        },
    ],
});

registry.category("web_tour.tours").add("sale_absent_reply_watch_reply_tour", {
    steps: () => [
        {
            content: "Customer reply banner",
            trigger: `${PENDING}:visible:contains(waiting for an answer)`,
        },
        {
            content: "Open the message composer",
            trigger: ".o-mail-Chatter-sendMessage",
            run: "click",
        },
        {
            content: "Write the answer",
            trigger: ".o-mail-Composer-input",
            run: "edit We can deliver next Monday.",
        },
        {
            content: "Send it",
            trigger: ".o-mail-Composer-send:enabled",
            run: "click",
        },
        {
            content: "Answer is in the chatter",
            trigger: ".o-mail-Message:contains(next Monday)",
        },
        {
            content: "Banner is gone without reloading the page",
            trigger: `.o_form_view:not(:has(${PENDING}:visible))`,
        },
    ],
});
