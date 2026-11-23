import argparse
import json
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SURROGATE_MATRIX_PATH = (
    ROOT_DIR
    / "memory-wiki"
    / "botorch-tool"
    / "surrogate-models"
    / "surrogate_model_matrix.json"
)
DEFAULT_ACQUISITION_MATRIX_PATH = (
    ROOT_DIR
    / "memory-wiki"
    / "botorch-tool"
    / "acquisition-functions"
    / "acquisition_function_matrix.json"
)


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def match_role_entries(role_name: str, role_profile: dict, matrix: dict) -> dict:
    must = role_profile.get("must", [])
    nice = role_profile.get("nice_to_have", [])

    entries_key = "models" if role_name == "surrogate" else "functions"
    entries = matrix.get(entries_key, [])

    matched = []
    for entry in entries:
        features = entry.get("feature_vector", {})
        if any(features.get(feature, 0) != 1 for feature in must):
            continue

        nice_hits = [feature for feature in nice if features.get(feature, 0) == 1]
        matched.append(
            {
                "name": entry.get("name"),
                "score": len(nice_hits),
                "nice_to_have_hits": nice_hits,
            }
        )

    matched.sort(key=lambda item: (-item["score"], item["name"]))
    return {
        "must": must,
        "nice_to_have": nice,
        "matches": matched,
        "match_count": len(matched),
    }


def match_candidates(
    profile_path: Path,
    output_path: Path | None = None,
    surrogate_matrix_path: Path | None = None,
    acquisition_matrix_path: Path | None = None,
) -> Path:
    profile_path = profile_path.resolve()
    if output_path is None:
        output_path = profile_path.parent / "candidate.json"
    output_path = output_path.resolve()

    surrogate_matrix_path = (
        surrogate_matrix_path or DEFAULT_SURROGATE_MATRIX_PATH
    ).resolve()
    acquisition_matrix_path = (
        acquisition_matrix_path or DEFAULT_ACQUISITION_MATRIX_PATH
    ).resolve()

    profile = load_json(profile_path)
    surrogate_matrix = load_json(surrogate_matrix_path)
    acquisition_matrix = load_json(acquisition_matrix_path)

    surrogate_profile = profile.get("surrogate", {})
    acquisition_profile = profile.get("acquisition", {})

    results = {
        "candidate_meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d"),
            "profile_path": str(profile_path),
            "surrogate_matrix_path": str(surrogate_matrix_path),
            "acquisition_matrix_path": str(acquisition_matrix_path),
        },
        "surrogate": match_role_entries(
            "surrogate", surrogate_profile, surrogate_matrix
        ),
        "acquisition": match_role_entries(
            "acquisition", acquisition_profile, acquisition_matrix
        ),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=2)

    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Match surrogate/acquisition candidates from profile features."
    )
    parser.add_argument(
        "--profile",
        required=True,
        help="Path to profile.json",
    )
    parser.add_argument(
        "--output",
        help="Output path for candidate.json (default: same dir as profile)",
    )
    parser.add_argument(
        "--surrogate-matrix",
        help="Path to surrogate_model_matrix.json",
    )
    parser.add_argument(
        "--acquisition-matrix",
        help="Path to acquisition_function_matrix.json",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    match_candidates(
        profile_path=Path(args.profile),
        output_path=Path(args.output) if args.output else None,
        surrogate_matrix_path=(
            Path(args.surrogate_matrix) if args.surrogate_matrix else None
        ),
        acquisition_matrix_path=(
            Path(args.acquisition_matrix) if args.acquisition_matrix else None
        ),
    )


if __name__ == "__main__":
    main()
