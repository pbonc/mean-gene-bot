"""Reviewer regressions: SQLite files are created only under TemporaryDirectory."""
import asyncio
import math
import ast
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from bot.fishing import config as c
from bot.fishing.service import FishingService
from tests.fishing_legacy_methods import LegacyFishingService


class ReviewerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fishing-review-")
        self.addCleanup(self.temp.cleanup)
        self.service = FishingService(str(Path(self.temp.name) / "current.db"))
        with patch("bot.fishing.service.time.time", return_value=123):
            asyncio.run(self.service.set_enabled("42", "Viewer", True))

    def row(self):
        with closing(self.service._connect()) as db:
            return dict(db.execute("SELECT * FROM anglers WHERE user_id='42'").fetchone())

    def update(self, **values):
        with closing(self.service._connect()) as db:
            db.execute("UPDATE anglers SET " + ",".join(k+"=?" for k in values) + " WHERE user_id='42'", tuple(values.values()))
            db.commit()

    def test_exact_marked_currencies_and_all_unrelated_fields(self):
        for name in ("Viewer", "IAMDar"):
            for gold, points in ((0, 0), (17, 987654), (987654, 17), (150, 1250), (2**53+1, 2**53+3)):
                self.update(display_name=name, gold=gold, fishing_points=points, boat_tier=9,
                            selected_boat_tier=3, active_bait="spinner", boat_color="#123456",
                            total_catches=71, total_weight=99.5, sink_tokens=4, mk1220=2,
                            deployment_until=456, cooldown_reason="fixture")
                before = self.row()
                for _ in range(2):
                    FishingService(self.service.db_path)
                    self.assertEqual(self.row(), before)

    def test_marker_matrix_retains_overloaded_currency_and_grant(self):
        for split in (False, True):
            for grant in (False, True):
                for name, minimum in (("Viewer", 150), ("IAMDar", 1250)):
                    for gold, points in ((54321, 17), (17, 54321)):
                        self.update(display_name=name, gold=gold, fishing_points=points,
                                    boat_tier=12, selected_boat_tier=3)
                        before = self.row()
                        with closing(self.service._connect()) as db:
                            for key, present in (("currency_split_v1", split), ("gold_grant_2026_v1", grant)):
                                db.execute("DELETE FROM fishing_meta WHERE key=?", (key,))
                                if present:
                                    db.execute("INSERT INTO fishing_meta VALUES(?, '1')", (key,))
                            db.commit()
                        expected = dict(before, gold=gold if split else 0,
                                        fishing_points=points if split else max(points, gold))
                        if not grant:
                            expected["gold"] = max(expected["gold"], minimum)
                        for _ in range(2):
                            FishingService(self.service.db_path)
                            self.assertEqual(self.row(), expected)

    def test_historical_integer_highest_edges_keep_selection_and_fields(self):
        for highest in (-10, 0, 1, 4, 9, 10, 99):
            for selected in (None, 0, 1, 3, 9, 10, "oops"):
                self.update(boat_tier=highest, selected_boat_tier=selected, gold=17, fishing_points=98765)
                before = self.row()
                expected_highest = max(1, highest)
                available = min(9, expected_highest)
                expected_selected = selected if type(selected) is int and 1 <= selected <= available else available
                for _ in range(2):
                    FishingService(self.service.db_path)
                    after = self.row()
                    self.assertEqual(after, dict(before, boat_tier=expected_highest, selected_boat_tier=expected_selected))
                    self.service.boat_status_text(after)
                    asyncio.run(self.service.snapshot())
                    with closing(self.service._connect()) as db, patch.object(self.service.rng, "random", return_value=1):
                        self.assertEqual(self.service._roll_catch(db, after, "sunny")[0]["kind"], "no_catch")
                    with closing(self.service._connect()) as db, patch.object(self.service.rng, "choices", return_value=["__treasure__"]), patch.object(self.service, "_weighted_choice", return_value=c.CHEST_TIERS[0]), patch.object(self.service.rng, "randint", return_value=10):
                        self.service._roll_successful_catch(db, after, "sunny")
                        reward = dict(db.execute("SELECT * FROM anglers WHERE user_id='42'").fetchone())
                        amount = round(10*c.BOATS[expected_selected-1].get("treasure_gold_multiplier", 1))
                        self.assertEqual(reward, dict(after, gold=17+amount))
                        db.rollback()

    def test_differential_legacy_medal_weight_points_stats_and_records(self):
        legacy = LegacyFishingService(str(Path(self.temp.name) / "legacy.db"))
        # Identical rows, with deterministic events and record timestamps.
        with closing(legacy._connect()) as db:
            before = self.row()
            db.execute("INSERT INTO anglers("+",".join(before)+") VALUES("+",".join("?" for _ in before)+")", tuple(before.values()))
            db.commit()
        boundaries = {0.0, math.nextafter(1, 0)}
        cumulative = 0.0
        for _, chance in c.TIER_CHANCES:
            cumulative += chance
            if cumulative < 1:
                boundaries.update((math.nextafter(cumulative, 0), cumulative, math.nextafter(cumulative, 1)))
        cases = 0
        for sid, cfg in list(c.SPECIES.items())[:9]:
            # Every one-decimal rounding transition, plus medal thresholds and endpoints.
            weights = {cfg['min'], cfg['max'], *cfg['tiers']}
            for n in range(math.floor(cfg['min']*10), math.ceil(cfg['max']*10)):
                midpoint = (n+.5)/10
                weights.update((math.nextafter(midpoint, -math.inf), midpoint, math.nextafter(midpoint, math.inf)))
            for roll in sorted(boundaries):
                for raw in sorted(weights):
                    # uniform stub clamps a chosen absolute probe into each legacy range.
                    uniform = lambda lo, hi: max(lo, min(hi, raw))
                    with patch.object(self.service.rng, 'random', return_value=roll), patch.object(self.service.rng, 'uniform', side_effect=uniform), patch.object(legacy.rng, 'random', return_value=roll), patch.object(legacy.rng, 'uniform', side_effect=uniform):
                        expected = legacy._roll_tier_and_weight(cfg)
                        self.assertEqual(self.service._roll_tier_and_weight(cfg), expected)
                    cases += 1
                # Award endpoints, midpoint, and all medal rounding boundaries for each boat.
                for raw in (cfg['min'], cfg['max'], *(v+d for v in cfg['tiers'] for d in (-.05, 0, .05))):
                    for boat in range(1, 6):
                        outputs = []
                        for service in (legacy, self.service):
                            with closing(service._connect()) as db, patch.object(service.rng, 'random', return_value=roll), patch.object(service.rng, 'uniform', side_effect=lambda lo, hi: max(lo, min(hi, raw))), patch.object(service, '_event', side_effect=lambda kind, **payload: dict(kind=kind, payload=payload)), patch('bot.fishing.service.time.time', return_value=123):
                                row = dict(before, boat_tier=9, selected_boat_tier=boat)
                                if service is legacy and boat == 5:
                                    tier, weight = legacy._roll_tier_and_weight(cfg)
                                    weight = min(cfg['max'], round(weight*1.03, 1))
                                    tier = ('bronze','silver','gold','diamond')[sum(weight >= t for t in cfg['tiers'])]
                                    with patch.object(legacy, '_roll_tier_and_weight', return_value=(tier, weight)):
                                        events = service._award_species_catch(db, row, sid)
                                else:
                                    events = service._award_species_catch(db, row, sid)
                                outputs.append((events, [tuple(r) for r in db.execute('SELECT * FROM species_stats')], [tuple(r) for r in db.execute('SELECT * FROM lake_records')], tuple(db.execute("SELECT fishing_points,total_weight,total_catches,gold FROM anglers").fetchone())))
                                db.rollback()
                        self.assertEqual(*outputs, (sid, roll, raw, boat))
        print(f'Differential legacy roll probes: {cases}; award comparisons include boats 1-5')

    def test_frozen_reference_matches_committed_methods(self):
        source = subprocess.check_output([
            'git', 'cat-file', 'blob',
            'af5304386b6244212a814ccb233ce4447075630a:bot/fishing/service.py',
        ], text=True, encoding='utf-8')
        frozen = Path('tests/fishing_legacy_methods.py').read_text(encoding='utf-8')
        for name in ('_roll_tier_and_weight', '_award_species_catch'):
            nodes = [next(n for n in ast.walk(ast.parse(s))
                          if isinstance(n, ast.FunctionDef) and n.name == name)
                     for s in (source, frozen)]
            self.assertEqual(ast.dump(nodes[0]), ast.dump(nodes[1]))

    def test_missing_null_and_absent_highest_preserve_row(self):
        # Synthetic schema variants only; never relax the production schema.
        for variant in ('omitted', 'null', 'absent'):
            for selected in (None, 3):
                with self.subTest(variant=variant, selected=selected):
                    self.update(gold=7500, fishing_points=54321,
                                selected_boat_tier=selected, active_bait='spinner',
                                total_catches=71, total_weight=99.5, sink_tokens=4)
                    before = self.row()
                    with closing(self.service._connect()) as db:
                        db.execute('ALTER TABLE anglers DROP COLUMN boat_tier')
                        if variant != 'absent':
                            db.execute('ALTER TABLE anglers ADD COLUMN boat_tier INTEGER DEFAULT 1')
                        if variant == 'null':
                            db.execute('UPDATE anglers SET boat_tier=NULL')
                        db.commit()
                    expected = dict(before, boat_tier=8,
                                    selected_boat_tier=3 if selected == 3 else 8)
                    for _ in range(2):
                        FishingService(self.service.db_path)
                        self.assertEqual(self.row(), expected)
                        self.service.boat_status_text(self.row())
                        asyncio.run(self.service.snapshot())

    def test_recomputation_only_receives_adjusted_weight(self):
        cfg = c.SPECIES['bluegill']
        for boat in range(1, 10):
            for rolled_tier, weight in (('silver', 1.1), ('silver', 1.5), ('diamond', 2.1)):
                with closing(self.service._connect()) as db, patch.object(
                    self.service, '_roll_tier_and_weight', return_value=(rolled_tier, weight)
                ), patch.object(self.service, 'medal_for_weight', wraps=self.service.medal_for_weight) as medal:
                    row = dict(self.row(), boat_tier=9, selected_boat_tier=boat)
                    event = self.service._award_species_catch(db, row, 'bluegill')[0]['payload']
                    if boat == 5:
                        adjusted = min(cfg['max'], round(weight * 1.03, 1))
                        medal.assert_called_once_with(cfg, adjusted)
                        self.assertEqual(event['weight'], adjusted)
                        self.assertEqual(event['tier'], self.service.medal_for_weight(cfg, adjusted))
                    else:
                        medal.assert_not_called()
                        self.assertEqual((event['tier'], event['weight']), (rolled_tier, weight))
                    db.rollback()


if __name__ == '__main__':
    unittest.main()
