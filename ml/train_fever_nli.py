"""Fine-tune a small local NLI model on FEVER-NLI and evaluate/calibrate it.

The FEVER-NLI Hub dataset is a sentence-pair conversion of FEVER. It is a
Wikipedia-domain benchmark, not a representative sample of current news.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

LABELS = ["entailment", "neutral", "contradiction"]
LABEL2ID = {label: i for i, label in enumerate(LABELS)}
APP_ORDER = [0, 2, 1]  # entailment, contradiction, neutral
APP_LABELS = ["entailment", "contradiction", "neutral"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="ml/models/fever-nli-bert-tiny")
    parser.add_argument("--base-model", default="google/bert_uncased_L-2_H-128_A-2")
    parser.add_argument("--train-limit", type=int, default=50_000,
                        help="Maximum train examples (0 means all); bounds CPU training time.")
    parser.add_argument("--eval-limit", type=int, default=10_000,
                        help="Maximum validation/test examples (0 means all).")
    parser.add_argument("--epochs", type=float, default=2.0)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    parser.add_argument("--evaluate-only", action="store_true",
                        help="Re-evaluate and recalibrate an existing output model without retraining.")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root / "backend"))

    try:
        from datasets import load_dataset
        from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                                  Trainer, TrainingArguments, DataCollatorWithPadding)
        from sklearn.metrics import accuracy_score, f1_score
    except ImportError as exc:
        raise SystemExit("Install ml/requirements-training.txt in a dedicated Python environment first") from exc

    # This public conversion follows the NLI-FEVER paper mapping. FEVER's own
    # official train/dev files are much less convenient for NLI (they require
    # reconstructing evidence against the 2017 Wikipedia dump).
    ds = load_dataset("pietrolesci/nli_fever")
    required = {"premise", "hypothesis", "label"}
    if not required.issubset(ds["train"].column_names):
        raise ValueError(f"Dataset schema changed; expected columns {sorted(required)}")

    # Avoid the three known train/validation overlaps in this conversion.
    train = ds["train"]
    if "cid" in train.column_names:
        val_ids = set(ds["dev"]["cid"])
        train = train.filter(lambda row: row["cid"] not in val_ids)

    def bounded(split, limit):
        return split.shuffle(seed=42).select(range(min(limit, len(split)))) if limit else split

    train = bounded(train, args.train_limit)
    # The upstream conversion's test split is unlabeled. Divide its labeled
    # dev data so calibration and final metrics stay disjoint.
    validation_ids = list(set(ds["dev"]["cid"])) if "cid" in ds["dev"].column_names else None
    if validation_ids is None:
        raise ValueError("Dataset schema changed: validation split needs claim IDs for a leakage-safe holdout")
    random.Random(42).shuffle(validation_ids)
    midpoint = len(validation_ids) // 2
    calibration_ids, held_out_ids = set(validation_ids[:midpoint]), set(validation_ids[midpoint:])
    validation = bounded(ds["dev"].filter(lambda row: row["cid"] in calibration_ids), args.eval_limit)
    test = bounded(ds["dev"].filter(lambda row: row["cid"] in held_out_ids), args.eval_limit)
    model_source = args.output if args.evaluate_only else args.base_model
    tokenizer = AutoTokenizer.from_pretrained(model_source)
    model_kwargs = {} if args.evaluate_only else {
        "num_labels": 3,
        "id2label": {i: label.upper() for i, label in enumerate(LABELS)},
        "label2id": {label.upper(): i for i, label in enumerate(LABELS)},
        "use_safetensors": True,
    }
    model = AutoModelForSequenceClassification.from_pretrained(model_source, **model_kwargs)

    def prepare(batch):
        # This conversion's column names are reversed relative to our runtime
        # convention: `premise` contains the claim and `hypothesis` the wiki
        # evidence. Evidence is premise; claim is hypothesis at inference.
        enc = tokenizer(batch["hypothesis"], batch["premise"], truncation=True, max_length=256)
        labels = batch["label"]
        # Hub ClassLabel yields indices 0=entailment, 1=neutral, 2=contradiction.
        if isinstance(labels, str):
            labels = LABEL2ID[labels.lower()]
        enc["labels"] = labels
        return enc

    remove = [c for c in train.column_names if c not in ("label",)]
    train = train.map(prepare, batched=True, remove_columns=remove)
    validation = validation.map(prepare, batched=True,
                                remove_columns=[c for c in validation.column_names if c != "label"])
    test = test.map(prepare, batched=True,
                    remove_columns=[c for c in test.column_names if c != "label"])

    def metrics(pred):
        logits, labels = pred
        pred_ids = np.argmax(logits, axis=-1)
        return {"accuracy": accuracy_score(labels, pred_ids),
                "macro_f1": f1_score(labels, pred_ids, average="macro")}

    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    training_args = TrainingArguments(
        output_dir=str(out / "checkpoints"), num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        learning_rate=args.learning_rate, weight_decay=0.01,
        eval_strategy="epoch", save_strategy="no", logging_steps=100,
        report_to=[], seed=42, data_seed=42,
    )
    trainer = Trainer(model=model, args=training_args, train_dataset=train,
                      eval_dataset=validation, data_collator=DataCollatorWithPadding(tokenizer),
                      compute_metrics=metrics)
    if not args.evaluate_only:
        trainer.train()
    val_output = trainer.predict(validation)
    test_output = trainer.predict(test)
    logits = val_output.predictions[:, APP_ORDER]
    gold = np.asarray([APP_ORDER.index(int(label)) for label in val_output.label_ids])
    # Fit temperature on the calibration half of dev, then report held-out dev metrics.
    from app.services.nli.calibration import expected_calibration_error, fit_temperature
    from app.services.nli.nli import softmax
    temperature = fit_temperature(logits, gold)
    test_probs = softmax(test_output.predictions[:, APP_ORDER], temperature["value"])
    test_labels = np.asarray([APP_ORDER.index(int(label)) for label in test_output.label_ids])
    test_metrics = metrics((test_probs, test_labels))
    test_metrics["ece"] = expected_calibration_error(test_probs, test_labels)
    trainer.save_model(str(out))
    tokenizer.save_pretrained(str(out))
    calibration = {
        "nli_temperature": {**temperature, "dataset": "FEVER-NLI dev calibration split",
                            "benchmark_only": True},
    }
    (out / "calibration.json").write_text(json.dumps(calibration, indent=2), encoding="utf-8")
    manifest = {
        "base_model": args.base_model,
        "dataset": "pietrolesci/nli_fever (derived from FEVER)",
        "dataset_fingerprint": ds["train"]._fingerprint,
        "training_samples": len(train), "calibration_samples": len(validation),
        "held_out_samples": len(test), "epochs": args.epochs, "seed": 42,
        "label_order": APP_LABELS, "validation_metrics": val_output.metrics,
        "held_out_test_metrics": test_metrics,
        "calibration": "temperature fitted on a claim-separated FEVER-NLI dev split only",
        "domain_limit": "Wikipedia-derived FEVER benchmark; not news-domain validation",
        "license_notes": "FEVER data follows applicable Wikipedia terms; see https://fever.ai/download/fever/license.html. Base model is Apache-2.0.",
    }
    (out / "training_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
