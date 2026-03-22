"""
Run the video person-recognition pipeline on a real short-drama video.

Usage:
    py run.py <video_path> [library_dir] [output_dir]
"""

import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def setup_env(env_path: Path | None = None) -> None:
    """Load .env key/value pairs into process env (without overriding existing vars)."""
    if env_path is None:
        env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return

    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def detect_default_library(base_dir: Path) -> Path:
    preferred = base_dir / "person_library"
    if preferred.exists():
        return preferred
    fallback = base_dir / "person_library_template"
    return fallback


def main() -> None:
    setup_env()
    base_dir = Path(__file__).parent

    default_video = r"C:\Users\huang\Videos\消失的妻子一卡样片\14.mp4"
    default_library = detect_default_library(base_dir)
    default_output = base_dir / "output"

    video_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(default_video)
    library_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else default_library
    output_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else default_output

    if not video_path.exists():
        print(f"[ERROR] Video not found: {video_path}")
        print("Usage: py run.py <video_path> [library_dir] [output_dir]")
        sys.exit(1)

    if not library_dir.exists():
        print(f"[WARN] Library directory not found: {library_dir}")
        print("The pipeline will still run, but may output mostly unknown identities.")

    has_mllm = bool(os.getenv("MLLM_API_KEY", "").strip() and os.getenv("MLLM_BASE_URL", "").strip())
    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
    if not has_mllm and not has_anthropic:
        print("[WARN] No LLM API key configured (MLLM_* or ANTHROPIC_API_KEY).")
        print("       Pipeline will use embedding-only matching.")

    print(f"[RUN] Video   : {video_path}")
    print(f"[RUN] Library : {library_dir}")
    print(f"[RUN] Output  : {output_dir}")
    print()

    from video_pipeline import VideoPipeline

    pipeline = VideoPipeline(str(video_path), str(library_dir), str(output_dir))
    person_segments, frame_results, stats = pipeline.run()

    print("\n" + "=" * 72)
    print("FINAL RESULTS")
    print("=" * 72)
    print(
        f"Duration: {stats['video_duration_s']}s | FPS: {stats['fps']:.2f} | "
        f"Tracks: {stats['total_tracks']} | Persons: {stats['known_persons']}"
    )
    print()
    for pid, pstats in stats.get("persons", {}).items():
        ratio_pct = pstats["appearance_ratio"] * 100
        name = pstats.get("person_name", pid)
        print(
            f"{pid:16s} ({name:4s})  {ratio_pct:6.2f}%  "
            f"{pstats['total_appearance_s']:8.2f}s  {pstats['segment_count']:3d} segments"
        )

    if "balance_analysis" in stats:
        ba = stats["balance_analysis"]
        print()
        print(
            "Balance analysis: "
            f"max={ba['max_ratio']*100:.2f}% min={ba['min_ratio']*100:.2f}% "
            f"std={ba['std_dev']:.4f} balanced={ba['is_balanced']}"
        )

    result_dir = output_dir / "results"
    print("\nOutput files:")
    print(f"  - {result_dir / 'person_segments.json'}")
    print(f"  - {result_dir / 'frame_results.json'}")
    print(f"  - {result_dir / 'person_frame_index.json'}")
    print(f"  - {result_dir / 'statistics.json'}")
    print("=" * 72)

    report_path = result_dir / "full_report.json"
    report = {
        "statistics": stats,
        "person_segments": person_segments,
        "frame_results_count": len(frame_results),
        "sample_frame_results": frame_results[:20],
    }
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[OK] Full report saved: {report_path}")


if __name__ == "__main__":
    main()
