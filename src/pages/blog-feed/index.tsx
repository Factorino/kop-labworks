import { PostFeed } from "@/widgets/post-feed";

import "./feed-page.css";

export function BlogFeedPage() {
    return (
        <div className="reading-column feed-page">
            <h1>Записи блога</h1>
            <PostFeed />
        </div>
    );
}
