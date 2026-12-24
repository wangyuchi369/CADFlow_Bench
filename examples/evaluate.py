"""Run CADFlow with Harbor's Codex adapter, or judge existing submissions."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

from cadflow import dataset as ds
from cadflow.evaluate import aggregate
from cadflow.harbor import export
from cadflow.scoring.programmatic import inventory
from cadflow.scoring.routes import canonical_hash


def trial(task, model, jobs, name, judge=False):
    env = os.environ.copy()
    for variable in ("OPENAI_API_KEY", "OPENAI_BASE_URL"):
        override = env.pop("JUDGE_" + variable, None)
        if judge and override:
            env[variable] = override
    subprocess.run([
        "harbor", "run", "-p", str(task), "--env", "docker",
        "--jobs-dir", str(jobs), "--job-name", name, "--n-attempts", "1",
        "-a", "codex", "--ak", "version=0.147.0", "-m", model,
    ], check=True, env=env)
    trials = [p.parent for p in (jobs / name).glob("*/result.json")]
    if len(trials) != 1:
        raise ValueError(f"{name}: expected one Harbor trial, found {len(trials)}")
    if ds.read(trials[0] / "result.json").get("exception_info"):
        raise ValueError(f"{name}: Harbor reported an exception. Inspect {trials[0]}")
    return trials[0]


def evaluate(args):
    info = ds.verify(args.dataset)
    planned = [r["task_id"] for r in ds.manifest(args.dataset)["tasks"]]
    selected = planned if args.all else [args.task_id]
    if any(t not in planned for t in selected):
        raise ValueError("Unknown task ID")
    out = args.output.resolve()
    if out.is_relative_to(args.dataset.resolve()):
        raise ValueError("Choose an output directory outside the dataset")
    if args.submissions:
        for task_id in selected:
            candidate = args.submissions / task_id
            if not candidate.is_dir() or candidate.is_symlink():
                raise ValueError(f"Expected a submission directory at {candidate}")
            if out.is_relative_to(candidate.resolve()):
                raise ValueError("Choose an output directory outside the submission")
    if not args.dry_run:
        for program in ("harbor", "docker"):
            if shutil.which(program) is None:
                raise ValueError(f"Install {program} before a live run")
    out.mkdir(parents=True, exist_ok=False)
    ds.write(out / "plan.json", {
        "dataset": info, "tasks": selected, "model": args.model,
        "submissions": str(args.submissions) if args.submissions else None,
        "judge_model": args.judge_model, "dry_run": args.dry_run,
    })
    print(f"Verified {info['tasks']} tasks. Selected {len(selected)}. Plan: {out / 'plan.json'}")
    if args.dry_run:
        return
    if args.model:
        export(args.dataset, out / "generate", selected)
    results = []
    for task_id in selected:
        if args.model:
            run = trial(out / "generate" / task_id, args.model, out / "jobs", "generate-" + task_id)
            candidate = run / "artifacts/workspace/output"
            receipt = ds.read(run / "verifier/export.json")
            if not candidate.is_dir():
                raise ValueError(f"Missing Harbor artifacts at {candidate}")
            actual = inventory(candidate)
            if actual != receipt["files"]:
                raise ValueError(f"{task_id}: collected files differ from the generation receipt")
        else:
            candidate = args.submissions / task_id
        review = out / "reviews" / task_id
        export(args.dataset, review, [task_id], stage="judge", candidate=candidate)
        run = trial(review / task_id, args.judge_model, out / "jobs", "judge-" + task_id, judge=True)
        result = ds.read(run / "verifier/result.json")
        identity = result["identity"]
        if identity["task_id"] != task_id or identity["candidate_id"] != canonical_hash(inventory(candidate)):
            raise ValueError(f"{task_id}: result does not match the submitted project")
        path = out / "results" / (task_id + ".json")
        summary = aggregate([*results, run / "verifier/result.json"], planned)
        ds.write(path, result)
        results.append(path)
        ds.write(out / "summary.json", summary)
        print(task_id, result["status"], result["score_100"], flush=True)
    print(f"Summary: {out / 'summary.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("../CADFlow-Dataset"))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--model", help="Generator model alias for the Codex agent")
    source.add_argument("--submissions", type=Path, help="Directory containing one subdirectory per task")
    parser.add_argument("--judge-model", required=True, help="Independent vision-capable judge model")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--task-id")
    selection.add_argument("--all", action="store_true", help="Run every task sequentially")
    parser.add_argument("--output", type=Path, required=True, help="New run directory")
    parser.add_argument("--dry-run", action="store_true", help="Check local inputs and write a plan only")
    try:
        evaluate(parser.parse_args())
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"CADFlow: {exc}\n")


if __name__ == "__main__":
    main()
