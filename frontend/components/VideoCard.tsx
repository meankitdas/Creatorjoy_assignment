import { VideoMetadata } from "@/lib/api";

function fmt(n?: number | null): string {
  if (n === null || n === undefined) return "N/A";
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return String(n);
}

function fmtDate(d?: string | null): string {
  if (!d) return "N/A";
  // yt-dlp returns YYYYMMDD
  if (/^\d{8}$/.test(d)) {
    return `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}`;
  }
  return d;
}

function fmtDuration(s?: number | null): string {
  if (s === null || s === undefined) return "N/A";
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}

export default function VideoCard({ video }: { video: VideoMetadata }) {
  return (
    <div className="card video-card">
      <span className={`tag ${video.video_id}`}>VIDEO {video.video_id}</span>

      {video.thumbnail ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          className="thumb"
          src={video.thumbnail}
          alt={video.title || "thumbnail"}
          referrerPolicy="no-referrer"
        />
      ) : (
        <div className="thumb" />
      )}

      <h3>{video.title || "Untitled"}</h3>

      <div className="creator-row">
        <span>
          {video.platform} · {video.creator || "Unknown creator"}
        </span>
        {video.creator_url && (
          <a href={video.creator_url} target="_blank" rel="noreferrer">
            profile ↗
          </a>
        )}
      </div>

      <div className="stats">
        <div className="stat highlight">
          <div className="label">Engagement Rate</div>
          <div className="value">
            {video.engagement_rate !== null &&
            video.engagement_rate !== undefined
              ? `${video.engagement_rate}%`
              : "N/A"}
          </div>
        </div>
        <div className="stat">
          <div className="label">Followers</div>
          <div className="value">{fmt(video.follower_count)}</div>
        </div>
        <div className="stat">
          <div className="label">Views</div>
          <div className="value">{fmt(video.views)}</div>
        </div>
        <div className="stat">
          <div className="label">Likes</div>
          <div className="value">{fmt(video.likes)}</div>
        </div>
        <div className="stat">
          <div className="label">Comments</div>
          <div className="value">{fmt(video.comments)}</div>
        </div>
        <div className="stat">
          <div className="label">Duration</div>
          <div className="value">{fmtDuration(video.duration_seconds)}</div>
        </div>
      </div>

      <div style={{ marginTop: 8, fontSize: 11, color: "var(--muted)" }}>
        Uploaded {fmtDate(video.upload_date)} · transcript:{" "}
        {video.transcript_available
          ? `${video.transcript_chars} chars (${video.transcript_source})`
          : "unavailable"}
      </div>

      {video.hashtags.length > 0 && (
        <div className="hashtags">
          {video.hashtags.slice(0, 12).map((h) => (
            <span className="h" key={h}>
              #{h}
            </span>
          ))}
        </div>
      )}

      {video.notes.map((n, i) => (
        <div className="note" key={i}>
          ⚠ {n}
        </div>
      ))}
    </div>
  );
}
