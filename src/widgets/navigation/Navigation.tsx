import { BookOpen, ChevronRight, Eye, LayoutDashboard, UserRound } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";

import { useSession } from "@/entities/session";
import { SignInForm } from "@/features/sign-in";
import { ThemeToggle } from "@/features/toggle-theme";
import { useViewMode } from "@/features/view-mode";
import { Button, Dialog, IconButton, Tooltip, useScrollingText } from "@/shared/ui";

import "./navigation.css";

export interface LoginState {
    login?: boolean;
    returnTo?: string;
}

export function Header() {
    const { session, pending } = useSession();
    const { canSwitch, isStaff, setMode } = useViewMode();
    const [manualLogin, setManualLogin] = useState(false);
    const [busy, setBusy] = useState(false);
    const button = useRef<HTMLButtonElement>(null);
    const location = useLocation();
    const navigate = useNavigate();
    const continuation = location.state as LoginState | null;
    const showLogin = !pending && !session && (manualLogin || continuation?.login);
    const modeLabel = isStaff ? "Вид читателя" : "Рабочий режим";
    const profileIcon = <UserRound size={18} aria-hidden />;
    const username = session?.user.username ?? "";
    const { handlers: usernameHandlers, text: usernameText } = useScrollingText(username);

    function closeLogin() {
        setManualLogin(false);
        if (continuation?.login) {
            navigate(location.pathname + location.search + location.hash, { replace: true });
        }
    }

    function onLogin() {
        setManualLogin(false);
        const path = continuation?.returnTo;
        const isLocal = path === "/admin" || path === "/profile" || path?.startsWith("/admin/");
        navigate(path && isLocal ? path : "/profile", { replace: Boolean(continuation?.login) });
    }

    return (
        <header className="site-header">
            <div
                className={`header-inner shell-container${canSwitch ? " header-inner--workspace" : ""}`}
            >
                <div className="header-start">
                    <Link className="brand" to="/" aria-label="Личный блог">
                        <span className="brand-mark">
                            <BookOpen size={20} aria-hidden />
                        </span>
                        <span className="brand-label">Личный блог</span>
                    </Link>
                    {isStaff && <AdminMenu permissions={session?.user.permissions ?? []} />}
                </div>
                <div className="header-actions">
                    <div
                        className="control-group profile-controls"
                        role={canSwitch ? "group" : undefined}
                        aria-label={canSwitch ? "Профиль и вид интерфейса" : undefined}
                    >
                        <Tooltip label="Профиль">
                            {session ? (
                                <Link
                                    className="button button--quiet control-group__icon profile-controls__profile"
                                    aria-label={`Профиль ${username}`}
                                    to="/profile"
                                    {...usernameHandlers}
                                >
                                    {profileIcon}
                                    {usernameText}
                                </Link>
                            ) : (
                                <Button
                                    className="control-group__icon"
                                    aria-label="Профиль"
                                    ref={button}
                                    disabled={pending}
                                    aria-haspopup="dialog"
                                    onClick={() => setManualLogin(true)}
                                >
                                    {profileIcon}
                                </Button>
                            )}
                        </Tooltip>
                        {canSwitch && (
                            <div className="profile-controls__mode">
                                <IconButton
                                    className="control-group__icon"
                                    label={modeLabel}
                                    onClick={() => setMode(isStaff ? "reader" : "staff")}
                                >
                                    {isStaff ? (
                                        <Eye size={18} aria-hidden />
                                    ) : (
                                        <LayoutDashboard size={18} aria-hidden />
                                    )}
                                </IconButton>
                            </div>
                        )}
                    </div>
                    <ThemeToggle />
                </div>
            </div>
            {showLogin && (
                <Dialog title="Вход в профиль" anchor={button} onClose={closeLogin} busy={busy}>
                    <SignInForm onSuccess={onLogin} onBusyChange={setBusy} onCancel={closeLogin} />
                </Dialog>
            )}
        </header>
    );
}

function AdminMenu({ permissions }: { permissions: string[] }) {
    const id = useId();
    const trigger = useRef<HTMLButtonElement>(null);
    const menu = useRef<HTMLDivElement>(null);
    const shownOnHover = useRef(false);
    const [open, setOpen] = useState(false);
    const [pinned, setPinned] = useState(false);

    function close() {
        shownOnHover.current = false;
        setPinned(false);
        setOpen(false);
    }

    useEffect(() => {
        if (!open) return;
        function clickOutside(event: PointerEvent) {
            if (event.target instanceof Node && !menu.current?.contains(event.target)) close();
        }
        document.addEventListener("pointerdown", clickOutside);
        return () => document.removeEventListener("pointerdown", clickOutside);
    }, [open]);

    return (
        <div
            ref={menu}
            className="admin-disclosure"
            onPointerEnter={(event) => {
                if (event.pointerType === "mouse" && !pinned) {
                    shownOnHover.current = true;
                    setOpen(true);
                }
            }}
            onPointerLeave={(event) => {
                if (
                    event.pointerType === "mouse" &&
                    !pinned &&
                    !menu.current?.contains(document.activeElement)
                )
                    close();
            }}
            onBlur={(event) => {
                if (
                    !event.currentTarget.contains(event.relatedTarget) &&
                    !event.currentTarget.matches(":hover")
                )
                    close();
            }}
            onKeyDown={(event) => {
                if (event.key === "Escape" && open) {
                    event.stopPropagation();
                    close();
                    trigger.current?.focus();
                }
            }}
        >
            <Button
                className="admin-trigger"
                ref={trigger}
                aria-expanded={open}
                aria-controls={id}
                onClick={() => {
                    if (open && !shownOnHover.current) close();
                    else {
                        shownOnHover.current = false;
                        setPinned(true);
                        setOpen(true);
                    }
                }}
            >
                Админка <ChevronRight size={16} aria-hidden />
            </Button>
            <div className="admin-navigation" hidden={!open}>
                <nav id={id} aria-label="Админка">
                    <NavLink to="/admin/posts" onClick={close}>
                        Записи
                    </NavLink>
                    {permissions.includes("manage_channels") && (
                        <NavLink to="/admin/channels" onClick={close}>
                            Каналы
                        </NavLink>
                    )}
                    {permissions.includes("manage_staff") && (
                        <NavLink to="/admin/users" onClick={close}>
                            Сотрудники
                        </NavLink>
                    )}
                </nav>
            </div>
        </div>
    );
}
