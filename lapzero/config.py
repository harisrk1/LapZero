"""Every tunable constant in Lap Zero lives here.

Rule from CLAUDE.md: no magic numbers inside functions. If a function needs a
threshold, factor or default, it imports it from this file, so the whole
model's assumptions can be read (and questioned) in one place.
"""

from pathlib import Path

# --------------------------------------------------------------------------- paths
ROOT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT_DIR / "cache"              # FastF1 cache (git-ignored)
PUBLISHED_DIR = ROOT_DIR / "published"      # pipeline output JSON per race
PREDICTIONS_DIR = ROOT_DIR / "predictions"  # locked pre-race predictions (committed)
WEB_DIR = ROOT_DIR / "web"

# --------------------------------------------------------------------------- data
FIRST_GOOD_SEASON = 2018                    # reliable FastF1 timing from here on
DEMO_YEAR = 0                               # year=0 means the demo weekend
DEMO_SEED = 2026                            # fixed seed: the demo is identical every run
DEMO_TOTAL_LAPS = 57

DRY_COMPOUNDS = ("SOFT", "MEDIUM", "HARD")
WET_COMPOUNDS = ("INTERMEDIATE", "WET")
KNOWN_COMPOUNDS = DRY_COMPOUNDS + WET_COMPOUNDS
COMPOUND_LETTER = {"SOFT": "S", "MEDIUM": "M", "HARD": "H", "INTERMEDIATE": "I", "WET": "W"}
COMPOUND_COLOR = {
    "SOFT": "#ff3b3b", "MEDIUM": "#ffd23f", "HARD": "#e8e8e8",
    "INTERMEDIATE": "#39b54a", "WET": "#3d7cff",
}

# FastF1 TrackStatus codes -> our labels (a lap can carry several codes).
TRACK_STATUS = {"1": "GREEN", "2": "YELLOW", "4": "SC", "5": "RED", "6": "VSC", "7": "VSC"}
NEUTRALISED_CODES = ("4", "5", "6", "7")    # laps with these are never "clean"

# --------------------------------------------------------------------------- tyre model (model.py)
CLEAN_LAP_MAX_RATIO = 1.07     # drop laps slower than 107% of the driver's median
FUEL_EFFECT = 0.06             # s/lap of fuel burned (car gets faster as it empties)
MAD_OUTLIER_K = 3.0            # robust refit: drop residuals > 3 x MAD
MIN_COMPOUND_LAPS = 15         # only model compounds with at least this many clean laps
MAX_STINT_FACTOR = 1.1         # max stint = observed max tyre age x 1.1 ...
MIN_MAX_STINT = 10             # ... but never less than 10 laps

PIT_LOSS_DEFAULT = 22.0        # s, fallback when a race has too few green-flag stops
PIT_LOSS_MIN = 15.0            # clamp the estimate to a plausible range
PIT_LOSS_MAX = 35.0
PIT_LOSS_WINDOW = 5            # reference pace = driver's median clean lap within +/-5 laps
PIT_LOSS_FACTOR_SC = 0.45      # a stop under the safety car costs 45% of a green stop
PIT_LOSS_FACTOR_VSC = 0.60     # ... and 60% under a virtual safety car
PIT_LOSS_MIN_STOPS = 3         # need this many green-flag stops to trust the estimate

MAD_SCALE = 1.4826             # MAD x 1.4826 = standard deviation for normal noise, so
                               # "3 x MAD" drops laps more than ~3 sigma from the fit
MIN_SHARED_DRIVERS = 3         # a compound's pace offset is only *fitted* if at least
                               # this many drivers also ran the reference compound;
                               # otherwise drivers' pace and compound pace can't be told apart

# Typical dry-compound behaviour, used only when a race has too little data on a
# compound (and as weak priors for predictions). offset is relative to SOFT.
COMPOUND_PRIORS = {
    "SOFT":   {"offset": 0.0, "b": 0.070, "q": 0.0020, "max_stint": 25},
    "MEDIUM": {"offset": 0.5, "b": 0.045, "q": 0.0010, "max_stint": 35},
    "HARD":   {"offset": 0.9, "b": 0.030, "q": 0.0005, "max_stint": 45},
}

# --------------------------------------------------------------------------- strategy (strategy.py)
MIN_STINT = 5                  # laps
MAX_STOPS = 3
THREE_STOP_GRID = 2            # 3-stop plans are searched on a 2-lap grid
TOP_PLANS = 8
PIT_WINDOW_TOLERANCE = 1.0     # s: laps within +1.0 s of a plan's best form its window
LIVE_LOOKAHEAD = 10            # live call compares "box in k" for k <= 10
LOW_CONFIDENCE_DELTA = 0.5     # s: calls closer than this are flagged low confidence
MEDIUM_CONFIDENCE_DELTA = 1.5  # s: closer than this is medium confidence, else high
OUTLAP_PENALTY = 1.0           # s added to an out-lap on cold new tyres (undercut maths)
OPTIMIZER_TIME_BUDGET = 2.0    # s, target runtime for the race-start optimizer

# --------------------------------------------------------------------------- simulator (sim.py)
DIRTY_AIR_GAP = 0.3            # s behind the car ahead when stuck in traffic
OVERTAKE_DELTA_DEFAULT = 0.8   # s pace advantage needed to pass (fallback)
PASS_PROBABILITY_SCALE = 0.25  # Monte Carlo: sigmoid((delta - OVERTAKE_DELTA) / 0.25)
SC_PACE_FACTOR = 1.4           # SC laps run at 1.4 x the median lap time
SC_RESTART_GAP = 0.8           # s per position once the field has closed up
LAP_NOISE_STD_DEFAULT = 0.3    # s, Monte Carlo lap-time noise if the fit gives none
VSC_PACE_FACTOR = 1.3          # VSC laps run at 1.3 x median, gaps are kept
PIT_IN_SHARE = 0.25            # share of the pit loss on the in-lap (the rest on the out-lap)
GRID_GAP = 0.35                # s between grid slots crossing the line on lap 1 (pre-race mode)
LAP1_EXTRA = 3.0               # s, standing start penalty on lap 1 (pre-race mode)
OVERTAKE_MIN_PASSES = 5        # need this many real passes to estimate OVERTAKE_DELTA
OVERTAKE_PERCENTILE = 20       # OVERTAKE_DELTA = 20th percentile of pass pace advantages
OVERTAKE_DELTA_RANGE = (0.2, 2.0)
PASS_IGNORE_MARGIN = 5.0       # s: a car this far ahead of the car "in front" isn't passing it
                               # (lapped traffic / timing artefact), so no traffic rule applies
PASS_GAP_MAX = 1.5             # s: only cars this close on the previous lap count as a pass

# --------------------------------------------------------------------------- what-if, predictions, accuracy
WHATIF_MC_RUNS = 200
PREDICT_MC_RUNS = 500
LONG_RUN_MIN_LAPS = 5          # practice long run: >= 5 consecutive laps on one set
PRIOR_LAPS = 30                # a prior counts as this many laps of evidence when blending
DEFAULT_SC_PROBABILITY = 0.5   # chance of at least one SC/VSC when a circuit has no history
OFFSET_PRIOR_SE = 0.15         # s, uncertainty of a prior compound offset (Monte Carlo)
PIT_LOSS_PRIOR_SE = 1.0        # s, uncertainty of the pit loss (Monte Carlo)
NO_SC_HISTORY_PROBABILITY = 0.25  # SC chance at a circuit whose last race had no SC/VSC
PIT_LOSS_FLOOR = 10.0          # s, lowest pit loss a Monte Carlo sample may draw
TEAM_WEAR_RANGE = (0.6, 1.6)   # a team's wear vs the field is clipped to this range ...
TEAM_WEAR_SHRINK_RUNS = 3      # ... and shrunk toward 1.0 with weight n / (n + 3)
PREDICT_MAX_STOPS_MC = 2       # Monte Carlo samples search 1-2 stops (3-stops ~never win, 10x slower)
ACCURACY_TRAIN_FRACTION = 0.6  # fit on laps <= 60% of the race, test on the rest
WRONG_LIST_SIZE = 3            # "Where we got it wrong": the 3 biggest misses

# --------------------------------------------------------------------------- verdicts (verdicts.py)
# (upper bound of cost in seconds, grade); anything above the last bound is F.
GRADE_THRESHOLDS = ((0.5, "A+"), (1.5, "A"), (3.0, "B"), (6.0, "C"), (10.0, "D"))
GRADE_WORST = "F"
VERDICT_MOVE_LAPS = (-5, -4, -3, -2, -1, 1, 2, 3, 4, 5)   # alternative stop laps tried
VERDICT_MC_RUNS = 30           # Monte Carlo runs per verdict for its confidence
VERDICT_CONFIDENCE = (0.85, 0.65)  # share of runs agreeing: >= high, >= medium, else low
VERDICT_AGREE_WITHIN = 2       # "BOX IN k" with k <= 2 counts as agreeing with a stop

# --------------------------------------------------------------------------- web/API
API_HOST = "127.0.0.1"
API_PORT = 8000
FOOTER_DISCLAIMER = (
    "Lap Zero is unofficial and not associated in any way with the Formula 1 companies. "
    "F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP, GRAND PRIX and related "
    "marks are trade marks of Formula One Licensing B.V. Data via FastF1."
)

# --------------------------------------------------------------------------- web serving
GZIP_MIN_BYTES = 1000                # compress responses bigger than this
STATIC_ASSET_MAX_AGE = 7 * 24 * 3600  # seconds browsers may cache /vendor and /fonts

# --------------------------------------------------------------------------- accounts + Pro (accounts.py, billing.py)
# Settings that differ per deployment (secrets, Stripe ids, the site URL) come from
# environment variables, never from this file: see README "Running the paid version".
DATA_DIR = ROOT_DIR / "data"                 # local SQLite database (git-ignored)
DEFAULT_DB_PATH = DATA_DIR / "lapzero.db"    # override with LAPZERO_DB (Render: the disk)
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 256                    # scrypt of huge inputs is a cheap DoS
EMAIL_MAX_LENGTH = 254                       # the longest valid email address
SCRYPT_N = 2 ** 14                           # scrypt cost: ~50 ms per hash, 16 MB memory
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_SALT_BYTES = 16
SCRYPT_KEY_BYTES = 32
SESSION_COOKIE = "lz_session"
SESSION_DAYS = 30                            # sign-in lasts this long
LOGIN_MAX_FAILS = 8                          # failed sign-ins allowed per window ...
LOGIN_WINDOW_S = 15 * 60                     # ... per email and per IP address
SIGNUP_MAX_PER_IP = 5                        # new accounts allowed per IP address ...
SIGNUP_WINDOW_S = 60 * 60                    # ... per hour
LIMITER_MAX_KEYS = 10_000                    # forget idle keys past this, so memory stays bounded
NOTE_MAX_LENGTH = 2000                       # one preview note (private mode)
NOTES_MAX = 500                              # notes kept at most
WHATIF_MAX_CHANGES = 4                       # changes in one what-if request (yours + a rival's)
PRO_PRICE_MONTHLY_USD = 4.99                 # shown on the page; Stripe's price is the truth
PRO_PRICE_YEARLY_USD = 49.00
PRO_STATUSES = ("active", "trialing", "past_due")  # Stripe statuses that keep Pro on
STRIPE_API_BASE = "https://api.stripe.com/v1"
STRIPE_TIMEOUT_S = 15
STRIPE_SIGNATURE_TOLERANCE_S = 300           # reject webhooks signed > 5 min ago (replays)
