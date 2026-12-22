from deadlock_advisor import community


class FakeApi:
    def hero_build_stats(self, **p):
        assert p["hero_ids"] == 1 and p["game_mode"] == "normal" and p["min_average_badge"] == 71
        return [{"hero_build_id": 1, "wins": 60, "matches": 100},    # small sample: shrunk toward 50%
                {"hero_build_id": 2, "wins": 600, "matches": 1000},
                {"hero_build_id": 3, "wins": 900, "matches": 1000}]

    def build(self, bid):
        if bid == 3:
            raise RuntimeError("gone")
        return {"name": f"b{bid}", "details": {"mod_categories": [
            {"mods": [{"ability_id": 10}, {"ability_id": 999}]}, {"mods": [{"ability_id": 10}, {"ability_id": 11}]}]}}


def test_top_builds_rank_by_shrunk_win_rate_and_skip_unreadable():
    out = community.top_builds(FakeApi(), 1, {"min_average_badge": 71}, {10, 11}, n=2)
    assert [b["id"] for b in out] == [2, 1]
    assert out[0]["items"] == [10, 11] and out[0]["wr"] == 60.0


def test_annotate_gives_the_lobby_edge():
    builds = [{"id": 1, "name": "x", "wr": 55.0, "matches": 200, "items": [10, 11, 12]}]
    rec = {"item_wr": {"10": 58.0, "11": 49.0}, "item_lift": {"10": 3.0, "11": -1.0}}
    views = {i: {"id": i, "name": str(i)} for i in (10, 11, 12)}
    b = community.annotate(builds, rec, views)[0]
    assert b["lobby_lift"] == 1.0 and b["items"][2]["wr"] is None
