"""
score_loop_seam.py

Objectively score how well a clip will loop, BEFORE committing to a full render.

Why this exists: we have historically judged loops by pulling seam frames and
looking at them. That works, but it is slow (and we have twice shipped a video
whose loop flaw only became obvious later — video_09's travelling star,
video_13's zoom). This gives a fast numeric pre-check so a bad loop is caught
before a 2-hour render, not after.

Two things are measured, because appearance alone is NOT sufficient:

  1. APPEARANCE — SSIM between the clip's last frame and first frame.
     High SSIM means the two frames look alike.

  2. VELOCITY — how fast content is moving at the END of the clip vs at the
     START. Two frames can look nearly identical (high SSIM) and still visibly
     "hitch" at the loop, because the motion is travelling at a different speed
     on either side of the cut. This is the failure mode a pure frame-diff
     misses.

     NOTE: this is a mean-absolute-difference proxy for motion magnitude, not
     true optical flow (no cv2 available). It captures "how much is changing
     per frame" but not direction. Good enough to flag a mismatch; not a
     substitute for watching the seam.

LIMITATIONS — read before trusting the verdict:

  * It CANNOT detect a single dominant travelling object (video_09's star,
    video_07's light streak). Those clips score average-to-good while being
    unloopable, because one object moving against an otherwise calm field
    barely moves an aggregate number. Step 0 of the Loop Playbook (watch the
    clip and look for one-way movers) is still mandatory.
  * It does not know about zoom specifically, only that "a lot changed."
  * It suggests a fade length by interpolating between six known data points.
    Treat that as a starting guess, not an answer — every fade we have shipped
    still went through a watch-and-adjust pass.

In short: this narrows down where to start and catches gross failures early.
It does not replace looking at the seam.

Usage:
  python execution/score_loop_seam.py .tmp/raw/video_14.mp4
  python execution/score_loop_seam.py .tmp/raw/*.mp4        # compare several
"""

import sys
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

# CALIBRATION — measured 2026-07-30 against clips whose real outcome we know.
# The first draft of this script used SSIM as the primary signal and was WRONG:
# it flagged video_11 / video_12 / video-13 as "POOR" even though all three
# shipped and were approved. Dense star fields inherently score low on SSIM
# because stars are high-frequency detail, so a low SSIM does not mean a bad
# loop. Recalibrated to use jump_ratio (seam change vs the clip's own normal
# per-frame change) as the primary signal:
#
#   clip                        SSIM   jump   real outcome
#   video_10 (natural window)   0.982  1.02x  cleanest seam we have shipped
#   video_09 (travelling star)  0.563  3.01x  SHIPPED WITH VISIBLE POP
#   video-13 milky way          0.175 11.54x  fine with --fade 2.5
#   video_12                    0.111 15.39x  fine with --fade 1.7
#   video_11                    0.177 16.19x  fine with --fade 2.0
#   video_13 spiral (zoom)      0.111 31.02x  REJECTED, unusable
#
# Note video_09 scores BETTER than clips that turned out fine. Its flaw was a
# single dominant travelling star — a structural problem no aggregate metric
# detects. This script cannot replace watching the clip; see LIMITATIONS below.
JUMP_HARD_CUT = 1.5   # at/below: seam change ≈ normal motion, hard cut works
JUMP_CROSSFADE = 20.0 # up to here: crossfade territory (all our shipped fades)
JUMP_POOR = 25.0      # above: expect trouble (video_13 zoom was 31x)


def extract_frames(clip: Path, tmpdir: Path, scale: str = "480:270"):
    """Decode the whole clip to small grayscale PNGs (continuous decode, no
    seeking — seeking gives phantom motion spikes on some codecs)."""
    out = tmpdir / "f_%04d.png"
    cmd = [
        "ffmpeg", "-y", "-i", str(clip),
        "-vf", f"scale={scale}",
        "-loglevel", "error", str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    files = sorted(tmpdir.glob("f_*.png"))
    return [np.array(Image.open(f).convert("L"), dtype=np.float64) for f in files]


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Standard SSIM (Wang et al.) with a Gaussian window, sigma=1.5."""
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a = gaussian_filter(a, 1.5)
    mu_b = gaussian_filter(b, 1.5)
    mu_a_sq, mu_b_sq, mu_ab = mu_a ** 2, mu_b ** 2, mu_a * mu_b
    sigma_a = gaussian_filter(a * a, 1.5) - mu_a_sq
    sigma_b = gaussian_filter(b * b, 1.5) - mu_b_sq
    sigma_ab = gaussian_filter(a * b, 1.5) - mu_ab
    num = (2 * mu_ab + C1) * (2 * sigma_ab + C2)
    den = (mu_a_sq + mu_b_sq + C1) * (sigma_a + sigma_b + C2)
    return float(np.mean(num / den))


def velocity(frames, i: int, j: int) -> float:
    """Motion magnitude proxy: mean abs difference between two frames."""
    return float(np.abs(frames[i] - frames[j]).mean())


def score(clip: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        frames = extract_frames(clip, Path(td))
    n = len(frames)
    if n < 4:
        raise RuntimeError(f"{clip.name}: only {n} frames, too short to score.")

    seam_ssim = ssim(frames[-1], frames[0])

    # Speed entering the loop point vs speed leaving it.
    v_end = velocity(frames, n - 2, n - 1)
    v_start = velocity(frames, 0, 1)
    v_ref = max(v_end, v_start, 1e-6)
    v_mismatch = abs(v_end - v_start) / v_ref

    # Baseline motion = typical frame-to-frame change through the clip.
    baseline = float(np.median([velocity(frames, i - 1, i) for i in range(1, n)]))
    seam_jump = velocity(frames, n - 1, 0)
    jump_ratio = seam_jump / baseline if baseline > 0 else float("inf")

    if jump_ratio <= JUMP_HARD_CUT:
        verdict = "HARD CUT OK — seam change ≈ normal motion"
    elif jump_ratio <= JUMP_CROSSFADE:
        # Suggest a fade length from where it falls in the calibrated band.
        fade = 1.0 if jump_ratio < 8 else (2.0 if jump_ratio < 14 else 2.5)
        verdict = f"CROSSFADE — try --fade {fade}"
    elif jump_ratio <= JUMP_POOR:
        verdict = "MARGINAL — near the level that failed before; verify by eye"
    else:
        verdict = "POOR — likely zoom/scale growth; regenerate rather than blend"

    if v_mismatch > 0.30:
        verdict += "  [+velocity mismatch]"

    return {
        "clip": clip.name,
        "frames": n,
        "ssim": seam_ssim,
        "v_end": v_end,
        "v_start": v_start,
        "v_mismatch": v_mismatch,
        "baseline": baseline,
        "jump_ratio": jump_ratio,
        "verdict": verdict,
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    print(f"{'clip':<38} {'SSIM':>6} {'vel Δ':>7} {'jump':>7}  verdict")
    print("-" * 100)
    for arg in sys.argv[1:]:
        p = Path(arg)
        if not p.exists():
            print(f"{p.name:<38} (not found)")
            continue
        try:
            r = score(p)
            print(
                f"{r['clip']:<38} {r['ssim']:>6.3f} {r['v_mismatch']*100:>6.1f}% "
                f"{r['jump_ratio']:>6.2f}x  {r['verdict']}"
            )
        except Exception as e:
            print(f"{p.name:<38} ERROR: {e}")


if __name__ == "__main__":
    main()
