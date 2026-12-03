import { lazy, Suspense, useEffect, useRef } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";

import { SessionProvider, useSession } from "@/entities/session";
import { AdminEvents } from "@/features/live-updates";
import { ViewModeProvider, useViewMode } from "@/features/view-mode";
import { AccountPage } from "@/pages/account";
import { BlogFeedPage } from "@/pages/blog-feed";
import { BlogPostPage } from "@/pages/blog-post";
import { ChannelsPage } from "@/pages/channels";
import { PostListPage } from "@/pages/post-list";
import { StaffPage } from "@/pages/staff";
import { StatusPage } from "@/pages/status";
import { ErrorMessage, Loading } from "@/shared/ui";
import { Header, type LoginState } from "@/widgets/navigation";
import "./styles/theme.css";
import "./styles/base.css";
import "./styles/layout.css";

const PostEditorPage = lazy(async () => {
    const { PostEditorPage } = await import("@/pages/post-editor");
    return { default: PostEditorPage };
});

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

function RequireSession() {
    const { session, pending, error, refresh } = useSession();
    const { pathname, search } = useLocation();

    if (pending) return <Loading />;
    if (error != null) return <ErrorMessage error={error} retry={refresh} />;
    if (!session) {
        const state: LoginState = { login: true, returnTo: pathname + search };
        return <Navigate to="/" replace state={state} />;
    }
    return <Outlet />;
}

function RequirePermission({ permission }: { permission: string }) {
    const { session } = useSession();
    return session?.user.permissions.includes(permission) ? <Outlet /> : <StatusPage forbidden />;
}

function LoginRedirect() {
    const { session, pending } = useSession();
    const { state } = useLocation();
    const from = (state as { from?: string } | null)?.from;

    if (pending) return <Loading />;
    if (session) return <Navigate to="/profile" replace />;
    const login: LoginState = { login: true, ...(from ? { returnTo: from } : {}) };
    return <Navigate to="/" replace state={login} />;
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
                            <Route path="login" element={<LoginRedirect />} />
                            <Route element={<RequireSession />}>
                                <Route path="profile" element={<AccountPage />} />
                                <Route path="admin">
                                    <Route
                                        index
                                        element={<Navigate to="/admin/posts" replace />}
                                    />
                                    <Route
                                        element={<RequirePermission permission="view_drafts" />}
                                    >
                                        <Route path="posts" element={<PostListPage />} />
                                        <Route
                                            path="posts/:postId"
                                            element={
                                                <Suspense fallback={<Loading />}>
                                                    <PostEditorPage />
                                                </Suspense>
                                            }
                                        />
                                    </Route>
                                    <Route
                                        element={<RequirePermission permission="manage_posts" />}
                                    >
                                        <Route
                                            path="posts/new"
                                            element={
                                                <Suspense fallback={<Loading />}>
                                                    <PostEditorPage create />
                                                </Suspense>
                                            }
                                        />
                                    </Route>
                                    <Route
                                        element={
                                            <RequirePermission permission="manage_channels" />
                                        }
                                    >
                                        <Route path="channels" element={<ChannelsPage />} />
                                    </Route>
                                    <Route
                                        element={<RequirePermission permission="manage_staff" />}
                                    >
                                        <Route path="users" element={<StaffPage />} />
                                    </Route>
                                    <Route
                                        path="account"
                                        element={<Navigate to="/profile" replace />}
                                    />
                                    <Route path="*" element={<StatusPage />} />
                                </Route>
                            </Route>
                            <Route path="*" element={<StatusPage />} />
                        </Route>
                    </Routes>
                </ViewModeProvider>
            </SessionProvider>
        </BrowserRouter>
    );
}
