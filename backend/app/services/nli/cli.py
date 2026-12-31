"""Command line: ``python -m evidence_analysis analyze input.json`` / ``calibrate``."""
from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

import numpy as np

from .calibration import choose_threshold_max_f1, fit_temperature, update_calibration_file
from .config import Config
from .nli import HFNLIBackend, LexicalNLIBackend
from .pipeline import EvidenceAnalyzer
from .schema import load_input, parse_dt
from .similarity import LexicalTfidfBackend, SentenceTransformerBackend

_KIND_TO_PARAM = {"relevance": "relevance_threshold", "duplicate": "duplicate_containment_threshold",
                  "factcheck_match": "factcheck_match_threshold"}


def _analyze(args: argparse.Namespace) -> int:
    claim, evidence = load_input(args.input)
    cfg = Config()
    calibration = {}
    if args.calibration:
        with open(args.calibration, "r", encoding="utf-8") as fh:
            calibration = json.load(fh)
        cfg = cfg.with_calibration(calibration)
    if args.backend == "lexical":
        sim, nli = LexicalTfidfBackend(), LexicalNLIBackend()
    else:
        temp = args.nli_temperature
        calibrated = False
        if temp is None and "nli_temperature" in calibration:
            temp, calibrated = calibration["nli_temperature"]["value"], True
        sim = SentenceTransformerBackend(args.st_model)
        nli = HFNLIBackend.from_pretrained(args.nli_model, temperature=temp or 1.0, calibrated=calibrated)
    report = EvidenceAnalyzer(sim, nli, cfg).analyze(claim, evidence, as_of=parse_dt(args.as_of))
    if args.out_json:
        with open(args.out_json, "w", encoding="utf-8") as fh:
            fh.write(report.to_json())
    md = report.to_markdown()
    if args.out_md:
        with open(args.out_md, "w", encoding="utf-8") as fh:
            fh.write(md)
    if not args.quiet:
        sys.stdout.write(md)
    return 0


def _calibrate(args: argparse.Namespace) -> int:
    with open(args.input, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if args.kind == "nli_temperature":
        entry = fit_temperature(np.asarray(data["logits"], dtype=float), data["labels"])
        name = "nli_temperature"
    else:
        entry = choose_threshold_max_f1([d["score"] for d in data], [d["label"] for d in data])
        name = _KIND_TO_PARAM[args.kind]
    update_calibration_file(args.out, {name: entry})
    print(json.dumps({name: entry}, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="evidence_analysis", description="Phase 4: evidence analysis")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="analyse a claim + evidence JSON and print the report")
    a.add_argument("input")
    a.add_argument("--backend", choices=["lexical", "hf"], default="lexical",
                   help="lexical = offline formula baseline; hf = sentence-transformers + HF NLI model")
    a.add_argument("--st-model", default="sentence-transformers/all-MiniLM-L6-v2")
    a.add_argument("--nli-model", default="cross-encoder/nli-deberta-v3-base")
    a.add_argument("--nli-temperature", type=float, default=None)
    a.add_argument("--calibration", help="calibration JSON produced by the 'calibrate' command")
    a.add_argument("--as-of", help="ISO-8601 analysis time (default: now); fix it for reproducible reports")
    a.add_argument("--out-json")
    a.add_argument("--out-md")
    a.add_argument("--quiet", action="store_true")
    a.set_defaults(func=_analyze)

    c = sub.add_parser("calibrate", help="fit a threshold or the NLI temperature from labelled data")
    c.add_argument("--kind", required=True, choices=sorted(_KIND_TO_PARAM) + ["nli_temperature"])
    c.add_argument("--input", required=True,
                   help="thresholds: JSON [{\"score\": float, \"label\": 0|1}, ...]; "
                        "nli_temperature: {\"logits\": [[ent,con,neu],...], \"labels\": [0|1|2,...]}")
    c.add_argument("--out", required=True, help="calibration JSON to create/update")
    c.set_defaults(func=_calibrate)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
