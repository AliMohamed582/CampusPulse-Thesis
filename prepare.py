"""Join the project's result files into one dashboard file, without names or phone numbers."""
import io
import json
import sys
import zipfile
from pathlib import Path
import pandas as pd
from core import redact

NAMES = {"GIU Official": "Official page", "GIU Student": "Students group", "GIU Community": "Community group"}
RAW_POSTS = ["GIU_official _Posts.json", "GIU_Students posts.json", "GIU_community posts.json"]
RAW_COMMENTS = ["GIU_Official comm.json", "GIU_Student comm.json", "GIU_Community comm.json"]


def reader(path):
    """Return a function that gets a file's bytes by name from a folder or a .zip."""
    path = Path(path)
    if path.is_dir():
        files = {f.name: f for f in path.rglob("*") if f.is_file()}
        return lambda name: files[name].read_bytes()
    z = zipfile.ZipFile(path)
    files = {Path(n).name: n for n in z.namelist() if not n.endswith("/")}
    return lambda name: z.read(files[name])


def media_format(row):
    media = row.get("media") if isinstance(row.get("media"), list) else []
    kinds = {str(m.get("__typename")) for m in media if isinstance(m, dict)}
    if row.get("isVideo") is True or "Video" in kinds:
        return "Video"
    return "Album" if len(media) > 1 else "Single image" if media else "Text or link"


def build(path):
    get = reader(path)
    csv = lambda name: pd.read_csv(io.BytesIO(get(name)), dtype={"comment_id": str})
    raw = lambda names: pd.concat([pd.DataFrame(json.loads(get(n))) for n in names], ignore_index=True)
    num = lambda s: pd.to_numeric(s, errors="coerce")

    p, rp = csv("classified_posts.csv"), raw(RAW_POSTS)
    rp = pd.DataFrame({"url": rp["url"], "likes": num(rp["likes"]).fillna(num(rp["likesCount"])),
                       "shares": num(rp["shares"]).fillna(num(rp["sharesCount"])),
                       # Facebook leaves the count out when it is zero
                       "replies": num(rp["comments"]).fillna(num(rp["commentsCount"])).fillna(0),
                       "format": rp.apply(media_format, axis=1)}).drop_duplicates("url")
    p = p.merge(rp, on="url", how="left")
    posts = pd.DataFrame({"id": p["post_id"], "post_id": p["url"], "type": "post", "source": p["source"].map(NAMES),
                          "date": p["date"], "text": p["post_text"], "url": p["url"], "topic": p["assigned_topic"],
                          "likes": p["likes"], "shares": p["shares"], "replies": p["replies"], "format": p["format"],
                          "by_giu": p["source"].eq("GIU Official")})

    c, rc = csv("sentiment_comments.csv"), raw(RAW_COMMENTS)
    rc = rc[num(rc["threadingDepth"]).eq(0)].drop_duplicates("commentId")
    page = rc["author"].map(lambda a: isinstance(a, dict) and "German International University" in str(a.get("name")))
    rc = pd.DataFrame({"comment_id": rc["commentId"].astype(str), "comment_url": rc["commentUrl"],
                       "replies": num(rc["commentsCount"]).fillna(0), "by_giu": page})
    c = c.merge(rc, on="comment_id", how="left")
    comments = pd.DataFrame({"id": c["comment_id"], "post_id": c["post_url"], "type": "comment",
                             "source": c["source"].map(NAMES), "date": c["date"], "text": c["comment_text"],
                             "url": c["comment_url"].fillna(c["post_url"]), "sentiment": c["sentiment"],
                             "p_negative": c["probability_negative"].round(3), "likes": c["likes_count"],
                             "replies": c["replies"], "by_giu": c["by_giu"].eq(True)})
    out = pd.concat([posts, comments], ignore_index=True)
    out["text"] = out["text"].map(redact)
    return out


if __name__ == "__main__":
    data = build(sys.argv[1])
    data.to_csv("campuspulse_data.csv", index=False, encoding="utf-8-sig")
    print(f"Saved campuspulse_data.csv: {(data.type == 'post').sum():,} posts and {(data.type == 'comment').sum():,} comments")

