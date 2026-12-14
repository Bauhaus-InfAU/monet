"""Everything that depends on Google's model. A new model is a change in this file only."""

MODEL = "gemini-nano-banana-3"
API_VERSION = "v1beta"
TIMEOUT_MS = 600_000

# Dollars per million tokens, from https://aistudio.google.com/docs/pricing
PRICE_IN = 1.50
PRICE_THINK = 7.50
PRICE_IMAGE = 30.0
IMAGE_TOKENS = {"1K": 1120, "2K": 1680, "4K": 3780, "8K": 11340}
PIXELS = {"2K": 4_000_000, "4K": 16_000_000, "8K": 64_000_000}      # roughly, for every proportion
MIN_PIXELS_FOR_8K = 2_500_000    # a 2K picture that was cut back to the proportion of its view

RATIOS = {name: int(name.split(":")[0]) / int(name.split(":")[1]) for name in (
    "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9")}

FREE_IMAGES = 4                 # more output images than this need a yes
MAX_VIEW_SIDE = 2048            # longest side of a view when it is sent
MAX_2K_PIXELS = 2048 * 2048     # largest picture the model edits as a whole
MAX_INPUTS = 14
MAX_LAYERS = 6
