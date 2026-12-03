import { BookOpen } from "lucide-react";
import { Link } from "react-router-dom";
import { ThemeToggle } from "@/features/toggle-theme";
import "./navigation.css";

export function Header() {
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
                    <ThemeToggle />
                </div>
            </div>
        </header>
    );
}
