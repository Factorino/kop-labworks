import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp } from "lucide-react";
import { useId, useRef, useState } from "react";

import { mediaUrl } from "@/entities/media/@x/post";
import { Dialog } from "@/shared/ui";
import type { PostImage } from "./model";

import "./gallery.css";

const thumbnailOffsets = [-2, -1, 0, 1, 2];

export function PostGallery({
    images,
    feedPreview = false,
}: {
    images: PostImage[];
    feedPreview?: boolean;
}) {
    const [selected, setSelected] = useState(0);
    const [previewOpen, setPreviewOpen] = useState(false);
    const count = images.length;
    const active = Math.min(selected, count - 1);
    const image = images[active];
    if (!image) return null;

    const multiple = count > 1;
    const cover = feedPreview && multiple;
    const reserveCaption = cover && images.some((photo) => photo.caption);

    function move(step: number) {
        setSelected((active + step + count) % count);
    }

    return (
        <div
            className="post-gallery"
            role={multiple ? "group" : undefined}
            aria-label={multiple ? "Фотографии записи" : undefined}
            onKeyDown={(event) => {
                if (!multiple || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
                event.preventDefault();
                move(event.key === "ArrowLeft" ? -1 : 1);
            }}
        >
            <figure className={cover ? "post-gallery__feed-preview" : undefined}>
                <GalleryStage
                    images={images}
                    image={image}
                    active={active}
                    onSelect={setSelected}
                    onMove={move}
                    onOpen={() => setPreviewOpen(true)}
                />
                {(image.caption || multiple) && (
                    <figcaption
                        className={`post-gallery__caption${reserveCaption ? " post-gallery__caption--reserved" : ""}`}
                        aria-live={multiple && !previewOpen ? "polite" : undefined}
                        aria-atomic={multiple || undefined}
                    >
                        {multiple && (
                            <span className="visually-hidden">
                                Фото {active + 1} из {count}. {image.alt}{" "}
                            </span>
                        )}
                        {image.caption && (
                            <span className="post-gallery__caption-text">{image.caption}</span>
                        )}
                    </figcaption>
                )}
            </figure>
            {previewOpen && (
                <Dialog
                    title="Просмотр фото"
                    className="photo-viewer"
                    onClose={() => setPreviewOpen(false)}
                >
                    <figure>
                        <GalleryStage
                            images={images}
                            image={image}
                            active={active}
                            onSelect={setSelected}
                            onMove={move}
                        />
                        {image.caption && (
                            <figcaption className="post-gallery__caption">
                                {image.caption}
                            </figcaption>
                        )}
                    </figure>
                    {multiple && (
                        <span className="visually-hidden" role="status" aria-atomic="true">
                            Фото {active + 1} из {count}. {image.alt}
                        </span>
                    )}
                </Dialog>
            )}
        </div>
    );
}

function GalleryStage({
    images,
    image,
    active,
    onSelect,
    onMove,
    onOpen,
}: {
    images: PostImage[];
    image: PostImage;
    active: number;
    onSelect: (index: number) => void;
    onMove: (step: number) => void;
    onOpen?: () => void;
}) {
    const [thumbnailsOpen, setThumbnailsOpen] = useState(true);
    const [hoveringControls, setHoveringControls] = useState(false);
    const controls = useRef<HTMLDivElement>(null);
    const thumbnailsId = useId();
    const count = images.length;
    const multiple = count > 1;
    const visibleCount = Math.min(count, thumbnailOffsets.length);
    const previousCount = Math.floor((visibleCount - 1) / 2);
    const nextCount = Math.floor(visibleCount / 2);
    const photo = (
        <img
            className="post-gallery__image"
            src={mediaUrl(image.media_id)}
            alt={image.alt ?? ""}
            loading={onOpen ? "lazy" : undefined}
        />
    );

    return (
        <div
            className={`post-gallery__stage${multiple ? " post-gallery__stage--multiple" : ""}`}
            onPointerMove={(event) => {
                if (event.pointerType !== "mouse" || !controls.current) return;
                setHoveringControls(event.clientY >= controls.current.getBoundingClientRect().top);
            }}
            onPointerLeave={() => setHoveringControls(false)}
        >
            {onOpen ? (
                <button
                    type="button"
                    className="post-gallery__open"
                    aria-label={image.alt ? `Открыть фото — ${image.alt}` : "Открыть фото"}
                    aria-haspopup="dialog"
                    onClick={() => {
                        setHoveringControls(false);
                        onOpen();
                    }}
                >
                    {photo}
                </button>
            ) : (
                photo
            )}
            {multiple && (
                <>
                    <button
                        type="button"
                        className="post-gallery__arrow post-gallery__arrow--previous"
                        aria-label="Предыдущее фото"
                        onClick={() => onMove(-1)}
                    >
                        <ChevronLeft size={20} aria-hidden />
                    </button>
                    <button
                        type="button"
                        className="post-gallery__arrow post-gallery__arrow--next"
                        aria-label="Следующее фото"
                        onClick={() => onMove(1)}
                    >
                        <ChevronRight size={20} aria-hidden />
                    </button>
                    <div
                        className="post-gallery__controls"
                        ref={controls}
                        data-hovered={hoveringControls || undefined}
                    >
                        <button
                            type="button"
                            className="post-gallery__toggle"
                            aria-label={
                                thumbnailsOpen ? "Свернуть миниатюры" : "Показать миниатюры"
                            }
                            aria-controls={thumbnailsId}
                            aria-expanded={thumbnailsOpen}
                            onClick={() => setThumbnailsOpen(!thumbnailsOpen)}
                        >
                            {thumbnailsOpen ? (
                                <ChevronDown size={16} aria-hidden />
                            ) : (
                                <ChevronUp size={16} aria-hidden />
                            )}
                        </button>
                        <div
                            id={thumbnailsId}
                            className="post-gallery__thumbnails"
                            role="group"
                            aria-label="Выбор фото"
                            hidden={!thumbnailsOpen}
                        >
                            {thumbnailOffsets.map((offset) => {
                                if (offset < -previousCount || offset > nextCount) {
                                    return <span key={`empty-${offset}`} aria-hidden />;
                                }
                                const index = (active + offset + count) % count;
                                const thumbnail = images[index];
                                if (!thumbnail) return null;
                                return (
                                    <button
                                        key={index}
                                        className="post-gallery__thumbnail"
                                        data-edge={
                                            count > visibleCount && Math.abs(offset) === 2
                                                ? offset < 0
                                                    ? "start"
                                                    : "end"
                                                : undefined
                                        }
                                        type="button"
                                        aria-label={`Фото ${index + 1} из ${count}`}
                                        aria-current={index === active ? "true" : undefined}
                                        onClick={() => onSelect(index)}
                                    >
                                        <img
                                            src={mediaUrl(thumbnail.media_id)}
                                            alt=""
                                            loading="lazy"
                                        />
                                    </button>
                                );
                            })}
                        </div>
                    </div>
                </>
            )}
        </div>
    );
}
