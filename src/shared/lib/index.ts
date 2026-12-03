export { useAction } from "./use-action";
export { useResource } from "./use-resource";

const date = new Intl.DateTimeFormat("ru", { dateStyle: "long" });
const dateTime = new Intl.DateTimeFormat("ru", { dateStyle: "short", timeStyle: "short" });

export function formatDate(value: string) {
    return date.format(new Date(value));
}

export function formatDateTime(value: string) {
    return dateTime.format(new Date(value));
}

export function safeLink(value: string, allowMail = false) {
    try {
        const { protocol } = new URL(value);
        if (
            protocol === "http:" ||
            protocol === "https:" ||
            (allowMail && protocol === "mailto:")
        ) {
            return value;
        }
    } catch {
        return null;
    }
    return null;
}

export function containsPattern(value: string) {
    return `%${value.replace(/[\\%_]/g, "\\$&")}%`;
}
