import { ArrowLeft, CircleAlert, LoaderCircle } from "lucide-react";

import { HttpError } from "@/shared/api";
import { Button } from "./Controls";

const errors: Record<string, string> = {
    stale_revision_error: "Запись изменилась после открытия. Ваши правки остались в форме.",
    already_exists_error: "Такое значение уже используется.",
    empty_post_error: "Добавьте содержимое записи перед публикацией.",
    csrf_validation_error: "Не удалось подтвердить сессию. Обновите страницу и попробуйте снова.",
    channel_inactive_error: "Один из выбранных каналов неактивен. Проверьте выбор.",
    channel_auth_error: "Проверьте токен и права на публикацию в канале.",
    unsupported_media_error: "Этот формат изображения не поддерживается.",
    wrong_current_password_error: "Текущий пароль введён неверно.",
    invalid_link: "В записи есть ссылка с недопустимым адресом.",
    empty_title: "Введите заголовок записи.",
    media_too_large_error: "Размер изображения превышает допустимый.",
};

function describe(error: unknown) {
    if (!(error instanceof HttpError))
        return "Не удалось связаться с сервером. Попробуйте ещё раз.";
    if (
        error.code === "already_exists_error" &&
        error.detail &&
        typeof error.detail === "object"
    ) {
        if ("slug" in error.detail) return "Этот адрес уже используется другой записью.";
        if ("destination" in error.detail) return "Этот канал уже подключён.";
        if ("username" in error.detail) return "Этот логин уже используется.";
    }
    if (error.code && Object.hasOwn(errors, error.code)) return errors[error.code];
    switch (error.status) {
        case 400:
            return "Проверьте введённые данные.";
        case 401:
            return "Проверьте логин и пароль или войдите снова.";
        case 403:
            return "Операция недоступна с текущими правами.";
        case 404:
            return "Запрошенные данные не найдены.";
        case 409:
            return "Данные уже изменились или действие недоступно в текущем состоянии.";
        case 413:
            return "Размер изображения превышает допустимый.";
        case 415:
            return "Этот формат изображения не поддерживается.";
        case 422:
            return "Сервер отклонил введённые данные. Проверьте поля и вложения.";
        default:
            return "Сервер временно недоступен. Попробуйте ещё раз.";
    }
}

export function ErrorMessage({ error, retry }: { error: unknown; retry?: () => void }) {
    if (error == null) return null;
    return (
        <div className="error-message" role="alert">
            <CircleAlert size={18} aria-hidden />
            <span>{describe(error)}</span>
            {retry && <Button onClick={retry}>Повторить</Button>}
        </div>
    );
}

export function Loading() {
    return (
        <p className="loading" role="status">
            <LoaderCircle className="spinner" size={18} aria-hidden /> Загрузка…
        </p>
    );
}

export function EmptyState({ children }: { children: string }) {
    return <p className="empty-state">{children}</p>;
}

export function Pagination({
    page,
    total,
    pending,
    onChange,
}: {
    page: number;
    total: number;
    pending: boolean;
    onChange: (page: number) => void;
}) {
    if (page === 1 && total <= 1) return null;
    return (
        <nav className="pagination" aria-label="Страницы списка">
            <Button disabled={pending || page <= 1} onClick={() => onChange(page - 1)}>
                <ArrowLeft size={16} aria-hidden />
                Назад
            </Button>
            <span className="muted" aria-live="polite">
                {page} из {Math.max(page, total)}
            </span>
            <Button disabled={pending || page >= total} onClick={() => onChange(page + 1)}>
                Дальше
            </Button>
        </nav>
    );
}
