import { useEffect, useRef } from "react";
import { BrowserRouter, Outlet, Route, Routes, useLocation } from "react-router-dom";

import { SessionProvider } from "@/entities/session";
import { AdminEvents } from "@/features/live-updates";
import { ViewModeProvider, useViewMode } from "@/features/view-mode";
import { BlogFeedPage } from "@/pages/blog-feed";
import { BlogPostPage } from "@/pages/blog-post";
import { StatusPage } from "@/pages/status";
import { Header } from "@/widgets/navigation";
import "./styles/theme.css";
import "./styles/base.css";
import "./styles/layout.css";

function Shell() {
    const { pathname } = useLocation();
    const target = useRef<HTMLElement>(null);
    const previousPath = useRef(pathname);
    const { isStaff } = useViewMode();

    useEffect(() => {
        if (previousPath.current === pathname) return;
        previousPath.current = pathname;
        target.current?.focus({ preventScroll: true });
        window.scrollTo(0, 0);
    }, [pathname]);

    return (
        <AdminEvents enabled={isStaff}>
            <a className="skip-link" href="#main-content">
                К содержимому
            </a>
            <Header />
            <main className="main shell-container" tabIndex={-1} ref={target} id="main-content">
                <Outlet />
            </main>
        </AdminEvents>
    );
}

export function App() {
    return (
        <BrowserRouter>
            <SessionProvider>
                <ViewModeProvider>
                    <Routes>
                        <Route element={<Shell />}>
                            <Route index element={<BlogFeedPage />} />
                            <Route path="posts/:slug" element={<BlogPostPage />} />
                            <Route path="*" element={<StatusPage />} />
                        </Route>
                    </Routes>
                </ViewModeProvider>
            </SessionProvider>
        </BrowserRouter>
    );
}
