import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

const root = document.getElementById("root");
if (!root) {
    throw new Error("Missing application root");
}

createRoot(root).render(
    <StrictMode>
        <h1>Агрегатор личного блога</h1>
    </StrictMode>,
);
