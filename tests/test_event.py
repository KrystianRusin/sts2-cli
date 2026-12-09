"""Tests for events."""
import pytest


class TestNeowEvent:
    def test_neow_is_first_event(self, game):
        state = game.start(seed="ne1")
        assert state["decision"] == "event_choice"
        assert "Neow" in str(state.get("event_name", ""))

    def test_neow_options(self, game):
        state = game.start(seed="ne2")
        for opt in state["options"]:
            assert "title" in opt
            assert isinstance(opt["title"], str)
            assert "is_locked" in opt

    def test_neow_option_vars(self, game):
        state = game.start(seed="ne3")
        for opt in state["options"]:
            if opt.get("vars"):
                for k, v in opt["vars"].items():
                    assert isinstance(v, (int, float))

    def test_choose_neow(self, game):
        state = game.start(seed="ne4")
        opts = [o for o in state["options"] if not o.get("is_locked")]
        state = game.act("choose_option", option_index=opts[0]["index"])
        assert state.get("decision") is not None


class TestEventDescriptions:
    def test_no_ismultiplayer_tag(self, game):
        state = game.start(seed="ed1")
        for opt in state.get("options", []):
            d = opt.get("description") or ""
            assert "IsMultiplayer" not in d


class TestEventSelectionContinuation:
    @pytest.mark.parametrize("option_index, replacement", [
        (0, "CARD.PECK"),
        (2, "CARD.TORIC_TOUGHNESS"),
    ])
    def test_wood_carvings_finishes_after_transform(self, game, option_index, replacement):
        state = game.start(seed="jester-2nd")
        game.skip_neow(state)
        game.enter_room("event", event="WOOD_CARVINGS")

        state = game.act("choose_option", option_index=option_index)
        assert state["decision"] == "card_select"
        original = state["cards"][0]["id"]
        deck_before = [c["id"] for c in state["player"]["deck"]]

        state = game.act("select_cards", indices="0")

        assert state["decision"] == "map_select"
        deck_after = [c["id"] for c in state["player"]["deck"]]
        assert len(deck_after) == len(deck_before)
        assert deck_after.count(replacement) == deck_before.count(replacement) + 1
        assert deck_after.count(original) == deck_before.count(original) - 1

    def test_luminous_choir_finishes_after_removal_and_curse(self, game):
        state = game.start(seed="jester-2nd")
        game.skip_neow(state)
        game.enter_room("event", event="LUMINOUS_CHOIR")

        state = game.act("choose_option", option_index=0)
        assert state["decision"] == "card_select"
        removed = [c["id"] for c in state["cards"][:2]]
        deck_before = [c["id"] for c in state["player"]["deck"]]

        state = game.act("select_cards", indices="0,1")

        assert state["decision"] == "map_select"
        expected = deck_before.copy()
        for card_id in removed:
            expected.remove(card_id)
        expected.append("CARD.SPORE_MIND")
        assert sorted(c["id"] for c in state["player"]["deck"]) == sorted(expected)

    def test_slippery_bridge_keeps_legitimate_follow_up_choices(self, game):
        state = game.start(seed="bridge-continuation")
        game.skip_neow(state)
        state = game.enter_room("event", event="SLIPPERY_BRIDGE")
        hp_before = state["player"]["hp"]
        deck_before = state["player"]["deck_size"]

        for hp_loss in (3, 4):
            state = game.act("choose_option", option_index=1)
            hp_before -= hp_loss
            assert state["decision"] == "event_choice"
            assert len(state["options"]) == 2
            assert state["player"]["hp"] == hp_before
            assert state["player"]["deck_size"] == deck_before

        state = game.act("choose_option", option_index=0)
        assert state["decision"] == "map_select"
        assert state["player"]["deck_size"] == deck_before - 1

    @pytest.mark.parametrize("action, cards_added", [
        ("select_card_reward", 2),
        ("skip_card_reward", 0),
    ])
    def test_event_waits_through_consecutive_card_rewards(self, game, action, cards_added):
        state = game.start(seed="jester-2nd")
        deck_before = state["player"]["deck_size"]
        option = next(o for o in state["options"] if o["text_key"].endswith(".KALEIDOSCOPE"))
        state = game.act("choose_option", option_index=option["index"])

        for _ in range(2):
            assert state["decision"] == "card_reward"
            if action == "select_card_reward":
                state = game.act(action, card_index=0)
            else:
                state = game.act(action)

        assert state["decision"] == "map_select"
        assert state["player"]["deck_size"] == deck_before + cards_added

    def test_event_finishes_after_bundle_selection(self, game):
        state = game.start(seed="run_5")
        deck_before = state["player"]["deck_size"]
        option = next(o for o in state["options"] if o["text_key"].endswith(".SCROLL_BOXES"))
        state = game.act("choose_option", option_index=option["index"])
        assert state["decision"] == "bundle_select"
        chosen_names = [c["name"] for c in state["bundles"][0]["cards"]]
        deck_before_names = [c["name"] for c in state["player"]["deck"]]

        state = game.act("select_bundle", bundle_index=0)

        assert state["decision"] == "map_select"
        assert state["player"]["deck_size"] == deck_before + len(chosen_names)
        assert sorted(c["name"] for c in state["player"]["deck"]) == sorted(deck_before_names + chosen_names)

    def test_second_event_choice_preserves_pending_selection(self, game):
        state = game.start(seed="jester-2nd")
        game.skip_neow(state)
        game.enter_room("event", event="WOOD_CARVINGS")
        state = game.act("choose_option", option_index=0)
        assert state["decision"] == "card_select"
        cards_before = state["cards"]

        state = game.act("choose_option", option_index=2)
        assert state["decision"] == "card_select"
        assert state["cards"] == cards_before

        state = game.act("select_cards", indices="0")
        assert state["decision"] == "map_select"
        ids = [c["id"] for c in state["player"]["deck"]]
        assert ids.count("CARD.PECK") == 1
        assert "CARD.TORIC_TOUGHNESS" not in ids


class TestCrystalSphere:
    """The minigame has no screen headless: the host plays it (random hidden cells,
    like the game's AutoSlay handler) and grants what was revealed."""

    @pytest.mark.parametrize("option_index", [0, 1])
    def test_minigame_plays_through_to_the_map(self, game, option_index):
        state = game.start(seed="crystal-1")
        game.skip_neow(state)
        state = game.enter_room("event", event="CRYSTAL_SPHERE")
        assert state["decision"] == "event_choice"
        deck_before = [c["id"] for c in state["player"]["deck"]]

        state = game.act("choose_option", option_index=option_index)
        for _ in range(5):  # revealed card rewards come as card_reward screens
            if state["decision"] != "card_reward":
                break
            state = game.act("skip_card_reward")

        assert state["decision"] == "map_select"
        if option_index == 1:  # Payment Plan adds a Debt curse
            deck_after = [c["id"] for c in state["player"]["deck"]]
            assert deck_after.count("CARD.DEBT") == deck_before.count("CARD.DEBT") + 1


def _deck(state):
    return [c["id"] for c in state["player"]["deck"]]


class TestEventsWithoutScreen:
    """Event code that shakes the screen, plays a sound or redraws the event's portrait
    without checking the screen exists: headless, the event must still play through."""

    @pytest.mark.parametrize("option_index, basic, combined", [
        (0, "CARD.STRIKE_IRONCLAD", "CARD.ULTIMATE_STRIKE"),
        (1, "CARD.DEFEND_IRONCLAD", "CARD.ULTIMATE_DEFEND"),
    ])
    def test_amalgamator_combines_two_basics(self, game, option_index, basic, combined):
        state = game.start(seed="f3-1")
        game.skip_neow(state)
        game.enter_room("event", event="AMALGAMATOR")
        state = game.act("choose_option", option_index=option_index)
        assert state["decision"] == "card_select"
        deck_before = _deck(state)

        state = game.act("select_cards", indices="0,1")

        assert state["decision"] == "map_select"
        deck_after = _deck(state)
        assert deck_after.count(basic) == deck_before.count(basic) - 2
        assert deck_after.count(combined) == deck_before.count(combined) + 1
        assert len(deck_after) == len(deck_before) - 1

    def test_punch_off_nab_gives_injury_and_relic(self, game):
        state = game.start(seed="f3-1")
        game.skip_neow(state)
        state = game.enter_room("event", event="PUNCH_OFF")
        deck_before, relics_before = _deck(state), len(state["player"]["relics"])

        state = game.act("choose_option", option_index=0)

        assert state["decision"] == "map_select"
        assert _deck(state).count("CARD.INJURY") == deck_before.count("CARD.INJURY") + 1
        assert len(state["player"]["relics"]) == relics_before + 1

    def test_dense_vegetation_rest_leads_to_the_fight(self, game):
        state = game.start(seed="f3-1")
        game.skip_neow(state)
        game.enter_room("event", event="DENSE_VEGETATION")

        state = game.act("choose_option", option_index=1)

        assert state["decision"] == "event_choice"
        assert [o["text_key"] for o in state["options"]] == ["DENSE_VEGETATION.pages.REST.options.FIGHT"]

    def test_jungle_maze_join_forces_gives_gold(self, game):
        state = game.start(seed="f3-1")
        game.skip_neow(state)
        state = game.enter_room("event", event="JUNGLE_MAZE_ADVENTURE")
        gold_before = state["player"]["gold"]

        state = game.act("choose_option", option_index=1)

        assert state["decision"] == "map_select"
        assert state["player"]["gold"] > gold_before

    # Accept picks one of three cases at random; these seeds reach each of them.
    @pytest.mark.parametrize("seed, case", [
        ("f3-2", "MERCHANT"), ("f3-1", "NOBLE"), ("f3-3", "NONDESCRIPT"),
    ])
    @pytest.mark.parametrize("verdict", [0, 1])
    def test_trial_verdicts_play_through(self, game, seed, case, verdict):
        state = game.start(seed=seed)
        game.skip_neow(state)
        game.enter_room("event", event="TRIAL")

        state = game.act("choose_option", option_index=0)
        assert state["decision"] == "event_choice"
        assert all(o["text_key"].startswith(f"TRIAL.pages.{case}.") for o in state["options"])
        deck_before = len(_deck(state))

        state = game.act("choose_option", option_index=verdict)
        for _ in range(3):  # upgrades/transforms pick cards; Nondescript Guilty offers card rewards
            if state["decision"] == "card_select":
                state = game.act("select_cards", indices="0,1")
            elif state["decision"] == "card_reward":
                state = game.act("skip_card_reward")

        assert state["decision"] == "map_select"
        guilty_noble = case == "NOBLE" and verdict == 0  # the only verdict without a curse
        assert len(_deck(state)) == deck_before + (0 if guilty_noble else 1)

    def test_trial_double_down_ends_the_run(self, game):
        state = game.start(seed="f3-1")
        game.skip_neow(state)
        game.enter_room("event", event="TRIAL")
        state = game.act("choose_option", option_index=1)
        assert [o["text_key"] for o in state["options"]][1] == "TRIAL.pages.REJECT.options.DOUBLE_DOWN"

        state = game.act("choose_option", option_index=1)

        assert state["decision"] == "game_over"
