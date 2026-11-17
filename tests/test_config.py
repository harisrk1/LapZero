"""Phase 0 smoke test: the package imports and the config is self-consistent.

No app logic exists yet; this just proves the test suite and imports work.
"""

from lapzero import config


def test_paths_point_inside_repo():
    for p in (config.CACHE_DIR, config.PUBLISHED_DIR, config.PREDICTIONS_DIR, config.WEB_DIR):
        assert config.ROOT_DIR in p.parents


def test_pit_loss_bounds_are_consistent():
    assert config.PIT_LOSS_MIN < config.PIT_LOSS_DEFAULT < config.PIT_LOSS_MAX
    assert 0 < config.PIT_LOSS_FACTOR_SC < config.PIT_LOSS_FACTOR_VSC < 1


def test_grades_are_ordered():
    bounds = [b for b, _ in config.GRADE_THRESHOLDS]
    assert bounds == sorted(bounds)


def test_every_compound_has_letter_and_colour():
    for c in config.KNOWN_COMPOUNDS:
        assert c in config.COMPOUND_LETTER and c in config.COMPOUND_COLOR
