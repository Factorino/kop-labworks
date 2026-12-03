const browsers = [
    ["Edge", /\bEdg(?:e|A|iOS)?\//i],
    ["Opera", /\b(?:OPR|OPT|Opera)\//i],
    ["Яндекс Браузер", /\bYaBrowser\//i],
    ["Samsung Internet", /\bSamsungBrowser\//i],
    ["Firefox", /\b(?:Firefox|FxiOS)\//i],
    ["Chrome", /\b(?:Chrome|CriOS|HeadlessChrome)\//i],
    ["Chromium", /\bChromium\//i],
    ["Safari", /\bVersion\/[\d.]+.*\bSafari\//i],
] as const;

const systems = [
    ["Android", /\bAndroid\b/i],
    ["iOS", /\b(?:iPhone|iPad|iPod)\b/i],
    ["Windows", /\bWindows\b/i],
    ["macOS", /\b(?:Macintosh|Mac OS X)\b/i],
    ["ChromeOS", /\bCrOS\b/i],
    ["Linux", /\bLinux\b/i],
] as const;

const time = new Intl.DateTimeFormat("ru", { hour: "2-digit", minute: "2-digit" });
const monthDay = new Intl.DateTimeFormat("ru", { day: "numeric", month: "short" });
const fullDate = new Intl.DateTimeFormat("ru", { dateStyle: "short" });

export function describeSessionClient(userAgent: string | null) {
    const agent = userAgent ?? "";
    return {
        browser: browsers.find(([, pattern]) => pattern.test(agent))?.[0] ?? "Неизвестный клиент",
        system: systems.find(([, pattern]) => pattern.test(agent))?.[0],
    };
}

export function formatSessionActivity(value: string) {
    const activity = new Date(value);
    const today = new Date();
    if (activity.toDateString() === today.toDateString()) return time.format(activity);
    return (activity.getFullYear() === today.getFullYear() ? monthDay : fullDate).format(activity);
}
