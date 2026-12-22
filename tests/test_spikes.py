from deadlock_advisor import spikes


def test_bonus_follows_the_wiki_table():
    assert spikes.bonus_at("weapon", 799) == 0
    assert spikes.bonus_at("weapon", 800) == 9
    assert spikes.bonus_at("weapon", 4799) == 18
    assert spikes.bonus_at("weapon", 4800) == 46     # the 4.8k spike
    assert spikes.bonus_at("spirit", 4800) == 38
    assert spikes.bonus_at("vitality", 99999) == 66


def test_next_step_and_summary_ignore_components_and_sold_items():
    items = [
        {"slot": "weapon", "cost": 3200},
        {"slot": "weapon", "cost": 800, "upgrades_to": "Big"},        # absorbed by its upgrade
        {"slot": "weapon", "cost": 800, "sell_after_lane": True},     # sold after the lane
        {"slot": "spirit", "cost": 1600},
    ]
    s = spikes.summarize(items)
    assert s["weapon"]["invested"] == 3200 and s["weapon"]["bonus"] == 18
    assert s["weapon"]["next"] == {"at": 4800, "missing": 1600, "bonus": 46}
    assert s["spirit"]["bonus"] == 11 and s["vitality"]["invested"] == 0
    assert spikes.next_step("weapon", 28800) is None
