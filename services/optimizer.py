from services.errors import ProcessingError


QUALITY_PRESETS = {
    "high": {"crf": "20", "preset": "slow"},
    "balanced": {"crf": "23", "preset": "medium"},
    "small": {"crf": "28", "preset": "slow"},
}

RESOLUTION_HEIGHTS = {
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
}

REEL_WIDTH = 1080
REEL_HEIGHT = 1920


def _even_fit_dimensions(width, height, max_width, max_height, allow_upscale=False):
    scale = min(max_width / width, max_height / height)
    if not allow_upscale:
        scale = min(scale, 1.0)
    scaled_width = max(2, int(width * scale) // 2 * 2)
    scaled_height = max(2, int(height * scale) // 2 * 2)
    return scaled_width, scaled_height


def build_video_filter(
    width,
    height,
    resolution="original",
    reels=False,
    reels_mode="fit",
    allow_upscale=False,
):
    if reels:
        if reels_mode == "fit":
            scaled_width, scaled_height = _even_fit_dimensions(
                width, height, REEL_WIDTH, REEL_HEIGHT, allow_upscale
            )
            return (
                f"scale={scaled_width}:{scaled_height}:"
                "force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={REEL_WIDTH}:{REEL_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black"
            )

        reel_scale = min(REEL_WIDTH // 18, REEL_HEIGHT // 32)
        if not allow_upscale:
            if width < 18 or height < 32:
                raise ProcessingError(
                    "This source is too small for a vertical crop without upscaling. Enable upscaling or choose fit mode."
                )
            reel_scale = min(reel_scale, width // 18, height // 32)
        reel_scale = max(1, reel_scale)
        output_width = 18 * reel_scale
        output_height = 32 * reel_scale
        return (
            f"scale={output_width}:{output_height}:force_original_aspect_ratio=increase,"
            f"crop={output_width}:{output_height}"
        )

    if resolution == "original":
        if width % 2 == 0 and height % 2 == 0:
            return None
        scaled_width, scaled_height = _even_fit_dimensions(width, height, width, height)
        return (
            f"scale={scaled_width}:{scaled_height}:"
            "force_original_aspect_ratio=decrease:force_divisible_by=2"
        )

    max_height = RESOLUTION_HEIGHTS[resolution]
    scaled_width, scaled_height = _even_fit_dimensions(
        width, height, 16384, max_height, allow_upscale
    )
    if (scaled_width, scaled_height) == (width, height):
        return None
    return (
        f"scale={scaled_width}:{scaled_height}:"
        "force_original_aspect_ratio=decrease:force_divisible_by=2"
    )
