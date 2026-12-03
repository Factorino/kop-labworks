import { BookOpen, UserRound } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useSession } from "@/entities/session";
import { SignInForm } from "@/features/sign-in";
import { ThemeToggle } from "@/features/toggle-theme";
import { Button, Dialog, Tooltip, useScrollingText } from "@/shared/ui";

import "./navigation.css";

export interface LoginState {
    login?: boolean;
    returnTo?: string;
}

export function Header() {
    const { session, pending } = useSession();
    const [manualLogin, setManualLogin] = useState(false);
    const [busy, setBusy] = useState(false);
    const button = useRef<HTMLButtonElement>(null);
    const location = useLocation();
    const navigate = useNavigate();
    const continuation = location.state as LoginState | null;
    const showLogin = !pending && !session && (manualLogin || continuation?.login);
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
        const isLocal = path === "/profile";
        navigate(path && isLocal ? path : "/profile", { replace: Boolean(continuation?.login) });
    }

    return (
        <header className="site-header">
            <div className="header-inner shell-container">
                <div className="header-start">
                    <Link className="brand" to="/" aria-label="Личный блог">
                        <span className="brand-mark">
                            <BookOpen size={20} aria-hidden />
                        </span>
                        <span className="brand-label">Личный блог</span>
                    </Link>
                </div>
                <div className="header-actions">
                    <div className="control-group profile-controls">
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
