import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta, timezone

from bot.gamewatch import football_score_play_pending, football_updates, format_update, is_watchable, mlb_updates, should_announce, should_announce_nba_tts
from bot.sports_api import SportsAPIManager, _mlb_team_has_baserunner


class GameWatchFetchTests(unittest.IsolatedAsyncioTestCase):
    async def test_queries_individual_days_and_deduplicates_events(self):
        manager = SportsAPIManager()
        event = {
            "id": "123", "date": "2026-09-28T00:00Z",
            "status": {"type": {"state": "in", "completed": False}},
            "competitions": [{"competitors": [
                {"homeAway": "home", "score": "2", "team": {"displayName": "Home"}},
                {"homeAway": "away", "score": "1", "team": {"displayName": "Away"}},
            ]}],
        }
        session = MagicMock()
        response = session.get.return_value.__aenter__.return_value
        response.raise_for_status = MagicMock()
        response.json = AsyncMock(return_value={"events": [event]})
        games = await manager._fetch_gamewatch_league(session, "MLB", "https://example.test")
        dates = [call.kwargs["params"]["dates"] for call in session.get.call_args_list]
        self.assertEqual(3, len(set(dates)))
        parsed = [datetime.strptime(date, "%Y%m%d") for date in dates]
        self.assertEqual(timedelta(days=1), parsed[1] - parsed[0])
        self.assertEqual(timedelta(days=1), parsed[2] - parsed[1])
        self.assertEqual(1, len(games))
        self.assertTrue(is_watchable(games[0]))
        self.assertEqual(2, games[0]["home_score"])

    async def test_failed_feeds_are_not_reported_as_no_games(self):
        manager = SportsAPIManager()
        with patch.object(manager, "_fetch_gamewatch_league", new=AsyncMock(side_effect=RuntimeError("unavailable"))):
            with self.assertRaisesRegex(RuntimeError, "scoreboards unavailable"):
                await manager.fetch_gamewatch_games()

    async def test_successful_empty_feeds_return_empty_list(self):
        manager = SportsAPIManager()
        with patch.object(manager, "_fetch_gamewatch_league", new=AsyncMock(return_value=[])):
            self.assertEqual([], await manager.fetch_gamewatch_games())

    async def test_healthy_league_survives_another_leagues_failure(self):
        manager = SportsAPIManager()
        live = game("MLB")
        with patch.object(manager, "_fetch_gamewatch_league", new=AsyncMock(side_effect=[RuntimeError("unavailable"), [], [live], []])):
            self.assertEqual([live], await manager.fetch_gamewatch_games())


def game(sport="NHL", home=0, away=0, period=1, completed=False, state="in"):
    return {
        "id": "1", "sport": sport, "home": "Home", "away": "Away",
        "home_score": home, "away_score": away, "period": period,
        "completed": completed, "state": state, "detail": "2nd 4:20",
        "start_time": datetime.now(timezone.utc),
    }


class GameWatchPolicyTests(unittest.TestCase):
    def test_nba_tts_waits_five_minutes_even_for_lead_points_or_period_changes(self):
        previous = game("NBA", home=20, away=15)
        for current in (
            game("NBA", home=20, away=21),
            game("NBA", home=40, away=30),
            game("NBA", home=20, away=15, period=2),
        ):
            self.assertFalse(should_announce_nba_tts(previous, current, 299))
            self.assertTrue(should_announce_nba_tts(previous, current, 300))

    def test_nba_tts_final_bypasses_interval_and_unchanged_score_stays_quiet(self):
        previous = game("NBA", home=20, away=15)
        self.assertTrue(should_announce_nba_tts(previous, {**previous, "completed": True}, 1))
        self.assertFalse(should_announce_nba_tts(previous, previous, 600))

    def test_game_unlocks_fifteen_minutes_before_start(self):
        now = datetime.now(timezone.utc)
        self.assertTrue(is_watchable({**game(state="pre"), "start_time": now + timedelta(minutes=15)}, now))
        self.assertFalse(is_watchable({**game(state="pre"), "start_time": now + timedelta(minutes=16)}, now))

    def test_non_basketball_announces_every_score(self):
        self.assertTrue(should_announce(game(), game(home=1), 10))

    def test_nba_uses_point_time_and_lead_gates(self):
        previous = game("NBA", home=20, away=15)
        self.assertFalse(should_announce(previous, game("NBA", home=24, away=19), 30))
        self.assertTrue(should_announce(previous, game("NBA", home=25, away=20), 30))
        self.assertTrue(should_announce(previous, game("NBA", home=24, away=19), 180))
        self.assertTrue(should_announce(previous, game("NBA", home=20, away=21), 30))

    def test_period_and_final_always_announce(self):
        self.assertTrue(should_announce(game(), game(period=2), 1))
        self.assertTrue(should_announce(game(), game(completed=True, state="post"), 1))

    def test_update_contains_score_and_summary(self):
        text = format_update(game(home=3, away=2))
        self.assertEqual("GameWatch NHL: Home 3, Away 2. 2nd 4:20.", text)

    def test_update_lists_leading_team_first_and_preserves_tie_order(self):
        self.assertEqual(
            "GameWatch NFL: Away 14, Home 7. 2nd 4:20.",
            format_update(game("NFL", home=7, away=14)),
        )
        self.assertEqual(
            "GameWatch NFL: Away 7, Home 7. 2nd 4:20.",
            format_update(game("NFL", home=7, away=7)),
        )

    def test_mlb_does_not_announce_inning_or_pitch_noise(self):
        previous = game("MLB", period=1)
        current = {**game("MLB", period=2), "detail": "Pitch 1 : Strike 1 Looking"}
        self.assertFalse(should_announce(previous, current, 600))
        self.assertEqual([], mlb_updates(previous, current))

    def test_mlb_scoring_update_uses_scoring_play(self):
        previous = {**game("MLB"), "home_team_id": "1", "away_team_id": "2"}
        current = {
            **game("MLB", home=2),
            "home_team_id": "1",
            "away_team_id": "2",
            "scoring_plays": [{
                "team_id": "1", "runs": 2, "home_score": 2,
                "away_score": 0, "text": "Smith homered, Jones scored.",
            }],
        }
        self.assertEqual(
            ["GameWatch MLB: Home 2, Away 0. Smith homered, Jones scored."],
            mlb_updates(previous, current),
        )

    def test_mlb_scoring_play_must_match_scoring_team_and_score(self):
        previous = {
            **game("MLB", home=3, away=0),
            "home_team_id": "29", "away_team_id": "25",
        }
        current = {
            **game("MLB", home=3, away=1),
            "home": "Diamondbacks", "away": "Padres",
            "home_team_id": "29", "away_team_id": "25",
            "scoring_plays": [
                {"team_id": "25", "runs": 1, "home_score": 3, "away_score": 1, "text": "Campusano singled, France scored."},
                {"team_id": "29", "runs": 3, "home_score": 3, "away_score": 0, "text": "Tawa homered, two scored."},
            ],
        }
        self.assertEqual(
            ["GameWatch MLB: Diamondbacks 3, Padres 1. Campusano singled, France scored."],
            mlb_updates(previous, current),
        )

    def test_mlb_pitching_change_and_milestone_are_announced(self):
        previous = {
            **game("MLB"),
            "current_pitchers": {"1": {"id": "10", "name": "Old Arm", "team": "Home"}},
            "milestones": [],
        }
        current = {
            **game("MLB"),
            "current_pitchers": {"1": {"id": "11", "name": "New Arm", "team": "Home"}},
            "milestones": [{"key": "11:no-hitter", "kind": "no-hitter", "pitcher": "New Arm", "team": "Home", "innings": 6.0}],
        }
        updates = mlb_updates(previous, current)
        self.assertIn("GameWatch MLB pitching change: New Arm replaces Old Arm for the Home.", updates)
        self.assertIn("GameWatch MLB no-hitter watch: New Arm of the Home remains in after 6 hitless innings.", updates)

    def test_perfect_game_inference_detects_non_hit_baserunners(self):
        clean = [{"team": {"id": "2"}, "type": {"type": "strikeout"}, "text": "Smith struck out."}]
        walk = [{"team": {"id": "2"}, "type": {"type": "play-result"}, "text": "Smith walked."}]
        self.assertFalse(_mlb_team_has_baserunner(clean, "2"))
        self.assertTrue(_mlb_team_has_baserunner(walk, "2"))

    def test_football_reports_score_without_duplicate_play_message(self):
        previous = {**game("NFL"), "home_team_id": "1", "away_team_id": "2", "last_play_id": "10"}
        current = {
            **game("NFL", home=7), "home_team_id": "1", "away_team_id": "2",
            "last_play_id": "11", "last_play_text": "Smith 25 yard touchdown run", "last_play_yards": 25,
            "scoring_plays": [{"team_id": "1", "points": 6, "home_score": 7, "away_score": 0, "text": "Smith 25 yard touchdown run"}],
        }
        updates = football_updates(previous, current)
        self.assertEqual(1, len(updates))
        self.assertIn("touchdown", updates[0])

    def test_football_score_never_uses_stale_non_scoring_last_play(self):
        previous = {**game("NFL", home=16, away=6), "home": "Broncos", "away": "Vikings", "home_team_id": "7", "away_team_id": "16", "last_play_id": "10"}
        current = {
            **game("NFL", home=19, away=6), "home": "Broncos", "away": "Vikings",
            "home_team_id": "7", "away_team_id": "16", "last_play_id": "11",
            "last_play_text": "S. Ehlinger pass incomplete short middle", "scoring_plays": [],
        }
        self.assertEqual(
            ["GameWatch NFL: Broncos 19, Vikings 6. Broncos field goal."],
            football_updates(previous, current),
        )
        self.assertTrue(football_score_play_pending(previous, current))

    def test_football_extra_point_uses_exact_scoring_kick(self):
        previous = {**game("NFL", home=19, away=6), "home_team_id": "7", "away_team_id": "16"}
        current = {
            **game("NFL", home=20, away=6), "home_team_id": "7", "away_team_id": "16",
            "last_play_text": "An unrelated play",
            "scoring_plays": [{"team_id": "7", "points": 1, "home_score": 20, "away_score": 6, "text": "Wil Lutz Kick"}],
        }
        self.assertIn("Wil Lutz Kick", football_updates(previous, current)[0])

    def test_football_reports_turnover_and_big_play(self):
        previous = {**game("NFL"), "last_play_id": "10"}
        turnover = {**game("NFL"), "last_play_id": "11", "last_play_text": "Pass intercepted by Jones", "last_play_turnover": True}
        big_play = {**game("NFL"), "last_play_id": "12", "last_play_text": "Smith run for 32 yards", "last_play_yards": 32}
        self.assertIn("Turnover", football_updates(previous, turnover)[0])
        self.assertIn("Big play", football_updates(turnover, big_play)[0])

    def test_football_reports_quarter_and_halftime_boundaries(self):
        first = game("NFL", period=1)
        second = game("NFL", period=2)
        third = game("NFL", period=3)
        self.assertIn("End of the 1st quarter", football_updates(first, second)[0])
        self.assertIn("Halftime", football_updates(second, third)[0])


if __name__ == "__main__":
    unittest.main()
