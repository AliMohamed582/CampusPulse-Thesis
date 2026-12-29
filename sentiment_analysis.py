import importlib.metadata as metadata
import re
import subprocess
import sys
from pathlib import Path


MINIMUM_VERSIONS = {
    "numpy": ((1, 26), "numpy>=1.26"),
    "pandas": ((2, 2), "pandas>=2.2"),
    "matplotlib": ((3, 8), "matplotlib>=3.8"),
    "torch": ((2, 2), "torch>=2.2"),
}
HF_PACKAGES = [
    "transformers>=4.57.6,<5",
    "tokenizers>=0.22,<0.23.1",
    "huggingface_hub>=0.36.2,<1",
]


def version_tuple(value):
    match = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", value)
    if not match:
        return (0, 0, 0)
    return tuple(int(part or 0) for part in match.groups())


def needs_install(package, minimum):
    try:
        installed = metadata.version(package)
    except metadata.PackageNotFoundError:
        return True
    return version_tuple(installed) < minimum


packages_to_install = list(HF_PACKAGES)
for package, (minimum, requirement) in MINIMUM_VERSIONS.items():
    if needs_install(package, minimum):
        packages_to_install.append(requirement)

print("Checking and updating the Hugging Face tokenizer/model packages...")
subprocess.check_call(
    [sys.executable, "-m", "pip", "install", "--upgrade", *packages_to_install]
)

import numpy as np
import pandas as pd
import torch
import matplotlib.pyplot as plt
from IPython.display import display
from transformers import AutoTokenizer, pipeline


MODEL_ID = "cardiffnlp/twitter-roberta-base-sentiment-latest"
LABELS = ["Positive", "Neutral", "Negative"]
LABELS_BY_ID = {0: "Negative", 1: "Neutral", 2: "Positive"}
BATCH_SIZE = 16
MAX_LENGTH = 512
INPUT_PATH = Path("clean_comments.csv")
OUTPUT_PATH = Path("sentiment_comments.csv")

package_names = {
    "numpy": "numpy",
    "pandas": "pandas",
    "matplotlib": "matplotlib",
    "torch": "torch",
    "transformers": "transformers",
    "tokenizers": "tokenizers",
    "huggingface_hub": "huggingface-hub",
}
package_versions = {
    import_name: metadata.version(distribution_name)
    for import_name, distribution_name in package_names.items()
}
print("Package versions:")
for package, version in package_versions.items():
    print(f"  {package}: {version}")

if not INPUT_PATH.is_file():
    raise FileNotFoundError(
        f"Input file not found: {INPUT_PATH.resolve()}. "
        "Run this notebook from the project directory containing clean_comments.csv."
    )

raw_comments = pd.read_csv(
    INPUT_PATH,
    encoding="utf-8-sig",
    dtype={"comment_text": "string"},
    keep_default_na=False,
)
if "comment_text" not in raw_comments.columns:
    raise ValueError(
        f"{INPUT_PATH.name} must contain a 'comment_text' column; "
        f"found {list(raw_comments.columns)}."
    )

comment_text = raw_comments["comment_text"].astype("string")
empty_mask = comment_text.isna() | comment_text.fillna("").str.strip().eq("")
removed_during_preprocessing = int(empty_mask.sum())
comments = raw_comments.loc[~empty_mask].copy().reset_index(drop=True)
comments["comment_text"] = comment_text.loc[~empty_mask].astype(str).to_numpy()

if comments.empty:
    raise ValueError("No non-empty comments remain after preprocessing.")

print("Model:", MODEL_ID)
print("Comments removed during preprocessing:", removed_during_preprocessing)
print("Comments to analyze:", len(comments))


def preprocess(text):
    tokens = text.split()
    return " ".join(
        "@user"
        if token.startswith("@") and len(token) > 1
        else "http"
        if token.startswith("http")
        else token
        for token in tokens
    )


def canonical_label(label):
    text = str(label).strip()
    for expected in LABELS:
        if text.casefold() == expected.casefold():
            return expected
    match = re.fullmatch(r"label[_\s-]*(\d+)", text, flags=re.IGNORECASE)
    if match:
        return LABELS_BY_ID.get(int(match.group(1)))
    return None


tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, use_fast=True)
device = 0 if torch.cuda.is_available() else -1
classifier = pipeline(
    task="text-classification",
    model=MODEL_ID,
    tokenizer=tokenizer,
    device=device,
)

id_to_label = {
    int(index): canonical_label(label)
    for index, label in classifier.model.config.id2label.items()
}
if any(label is None for label in id_to_label.values()):
    id_to_label = {
        int(index): LABELS_BY_ID.get(int(index))
        for index in classifier.model.config.id2label
    }
if set(id_to_label) != set(LABELS_BY_ID) or set(id_to_label.values()) != set(LABELS):
    raise ValueError(f"Unexpected model label configuration: {id_to_label}")

model_inputs = comments["comment_text"].map(preprocess).tolist()
probability_rows = []
truncated = []
batch_count = (len(model_inputs) + BATCH_SIZE - 1) // BATCH_SIZE

for batch_number, start in enumerate(range(0, len(model_inputs), BATCH_SIZE), start=1):
    batch_texts = model_inputs[start : start + BATCH_SIZE]
    full_tokens = tokenizer(
        batch_texts,
        truncation=False,
        padding=False,
        add_special_tokens=True,
    )["input_ids"]
    truncated.extend(len(token_ids) > MAX_LENGTH for token_ids in full_tokens)

    batch_outputs = classifier(
        batch_texts,
        batch_size=BATCH_SIZE,
        truncation=True,
        max_length=MAX_LENGTH,
        top_k=None,
    )
    if batch_outputs and isinstance(batch_outputs[0], dict):
        batch_outputs = [batch_outputs]
    if len(batch_outputs) != len(batch_texts):
        raise RuntimeError(
            f"Model returned {len(batch_outputs)} results for {len(batch_texts)} comments."
        )

    for class_scores in batch_outputs:
        if isinstance(class_scores, dict):
            class_scores = [class_scores]
        scores_by_label = {}
        for item in class_scores:
            label = canonical_label(item["label"])
            if label is None and str(item["label"]).upper().startswith("LABEL_"):
                label_id = int(str(item["label"]).rsplit("_", 1)[1])
                label = id_to_label.get(label_id)
            if label is None:
                raise ValueError(f"Unexpected prediction label: {item['label']!r}")
            scores_by_label[label] = float(item["score"])
        if set(scores_by_label) != set(LABELS):
            raise ValueError(f"Expected scores for {LABELS}; received {list(scores_by_label)}.")
        probability_rows.append([scores_by_label[label] for label in LABELS])

    if batch_number % 10 == 0 or batch_number == batch_count:
        print(f"Completed batch {batch_number}/{batch_count}")

probabilities = np.asarray(probability_rows, dtype=np.float64)
if probabilities.shape != (len(comments), len(LABELS)):
    raise RuntimeError(
        f"Unexpected probability array shape: {probabilities.shape}; "
        f"expected {(len(comments), len(LABELS))}."
    )
if not np.isfinite(probabilities).all() or not np.allclose(
    probabilities.sum(axis=1), 1.0, atol=1e-5
):
    raise ValueError("Model returned invalid class probabilities.")

predicted_indices = probabilities.argmax(axis=1)
comments["sentiment"] = [LABELS[index] for index in predicted_indices]
comments["sentiment_score"] = probabilities.max(axis=1)
for index, label in enumerate(LABELS):
    comments[f"probability_{label.lower()}"] = probabilities[:, index]
comments["input_truncated"] = truncated

frequency_table = (
    comments["sentiment"]
    .value_counts()
    .reindex(LABELS, fill_value=0)
    .rename_axis("sentiment")
    .reset_index(name="frequency")
)
percentage_table = frequency_table[["sentiment"]].copy()
percentage_table["percentage"] = frequency_table["frequency"] / len(comments) * 100
if int(frequency_table["frequency"].sum()) != len(comments):
    raise AssertionError("Sentiment frequencies do not sum to the analyzed comment count.")
if not np.isclose(percentage_table["percentage"].sum(), 100.0):
    raise AssertionError("Sentiment percentages do not sum to 100%.")

frequency_table.to_csv("sentiment_frequency.csv", index=False, encoding="utf-8-sig")
percentage_table.to_csv("sentiment_percentage.csv", index=False, encoding="utf-8-sig")
comments.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

print("Device:", "cuda" if device >= 0 else "cpu")
print("Model:", MODEL_ID)
print("Comments analyzed:", len(comments))
print("Comments removed during preprocessing:", removed_during_preprocessing)
print("Comments truncated to the model input limit:", sum(truncated))
print("Saved results:", OUTPUT_PATH.resolve())

print("Sentiment frequency table")
display(frequency_table)
print("Sentiment percentage table")
display(percentage_table.style.format({"percentage": "{:.2f}%"}))

colors = {
    "Positive": "#2a9d8f",
    "Neutral": "#e9c46a",
    "Negative": "#e76f51",
}
bar_fig, ax = plt.subplots(figsize=(8, 5))
bars = ax.bar(
    frequency_table["sentiment"],
    frequency_table["frequency"],
    color=[colors[label] for label in frequency_table["sentiment"]],
)
ax.bar_label(bars, padding=4)
ax.set(
    title=f"Comment sentiment frequency (n={len(comments):,})",
    xlabel="Sentiment",
    ylabel="Number of comments",
)
ax.set_ylim(0, max(int(frequency_table["frequency"].max() * 1.15), 1))
bar_fig.tight_layout()
bar_fig.savefig("sentiment_bar_chart.png", dpi=200, bbox_inches="tight")
plt.show()

nonzero = frequency_table["frequency"] > 0
pie_fig, ax = plt.subplots(figsize=(7, 6))
ax.pie(
    frequency_table.loc[nonzero, "frequency"],
    labels=frequency_table.loc[nonzero, "sentiment"],
    colors=[colors[label] for label in frequency_table.loc[nonzero, "sentiment"]],
    autopct=lambda value: f"{value:.2f}%",
    startangle=90,
)
ax.set_title(f"Comment sentiment share (n={len(comments):,})")
ax.axis("equal")
pie_fig.tight_layout()
pie_fig.savefig("sentiment_pie_chart.png", dpi=200, bbox_inches="tight")
plt.show()
