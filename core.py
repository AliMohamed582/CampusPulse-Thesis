"""CampusPulse analytics: themes, response gaps, actions and content results. No interface code."""
import re
import unicodedata
import warnings
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

warnings.filterwarnings("ignore", message=".*has match groups.*")  # groups here are only for alternation

SENTIMENTS = ["Negative", "Neutral", "Positive"]
UNSORTED = "Unsorted"

# ---------- text ----------
_AR = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ـ": None})
_MARKS = re.compile(r"[\u064B-\u0652\u0670\u200e\u200f\u202a-\u202e]")


def norm(text):
    """Lower-case and unify Arabic spelling so one pattern matches the common variants."""
    return re.sub(r"\s+", " ", _MARKS.sub("", unicodedata.normalize("NFKC", str(text))).translate(_AR).lower()).strip()


# Patterns are matched against norm(text): write alef as ا, taa marbuta as ه, final yaa as ي.
# Order matters: when two themes match equally often, the earlier one wins.
THEMES = {
    "Scams and impersonation": r"نصاب|احتيال|\bscam|\bfraud|impersonat",
    "Reaching the university": r"محدش (بي)?رد|محدش يرد|كلمتهم كتير|(مش|ولا) (لاقيه|لاقي|عارفين نوصل ل) ?حد|no ?one (is )?(repl|respond)|مش بيرد|لا احد يرد|ولا حد بيرد|ما ?بيردو?ش|مبيردو?ش|(ن|ا)تواصل مع (ال|شخص|dr|اداره|admission)|اتواصل معاه|احد يرد|by phone|via phone|emails? .{0,40}(aren.?t|not) answer|need to contact|التواصل مع(كم| الجامعه| الاداره)|خط ساخن|hot ?line|no ?one (answers|repl)|not answering|no (reply|response|answer)\b|can.?t reach|how (can|do) (i|we) (contact|reach)|(didn.?t|did not|haven.?t|have not) receive|رقم الجامعه|رقم .{0,40}(مغلق|غير متاح)|شوون الطلبه|شيون الطلبه|شيون الطلاب",
    "Transport and parking": r"\bbus(es)?\b|transport|shuttle|parking|اتوبيس|\bباص|الباص|باصات|مواصلات|باركينج|توصيل",
    "Scholarships": r"scholarship|منحه|\bمنح\b|المنح|financial aid",
    "Fees, deposits and refunds": r"\bfees?\b|tuition|payment|install?ment|deposit|refund|مصاريف|مصروفات|المصروفات|ديبوزيت|استرداد|هتسترد|\bقسط|اقساط|الدفع|بندفع|بيندفع",
    "Engineers syndicate recognition": r"نقابه|syndicate",
    "Student ID and documents": r"كارنيه|\bid card|student id|\bختم|مختوم|توثيق|اوثق|طوابع|بيان نجاح|طلب الافاده|افاده من|تجنيد|تاجيل الجيش|\bdocuments?\b|\bالورق\b|\bاوراق|معادله|certificate of",
    "Registration, schedule and portal": r"\bregister(ing|ed)?\b|registration|add.?drop|\bschedule|portal|calendar|log ?in\b|upload|تسجيل المواد|الجدول|جدول|\bجداول|بورتال|الموقع|السيستم|\bسيستم|الدراسه (هتبدا|تبدا)|بدايه الدراسه|بدء الدراسه",
    "Admissions and placement tests": r"admission|\bapply|applicant|application|aptitude|entrance|placement test|acceptance|accepted|early admission|\bigcse\b|\bsat\b|\best\b|\bact\b|american diploma|التقديم|تقديم|اقدم|مقدمين|\bقبول|القبول|اتقبل|يتقبل|تنسيق|امتحان القدرات|minimum|مينيمم|الحد الادني|مجموع|\biq\b|تحويل|\bاحول|حولت|switch from|transfer",
    "Study abroad": r"abroad|berlin|\bgermany|erasmus|exchange (program|student)|المانيا|برلين|السفر|سفريه",
    "Housing": r"housing|\bdorm|accommodation|hostel|سكن",
    "Careers and internships": r"career|internship|\bjobs?\b|employ|recruit|hiring|تدريب صيفي|توظيف|وظيفه|وظايف|فرص عمل|عضو هيئه تدريس",
    "Courses, exams and grades": r"course|lecture|\bexams?\b|quiz|midterm|\bfinals?\b|grade|\bgpa\b|\bmajor|curriculum|امتحان|امتحنت|محاضر|كويز|ميدترم|ميد ?تيرم|فاينل|فاينال|الماده|مواد|ماده|دكتور|معيد|تخصص|درجات|اعاده|كتاب|\bbook|ملخص",
    "Events and student life": r"orientation|open day|open house|\bevent|\bclub|\btrip|sport|tournament|workshop|seminar|webinar|\bcamp\b|bazaar|graduation|cafeteria|activit|اورينتيشن|اوريانتيشن|نشاط|ايفنت|رحله|حفله|ندوه|معسكر",
}
RISK = ["Scams and impersonation", "Reaching the university"]
# Topics from the project's own post classifier, used only when no pattern matches.
MODEL_TOPICS = {
    "academic learning": "Courses, exams and grades", "enrollment and admissions": "Admissions and placement tests",
    "housing": "Housing", "careers and internships": "Careers and internships", "scholarships": "Scholarships",
    "administration": "Reaching the university", "international opportunities": "Study abroad",
    "registration": "Registration, schedule and portal", "student life": "Events and student life",
    "fees and affordability": "Fees, deposits and refunds", "transportation": "Transport and parking",
}
QUESTION = (r"[?؟]|\b(ممكن (اعرف|حد|نصيحه|استفسار|رقم)|حد (يعرف|عنده|يفيدني|يفيدنا|يقدر)|لو حد|هل|ازاي|امتي|فين|منين|بكام|ايه هي|ايه هو|"
            r"محتاج(ه)? (اعرف|حد|استشاره)|عايز(ه)? اعرف)\b|^(how|what|when|where|who|why|is|are|can|could|does|do|will|any ?one)\b")
COMPLAINT = (r"محدش (بي)?رد|\b(problem|issue|complain\w*|worst|terrible|unorgani[sz]ed|disappoint\w*|unfair|poorly|not working|no one answers)\b|مشكله|للاسف|سيي|اسوء|اسوا|"
             r"مفيش نظام|مفيش سيستم|زحمه|مش عارفين|محدش بيرد|لا احد يرد|مش بيرد|متاخر|بيرجعني تاني|مش بيقبل|مش راضي")
AD = (r"wa\.me|chat\.whatsapp|واتس ?اب.{0,20}\d|للايجار|ايجار مفروش|مفروشه?\b.{0,40}(غرف|شهري)|\bfor rent|academy|(?<!ال)اكاديمي|للاستفسار|للتواصل|للحجز|"
      r"التواصل (علي )?(ال)?خاص|عايز ياخد دروس|محتاج شرح او|متاح (شرح|توصيل|شقه)|كورسات ومراجعات|بنوفرلك|بنقدملكم|بنساعد|جهزنالك|احجز (مكانك|دلوقت)|يترك تم|الرد بنعم|we.?ve got you|don.?t worry|\bfor sale|للبيع|crash course|عرض خاص|مذاكره اي|اي رسم هندسي|كورس .{0,40}(مجانيه|معتمد)|ابعتلك|ابعتولي|"
      r"يبعت لي|ابعتلي خاص|tutoring|\bdm me|lipcourses|سجل بياناتك|خصم \d+|مع حضرتكم|دكتوره? .{0,25}شرح|دوره تدريبيه|\[phone\]")
CONDOLENCE = r"يرحم|لله وانا|البقاء لله|rest in peace|condolence|تنعي"
STUDENT_ID = re.compile(r"(?<!\d)\d{2}-\d{4,6}(?!\d)")
PHONE = re.compile(r"\+?(?<![\d٠-٩])[\d٠-٩](?:[ \-().\u200e\u200f\u202a-\u202e]?[\d٠-٩]){8,14}(?![\d٠-٩])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def redact(text):
    """Remove phone numbers and personal e-mail addresses before anything is stored or shown."""
    text = re.sub(r"https?://(wa\.me|chat\.whatsapp\.com)/\S+", "https://wa.me/[phone]", str(text))
    text = re.sub(r"(https?://(?!\S*(?:whatsapp|wa\.|wtsi|tel))[^\s\u0600-\u06ff]+)|" + PHONE.pattern, lambda m: m.group(1) or "[phone]", text)
    text = STUDENT_ID.sub("[student id]", text)
    return EMAIL.sub(lambda m: m.group() if "giu-uni.de" in m.group() else "[email]", text)


def load(df):
    """Validate a prepared file and add themes, flags and reply state."""
    df = df.rename(columns=str.lower).copy()
    missing = {"type", "source", "date", "text"} - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
    df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True, format="mixed").dt.tz_convert("Africa/Cairo").dt.tz_localize(None)
    df = df.dropna(subset=["date", "text"]).reset_index(drop=True)
    df["type"] = df["type"].str.lower().str.strip()
    if "post_id" not in df:
        df["post_id"] = df.get("post_url", pd.Series(df.index, index=df.index))
    for col, default in {"url": "", "by_giu": False, "topic": "", "format": ""}.items():
        df[col] = df[col].fillna(default) if col in df else default
    for col in ["likes", "shares", "replies", "p_negative"]:
        df[col] = pd.to_numeric(df[col], errors="coerce") if col in df else np.nan
    df["by_giu"] = df["by_giu"].astype(str).str.lower().eq("true")
    df["text"] = df["text"].map(redact)
    if "id" not in df:
        df["id"] = [f"row-{i}" for i in df.index]
    df["id"] = df["id"].astype(str)

    n = df["text"].map(norm)
    hits = pd.DataFrame({t: n.str.count(p) for t, p in THEMES.items()})
    own = hits.idxmax(axis=1).where(hits.max(axis=1) > 0)
    model = df["topic"].astype(str).str.lower().str.strip().map(MODEL_TOPICS)
    df["theme"] = own.fillna(model)
    df["theme_basis"] = np.select([own.notna(), model.notna()], ["Own words", "Topic model"], "None")
    parent = df[(df["type"] == "post") & df["theme"].notna()].drop_duplicates("post_id").set_index("post_id")["theme"]
    parent = parent[~parent.isin(RISK)]  # a warning theme must be stated in the comment itself
    inherited = df["post_id"].map(parent).where(df["type"] == "comment")
    use = df["theme"].isna() & inherited.notna()
    df["theme"] = df["theme"].fillna(inherited).fillna(UNSORTED)
    df.loc[use, "theme_basis"] = "Parent post"

    linked = (df["type"] == "post") & n.str.contains(r"https?://(?!\S*giu)")  # group posts that push an outside link
    df["is_ad"] = (n.str.contains(AD) | linked) & ~df["by_giu"]
    # Reports of fraud or a dead phone line can look like adverts because they mention contact details
    df["is_ad"] &= ~n.str.contains(THEMES["Scams and impersonation"] + r"|رقم .{0,40}(مغلق|غير متاح)")
    if "sentiment" not in df:
        df["sentiment"] = np.nan
    # Posts are not sentiment-scored in this project: only comments carry a label.
    public = ~df["by_giu"] & ~df["is_ad"]
    df["is_question"] = n.str.contains(QUESTION) & public
    words = n.str.count(r"\S+")
    df["is_complaint"] = public & ~n.str.contains(CONDOLENCE) & (n.str.contains(COMPLAINT) & (df["sentiment"] != "Positive")
                                   | (df["sentiment"].eq("Negative") & (df["p_negative"].fillna(1) >= .6) & (words >= 5)))
    df["needs_answer"] = df["is_question"] | df["is_complaint"]
    df["no_reply"] = df["needs_answer"] & df["replies"].eq(0)
    df["interactions"] = df[["likes", "shares", "replies"]].fillna(0).sum(axis=1)
    return df

# ---------- periods ----------
PERIODS = {"Last 30 days": 30, "Last 90 days": 90, "Last 12 months": 365, "All data": None}


def window(df, days):
    """Rows in the period, plus the equal period before it for sources collected across both."""
    end = df["date"].max()
    if days is None:
        return df, df.iloc[0:0], []
    start, before = end - pd.to_timedelta(days, unit="D"), end - pd.to_timedelta(2 * days, unit="D")
    first = df[df["type"] == "comment"].groupby("source")["date"].min()
    covered = [s for s, d in first.items() if d <= before]
    return (df[df["date"] > start],
            df[(df["date"] > before) & (df["date"] <= start) & df["source"].isin(covered)], covered)


# ---------- issues and actions ----------
def issues(df):
    """One row per theme: volume, open items and negative share among public, non-advertising records."""
    d = df[~df["is_ad"] & ~df["by_giu"] & (df["theme"] != UNSORTED)]
    if d.empty:
        return pd.DataFrame(columns=["theme", "mentions", "asked", "open", "comments", "negative", "negative_share"])
    c = d[(d["type"] == "comment") & d["sentiment"].notna()]
    t = pd.DataFrame({"mentions": d.groupby("theme").size(), "asked": d.groupby("theme")["needs_answer"].sum(),
                      "open": d.groupby("theme")["no_reply"].sum(), "comments": c.groupby("theme").size(),
                      "negative": c[c["sentiment"] == "Negative"].groupby("theme").size()}).fillna(0).astype(int)
    t["negative_share"] = (t["negative"] / t["comments"].replace(0, np.nan)).astype(float)
    return t.sort_values(["open", "mentions"], ascending=False).rename_axis("theme").reset_index()


# Owner names and follow-ups are starting suggestions. Edit them on the Data and method page.
PLAYBOOK = pd.DataFrame([
    ("Scams and impersonation", "Communications", "Post an official warning that lists the only valid contact channels, and pin it.",
     "People warn each other about someone posing as university staff."),
    ("Reaching the university", "Student affairs", "Test the published phone line and inbox this week, then publish one working contact route with its hours.",
     "The published contact channels may not be answered consistently."),
    ("Transport and parking", "Transport office", "Publish bus lines, times and fees in one place, and link it in every event post.",
     "Bus times and stops are hard to find when people need them."),
    ("Scholarships", "Admissions", "Publish eligibility, percentages and renewal rules per certificate in one post.",
     "The conditions are not clear for each certificate type."),
    ("Fees, deposits and refunds", "Finance", "Publish a short guide to instalments, deposits and refund times.",
     "Payment steps and refund times are not clear."),
    ("Engineers syndicate recognition", "Faculty of Engineering", "Publish the current recognition status, who it covers, and the steps for graduates.",
     "Families are unsure whether graduates can register with the syndicate."),
    ("Student ID and documents", "Student affairs", "Publish a checklist of required documents, stamps and ID card dates.",
     "People rely on each other for the document steps."),
    ("Registration, schedule and portal", "Registrar and IT", "Announce when schedules and group emails go out, and give a contact for missing emails.",
     "Some people do not receive the schedule or confirmation they expect."),
    ("Admissions and placement tests", "Admissions", "Pin a question-and-answer post on deadlines, minimum scores, test booking and transfers.",
     "Applicants ask each other because the answer is not easy to find."),
    ("Study abroad", "International office", "Publish who is eligible, from which semester, and what it costs.",
     "Eligibility and cost are not clear."),
    ("Housing", "Student affairs", "State whether housing is available, for whom and how to apply.",
     "People do not know if university housing exists for them."),
    ("Careers and internships", "Career centre", "Reply with the current openings page and the contact person.",
     "The route to openings is not visible."),
    ("Courses, exams and grades", "Academic affairs", "Share exam, attendance and grading rules at the start of each exam period.",
     "Students are unsure about exam and course rules."),
    ("Events and student life", "Communications", "Add who can attend, language, time, place and transport to every event post.",
     "Event posts leave out practical details."),
], columns=["theme", "owner", "follow_up", "reading"])


def actions(df, playbook, least=3):
    """Turn open items into ranked actions. The rule is fixed and visible, not a weighted score."""
    t = issues(df)
    # A risk theme matters even when someone replied, so it counts all mentions
    t = t[(t["open"] >= least) | (t["theme"].isin(RISK) & (t["mentions"] >= least))]
    if t.empty:
        return t.assign(priority=[], why=[])
    c = df[(df["type"] == "comment") & ~df["is_ad"] & ~df["by_giu"] & df["sentiment"].notna()]
    average = (c["sentiment"] == "Negative").mean() if len(c) else 0
    negative = (t["comments"] >= 15) & (t["negative"] >= 5) & (t["negative_share"] >= 1.5 * average)
    risk = t["theme"].isin(RISK)
    t["priority"] = np.select([risk | negative, t["open"] >= 10], ["Act now", "Plan"], "Watch")
    t["why"] = np.select([risk, negative, t["open"] >= 10],
                         ["Trust or access risk", "Negative share at least 1.5 times the average", "10 or more open items"],
                         "3 to 9 open items")
    t["rank"] = t["priority"].map({"Act now": 0, "Plan": 1, "Watch": 2})
    return t.merge(playbook, on="theme", how="left").sort_values(["rank", "open"], ascending=[True, False]).reset_index(drop=True)


def examples(df, theme, n=3):
    """Documented rule: open items first, then most likes, then newest. Not picked for being vivid."""
    d = df[(df["theme"] == theme) & df["needs_answer"]]
    return d.sort_values(["no_reply", "likes", "date"], ascending=False).drop_duplicates("text").head(n)


def reply_draft(theme):
    """A holding reply. The facts stay as blanks because the data does not contain them."""
    return (f"Thank you for your message. About {theme[0].lower() + theme[1:] if theme != UNSORTED else 'your question'}: [confirmed answer]. "
            "Details: [official link]. If you still need help, contact [office] at [contact], [hours].\n\n"
            "شكرًا لتواصلكم معنا. بخصوص سؤالكم: [الإجابة المؤكدة]. التفاصيل: [الرابط الرسمي]. "
            "وللمساعدة يمكنكم التواصل مع [المكتب] على [وسيلة التواصل] خلال [المواعيد].")

# ---------- content ----------
CONTENT = {
    "Condolences": CONDOLENCE + r"|farewell|بخالص العزاء|انتقال",
    "Greetings and holidays": r"ramadan|\beid\b|christmas|happy new year|merry|mother.?s day|رمضان|عيد |كل عام|كل سنه",
    "Achievements and graduation": r"congrat|proud|graduat|winner|\bwon\b|award|achiev|top students|تهني|مبروك|فخور|الاول علي",
    "Admissions campaign": r"apply ?_?now|admission|scholarship|منح|التقديم|applicants?\b|open (day|house)",
    "Study abroad": r"berlin|abroad|germany|erasmus",
    "Careers": r"career|internship|recruit|employ",
    "Events, camps and workshops": r"workshop|camp\b|seminar|webinar|orientation|event|competition|hackathon|tournament|join us|session|talk|visit|fair\b",
}


def official_posts(df):
    p = df[df["by_giu"] & (df["type"] == "post")].copy()
    n = p["text"].map(norm)
    p["content"] = np.select([n.str.contains(q) for q in CONTENT.values()], list(CONTENT), "Other")
    asked = df[(df["type"] == "comment") & df["needs_answer"]].groupby("post_id")["no_reply"].agg(["size", "sum"])
    p["asked"] = p["post_id"].map(asked["size"]).fillna(0).astype(int)
    p["open"] = p["post_id"].map(asked["sum"]).fillna(0).astype(int)
    return p


def content_table(p, by, least=8):
    """Median interactions per post against the median of all posts in the period."""
    base = p["interactions"].median()
    t = p.groupby(by)["interactions"].agg(posts="size", median="median").reset_index()
    t["index"] = t["median"] / base if base else np.nan
    t["signal"] = np.select([t["posts"] < least, t["index"] >= 1.25, t["index"] <= .75],
                            ["Too few posts", "Above usual", "Below usual"], "Around usual")
    return t.sort_values("median", ascending=False)

# ---------- search ----------
def retrieve(df, query, k=8):
    """Character TF-IDF over the selected records. Replace with the project's RAG service when it is connected."""
    d = df[~df["is_ad"]].drop_duplicates("text")
    if d.empty or not query.strip():
        return d.assign(similarity=[])
    vec = TfidfVectorizer(preprocessor=norm, analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    X = vec.fit_transform(d["text"])
    d = d.assign(similarity=cosine_similarity(vec.transform([query]), X)[0])
    return d[d["similarity"] > .08].nlargest(k, "similarity")

