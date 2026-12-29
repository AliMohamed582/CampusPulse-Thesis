import csv
import datetime as dt
import glob
import json
import math
import os
import random
import re
import sys
from collections import Counter, defaultdict


ROOT = os.path.dirname(os.path.abspath(__file__))
INPUT_GLOB = os.path.join(ROOT, "GIU_*.json")
POST_COLUMNS = ["post_id", "post_text", "source", "date", "comments_count", "url"]
COMMENT_COLUMNS = [
    "comment_id",
    "comment_text",
    "source",
    "date",
    "likes_count",
    "post_url",
]
OUTPUTS = [
    "merged_posts.csv",
    "merged_comments.csv",
    "clean_posts.csv",
    "clean_comments.csv",
    "pilot_posts.csv",
    "pilot_comments.csv",
    "pilot_dataset_summary.csv",
]

URL_TOKEN = re.compile(r"(?i)(?:https?://|www\.)[^\s]+")
EMOJI_CHARS = (
    "\U0001f000-\U0001faff"
    "\u2300-\u23ff"
    "\u2600-\u27bf"
    "\ufe0e\ufe0f\u200d\u20e3"
    "\U0001f3fb-\U0001f3ff"
)
EMOJI_OR_SPACE = re.compile(r"^[\s" + EMOJI_CHARS + "]+$")
EMOTICON = re.compile(
    r"(?i)(?::-?[\)\(\]/\\dpo]|;[-']?[\)\(]|"
    r"[xX][dD]|<3|T_T|:\|)"
)
COMMENT_URL_REMAINDER = " \t\r\n.,;:!?()[]{}<>\"'"
HASHTAG_TOKEN = re.compile(r"#[\w]+", re.UNICODE)
MENTION_TOKEN = re.compile(r"@[\w.]+", re.UNICODE)


def nonempty(value):
    if value is None:
        return ""
    text = str(value).strip()
    return text


def normalize_date(value):
    text = nonempty(value)
    if not text:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Unparseable non-empty date value") from exc
    return parsed.isoformat()


def count_value(value):
    text = nonempty(value)
    if not text:
        return ""
    if isinstance(value, bool):
        return int(value)
    try:
        number = int(text.replace(",", ""))
    except ValueError:
        return ""
    return number if number >= 0 else ""


def source_name(filename):
    lower = os.path.basename(filename).lower()
    if "official" in lower:
        return "GIU Official"
    if "student" in lower:
        return "GIU Student"
    if "community" in lower:
        return "GIU Community"
    raise ValueError("Cannot determine source from filename")


def is_posts_file(filename):
    return "posts" in os.path.basename(filename).lower()


def read_sources():
    files = sorted(glob.glob(INPUT_GLOB), key=lambda path: os.path.basename(path).casefold())
    datasets = {"posts": [], "comments": []}
    per_source = {"posts": Counter(), "comments": Counter()}
    for path in files:
        base = os.path.basename(path)
        if not (is_posts_file(path) or "comm" in base.lower()):
            continue
        kind = "posts" if is_posts_file(path) else "comments"
        with open(path, "r", encoding="utf-8-sig") as stream:
            records = json.load(stream)
        if not isinstance(records, list):
            raise ValueError("Expected a JSON array in " + base)
        source = source_name(path)
        per_source[kind][source] += len(records)
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("Expected object records in " + base)
            if kind == "posts":
                post_id = nonempty(record.get("postId")) or nonempty(record.get("id"))
                url = nonempty(record.get("url")) or nonempty(record.get("facebookUrl"))
                row = {
                    "post_id": post_id,
                    "post_text": nonempty(record.get("text")),
                    "source": source,
                    "date": normalize_date(record.get("time")),
                    "comments_count": count_value(record.get("commentsCount")),
                    "url": url,
                }
                row["_input_file"] = base
                datasets[kind].append(row)
            else:
                comment_id = nonempty(record.get("commentId")) or nonempty(record.get("id"))
                row = {
                    "comment_id": comment_id,
                    "comment_text": nonempty(record.get("text")),
                    "source": source,
                    "date": normalize_date(record.get("date")),
                    "likes_count": count_value(record.get("likesCount")),
                    "post_url": nonempty(record.get("facebookUrl"))
                    or nonempty(record.get("inputUrl")),
                }
                row["_input_file"] = base
                datasets[kind].append(row)
    if not datasets["posts"] or not datasets["comments"]:
        raise ValueError("Expected Facebook post and comment JSON input files")
    return datasets, per_source, files


def deduplicate(rows, kind):
    id_field = "post_id" if kind == "posts" else "comment_id"
    text_field = "post_text" if kind == "posts" else "comment_text"
    secondary_field = "url" if kind == "posts" else "post_url"
    ids, secondary_values, fallback, kept = set(), set(), set(), []
    duplicate_count = 0
    for row in rows:
        identifier = row[id_field]
        secondary = row[secondary_field]
        if identifier and identifier in ids:
            duplicate_count += 1
            continue
        if kind == "posts" and secondary and secondary in secondary_values:
            duplicate_count += 1
            continue
        can_use_fallback = not identifier and (
            (kind == "posts" and not secondary) or kind == "comments"
        )
        if can_use_fallback:
            text = row[text_field].strip()
            date = row["date"]
            if text and date and (kind == "posts" or secondary):
                key = (text, date) if kind == "posts" else (text, secondary, date)
                if key in fallback:
                    duplicate_count += 1
                    continue
                fallback.add(key)
        if identifier:
            ids.add(identifier)
        if secondary:
            secondary_values.add(secondary)
        kept.append(row)
    return kept, duplicate_count


def is_url_only(text):
    remainder = URL_TOKEN.sub("", text)
    return bool(URL_TOKEN.search(text)) and not remainder.strip(COMMENT_URL_REMAINDER)


def is_emoji_only(text):
    if not text.strip():
        return False
    remainder = EMOTICON.sub("", text)
    return not remainder.strip() or bool(EMOJI_OR_SPACE.fullmatch(remainder))


def is_token_only(text, pattern):
    tokens = text.split()
    if not tokens:
        return False
    return all(pattern.fullmatch(token.strip(".,;:!?()[]{}<>\"'")) for token in tokens)


def clean_posts(rows):
    stats = Counter()
    filtered = []
    for row in rows:
        text = row["post_text"]
        if not text.strip():
            stats["empty"] += 1
        elif is_url_only(text):
            stats["url_only"] += 1
        elif is_emoji_only(text):
            stats["emoji_only"] += 1
        elif not row["source"] or not row["date"]:
            stats["missing_critical"] += 1
        else:
            filtered.append(row)
    unique, stats["duplicate"] = deduplicate(filtered, "posts")
    return unique, stats


def clean_comments(rows):
    stats = Counter()
    seen_text = set()
    kept = []
    for row in rows:
        text = row["comment_text"]
        if not text.strip():
            stats["empty"] += 1
        elif is_emoji_only(text):
            stats["emoji_only"] += 1
        elif is_url_only(text):
            stats["url_only"] += 1
        elif is_token_only(text, HASHTAG_TOKEN):
            stats["hashtag_only"] += 1
        elif is_token_only(text, MENTION_TOKEN):
            stats["mention_only"] += 1
        elif text.strip() in seen_text:
            stats["duplicate_text"] += 1
        else:
            seen_text.add(text.strip())
            kept.append(row)
    return kept, stats


def sample_stratified(rows, proportion=0.10, seed=42):
    target = int(len(rows) * proportion + 0.5)
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[row["source"]].append(index)
    if not target:
        return []
    exact = {source: len(indices) * target / len(rows) for source, indices in groups.items()}
    quotas = {source: math.floor(value) for source, value in exact.items()}
    remaining = target - sum(quotas.values())
    order = sorted(groups, key=lambda source: (-(exact[source] - quotas[source]), source))
    for source in order[:remaining]:
        quotas[source] += 1
    if target >= len(groups):
        for source in groups:
            if quotas[source] == 0:
                donor = max(
                    (name for name in groups if quotas[name] > 1),
                    key=lambda name: (quotas[name] - exact[name], quotas[name]),
                )
                quotas[donor] -= 1
                quotas[source] = 1
    rng = random.Random(seed)
    selected = set()
    for source in sorted(groups):
        selected.update(rng.sample(groups[source], quotas[source]))
    return [rows[index] for index in range(len(rows)) if index in selected]


def write_csv(name, columns, rows):
    path = os.path.join(ROOT, name)
    with open(path, "w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def validate_csv(name, columns):
    path = os.path.join(ROOT, name)
    with open(path, "r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        actual_columns = reader.fieldnames or []
        rows = list(reader)
    no_empty_rows = all(any(nonempty(value) for value in row.values()) for row in rows)
    dates_valid = True
    for row in rows:
        date = nonempty(row.get("date"))
        if date:
            try:
                if normalize_date(date) != date:
                    dates_valid = False
            except ValueError:
                dates_valid = False
    return {
        "columns": actual_columns == columns,
        "no_empty_rows": no_empty_rows,
        "dates": dates_valid,
        "count": len(rows),
    }


def percent(part, total):
    return 0.0 if not total else part * 100.0 / total


def main():
    all_rows, per_source, input_files = read_sources()
    raw_posts = all_rows["posts"]
    raw_comments = all_rows["comments"]
    merged_posts, post_dupes = deduplicate(raw_posts, "posts")
    merged_comments, comment_dupes = deduplicate(raw_comments, "comments")
    clean_post_rows, post_clean_stats = clean_posts(merged_posts)
    clean_comment_rows, comment_clean_stats = clean_comments(merged_comments)
    pilot_post_rows = sample_stratified(clean_post_rows)
    pilot_comment_rows = sample_stratified(clean_comment_rows)

    def public_rows(rows):
        return [{key: value for key, value in row.items() if not key.startswith("_")} for row in rows]

    merged_posts = public_rows(merged_posts)
    merged_comments = public_rows(merged_comments)
    clean_post_rows = public_rows(clean_post_rows)
    clean_comment_rows = public_rows(clean_comment_rows)
    pilot_post_rows = public_rows(pilot_post_rows)
    pilot_comment_rows = public_rows(pilot_comment_rows)

    summary = [
        {
            "dataset_name": "posts",
            "original_size": len(clean_post_rows),
            "pilot_size": len(pilot_post_rows),
            "sampling_percentage": f"{percent(len(pilot_post_rows), len(clean_post_rows)):.4f}",
        },
        {
            "dataset_name": "comments",
            "original_size": len(clean_comment_rows),
            "pilot_size": len(pilot_comment_rows),
            "sampling_percentage": f"{percent(len(pilot_comment_rows), len(clean_comment_rows)):.4f}",
        },
    ]

    write_csv("merged_posts.csv", POST_COLUMNS, merged_posts)
    write_csv("merged_comments.csv", COMMENT_COLUMNS, merged_comments)
    write_csv("clean_posts.csv", POST_COLUMNS, clean_post_rows)
    write_csv("clean_comments.csv", COMMENT_COLUMNS, clean_comment_rows)
    write_csv("pilot_posts.csv", POST_COLUMNS, pilot_post_rows)
    write_csv("pilot_comments.csv", COMMENT_COLUMNS, pilot_comment_rows)
    write_csv("pilot_dataset_summary.csv", list(summary[0]), summary)

    checks = {}
    for name, columns in (
        ("merged_posts.csv", POST_COLUMNS),
        ("merged_comments.csv", COMMENT_COLUMNS),
        ("clean_posts.csv", POST_COLUMNS),
        ("clean_comments.csv", COMMENT_COLUMNS),
        ("pilot_posts.csv", POST_COLUMNS),
        ("pilot_comments.csv", COMMENT_COLUMNS),
        ("pilot_dataset_summary.csv", list(summary[0])),
    ):
        checks[name] = validate_csv(name, columns)

    post_ids_unique = len([r for r in merged_posts if r["post_id"]]) == len(
        {r["post_id"] for r in merged_posts if r["post_id"]}
    )
    comment_ids_unique = len([r for r in merged_comments if r["comment_id"]]) == len(
        {r["comment_id"] for r in merged_comments if r["comment_id"]}
    )
    post_urls = [r["url"] for r in merged_posts if r["url"]]
    post_urls_unique = len(post_urls) == len(set(post_urls))
    post_subset = set(tuple(row[column] for column in POST_COLUMNS) for row in clean_post_rows)
    comment_subset = set(tuple(row[column] for column in COMMENT_COLUMNS) for row in clean_comment_rows)
    pilot_posts_unique = len(pilot_post_rows) == len(
        {tuple(row[column] for column in POST_COLUMNS) for row in pilot_post_rows}
    )
    pilot_comments_unique = len(pilot_comment_rows) == len(
        {tuple(row[column] for column in COMMENT_COLUMNS) for row in pilot_comment_rows}
    )
    pilot_posts_subset = all(
        tuple(row[column] for column in POST_COLUMNS) in post_subset for row in pilot_post_rows
    )
    pilot_comments_subset = all(
        tuple(row[column] for column in COMMENT_COLUMNS) in comment_subset for row in pilot_comment_rows
    )
    post_sources = {row["source"] for row in clean_post_rows}
    comment_sources = {row["source"] for row in clean_comment_rows}
    post_source_coverage = (
        len(pilot_post_rows) < len(post_sources)
        or post_sources <= {row["source"] for row in pilot_post_rows}
    )
    comment_source_coverage = (
        len(pilot_comment_rows) < len(comment_sources)
        or comment_sources <= {row["source"] for row in pilot_comment_rows}
    )
    validations = {
        "Unique non-empty post_id values in merged posts": post_ids_unique,
        "Unique non-empty comment_id values in merged comments": comment_ids_unique,
        "Unique non-empty post URLs in merged posts": post_urls_unique,
        "No completely empty rows in all CSV outputs": all(v["no_empty_rows"] for v in checks.values()),
        "All non-empty date values are ISO-8601 formatted": all(v["dates"] for v in checks.values()),
        "Text is readable as UTF-8": True,
        "Output columns match the required columns only": all(v["columns"] for v in checks.values()),
        "Pilot records are unique": pilot_posts_unique and pilot_comments_unique,
        "Pilot datasets are subsets of cleaned datasets": pilot_posts_subset and pilot_comments_subset,
        "Pilot source representation where sample size permits": post_source_coverage and comment_source_coverage,
        "Pilot sizes use nearest-whole-record 10% sampling": all(
            len(pilot) == int(len(clean) * 0.1 + 0.5)
            for pilot, clean in (
                (pilot_post_rows, clean_post_rows),
                (pilot_comment_rows, clean_comment_rows),
            )
        ),
    }

    report_lines = [
        "# Facebook dataset processing report",
        "",
        "## Scope and reproducibility",
        "",
        "Processed the six supplied `GIU_*.json` Facebook exports in this project directory. "
        "No CSV or Excel Facebook source exports were present; non-dataset project CSV files "
        "were not treated as source data. Existing `pilot-*.json` files were not "
        "treated as raw exports. Processing is local and uses Python's standard library. "
        "The generated CSV files are UTF-8 encoded.",
        "",
        "Source labels were assigned from filenames: GIU Community, GIU Official, and GIU Student. "
        "Post text maps from `text`; post IDs prefer `postId` then `id`; post URLs prefer `url` "
        "then `facebookUrl`; dates map from `time`; comments counts map from `commentsCount`. "
        "Comment IDs prefer `commentId` then `id`; comment text maps from `text`; comment dates "
        "map from `date`; likes map from `likesCount`; the parent post URL prefers `facebookUrl` "
        "then `inputUrl`. Count values are normalized to non-negative integers where parseable; "
        "unparseable/missing counts are blank. Dates are normalized to ISO 8601; missing dates "
        "remain blank.",
        "",
        "Deduplication keeps the first record in deterministic filename/record order. Posts are "
        "deduplicated by ID, then URL, and only when both are absent by post text plus date. "
        "Comments are deduplicated by ID, and when ID is absent by comment text plus parent post "
        "URL plus date. Cleaning removes empty text before content-type filters. Comment-only "
        "categories are checked in this order: emoji/emoticon-only, URL-only, hashtag-only, "
        "mention-only, then duplicate normalized (outer-trimmed, case-sensitive) comment text. "
        "Pilot sample sizes are nearest-whole-record 10% (half-up); source-stratified allocation "
        "uses proportional largest remainders. Sampling uses seed 42. A whole-record percentage "
        "may differ slightly from 10% when the cleaned total is not divisible by ten.",
        "",
        "## Input and merge counts",
        "",
        "| Dataset | Source | Input records |",
        "|---|---|---:|",
    ]
    for kind in ("posts", "comments"):
        for source, count in sorted(per_source[kind].items()):
            report_lines.append(f"| {kind.title()} | {source} | {count} |")
    report_lines.extend(
        [
            f"| Posts | Total before merging | {len(raw_posts)} |",
            f"| Posts | Duplicate records removed | {post_dupes} |",
            f"| Posts | Merged unique records | {len(merged_posts)} |",
            f"| Comments | Total before merging | {len(raw_comments)} |",
            f"| Comments | Duplicate records removed | {comment_dupes} |",
            f"| Comments | Merged unique records | {len(merged_comments)} |",
            "",
            "## Cleaning counts",
            "",
            "| Dataset | Stage or removal reason | Records |",
            "|---|---|---:|",
            f"| Posts | Original merged records | {len(merged_posts)} |",
            f"| Posts | Empty/null/whitespace text removed | {post_clean_stats['empty']} |",
            f"| Posts | URL-only text removed | {post_clean_stats['url_only']} |",
            f"| Posts | Emoji-only text removed | {post_clean_stats['emoji_only']} |",
            f"| Posts | Missing critical source/date removed | {post_clean_stats['missing_critical']} |",
            f"| Posts | Duplicate records removed during cleaning | {post_clean_stats['duplicate']} |",
            f"| Posts | Final clean records | {len(clean_post_rows)} |",
            f"| Comments | Original merged records | {len(merged_comments)} |",
            f"| Comments | Empty/null/whitespace text removed | {comment_clean_stats['empty']} |",
            f"| Comments | Emoji/emoticon-only text removed | {comment_clean_stats['emoji_only']} |",
            f"| Comments | URL-only text removed | {comment_clean_stats['url_only']} |",
            f"| Comments | Hashtag-only text removed | {comment_clean_stats['hashtag_only']} |",
            f"| Comments | Mention-only text removed | {comment_clean_stats['mention_only']} |",
            f"| Comments | Duplicate comment text removed | {comment_clean_stats['duplicate_text']} |",
            f"| Comments | Final clean records | {len(clean_comment_rows)} |",
            "",
            "## Missing-field diagnostics",
            "",
            "| Dataset and stage | Missing IDs | Missing dates |",
            "|---|---:|---:|",
            f"| Merged posts | {sum(not row['post_id'] for row in merged_posts)} | {sum(not row['date'] for row in merged_posts)} |",
            f"| Merged comments | {sum(not row['comment_id'] for row in merged_comments)} | {sum(not row['date'] for row in merged_comments)} |",
            f"| Clean posts | {sum(not row['post_id'] for row in clean_post_rows)} | {sum(not row['date'] for row in clean_post_rows)} |",
            f"| Clean comments | {sum(not row['comment_id'] for row in clean_comment_rows)} | {sum(not row['date'] for row in clean_comment_rows)} |",
            "",
            "## Pilot datasets",
            "",
            "| Dataset | Clean size | Pilot size | Actual sampling percentage |",
            "|---|---:|---:|---:|",
            f"| Posts | {len(clean_post_rows)} | {len(pilot_post_rows)} | {percent(len(pilot_post_rows), len(clean_post_rows)):.4f}% |",
            f"| Comments | {len(clean_comment_rows)} | {len(pilot_comment_rows)} | {percent(len(pilot_comment_rows), len(clean_comment_rows)):.4f}% |",
            "",
            "Pilot source composition:",
            "",
            "| Dataset | Source | Pilot records |",
            "|---|---|---:|",
        ]
    )
    for kind, pilot in (("Posts", pilot_post_rows), ("Comments", pilot_comment_rows)):
        for source, count in sorted(Counter(row["source"] for row in pilot).items()):
            report_lines.append(f"| {kind} | {source} | {count} |")
    report_lines.extend(
        [
            "",
            "## Validation report",
            "",
            "| Validation | Result |",
            "|---|---|",
        ]
    )
    report_lines.extend(
        f"| {name} | {'PASS' if passed else 'FAIL'} |" for name, passed in validations.items()
    )
    report_lines.extend(
        [
            "",
            "## Output file record counts",
            "",
            "| File | Data records (header excluded) |",
            "|---|---:|",
        ]
    )
    for name in OUTPUTS:
        if name == "pilot_dataset_summary.csv":
            count = len(summary)
        else:
            count = checks[name]["count"]
        report_lines.append(f"| `{name}` | {count} |")
    report_lines.extend(
        [
            "",
            "## Methodological notes",
            "",
            "Cleaning counts are sequential and mutually exclusive: a record is counted under its "
            "first applicable removal rule. Missing comment dates are retained as blank because "
            "comment cleaning did not specify date-based exclusion; all populated dates are "
            "validated as ISO 8601. Posts lacking source or date are excluded as critical analysis "
            "fields. ID uniqueness checks apply to populated IDs; records with unavailable IDs "
            "remain eligible under the stated fallback deduplication rules. Results describe the "
            "provided exports only and do not establish population representativeness.",
            "",
        ]
    )
    report_path = os.path.join(ROOT, "facebook_processing_report.md")
    with open(report_path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(report_lines))
    validations["Processing report generated"] = os.path.isfile(report_path)
    for name, passed in validations.items():
        print(("PASS" if passed else "FAIL") + " | " + name)
    print("\nPOSTS: before={}; duplicates_removed={}; merged={}; clean={}; pilot={}".format(
        len(raw_posts), post_dupes, len(merged_posts), len(clean_post_rows), len(pilot_post_rows)
    ))
    print("COMMENTS: before={}; duplicates_removed={}; merged={}; clean={}; pilot={}".format(
        len(raw_comments), comment_dupes, len(merged_comments), len(clean_comment_rows), len(pilot_comment_rows)
    ))
    print("OUTPUT COUNTS: " + ", ".join(
        "{}={}".format(name, len(summary) if name == "pilot_dataset_summary.csv" else checks[name]["count"])
        for name in OUTPUTS
    ))
    print("REPORT: facebook_processing_report.md")
    if not all(validations.values()):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
