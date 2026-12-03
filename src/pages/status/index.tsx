import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";

export function StatusPage({ forbidden = false }: { forbidden?: boolean }) {
    return (
        <section className="stack status-page">
            <h1>{forbidden ? "Доступ ограничен" : "Страница не найдена"}</h1>
            <Link className="button button--quiet" to={forbidden ? "/admin/posts" : "/"}>
                <ArrowLeft size={16} aria-hidden />
                {forbidden ? "К списку записей" : "В блог"}
            </Link>
        </section>
    );
}
