import importlib.util
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

if not all(importlib.util.find_spec(m) for m in ("cv2","numpy")):
    raise unittest.SkipTest("Cài requirements-m5.txt để chạy bài M5.")
import numpy as np
from features.attack import Attack
from vision.screen import Screen, MARKS

class AttackTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0.
        self.i = 0
        self.v = Mock()
        self.v.return_button = (430,592)
        self.v.select_position.return_value = (437,670)
        self.v.remaining_cards.return_value = []
        self.input = Mock()
        self.a = Attack(self.v,self.input,clock=lambda:self.clock)
        self.time = patch('features.attack.perf_counter_ns',return_value=0)
        self.time.start()
        self.addCleanup(self.time.stop)

    def on(self,state, hwnd=1, advance=.2, cancelled=lambda:False, frame_id=None):
        self.clock += advance
        self.i += 1
        self.v.read.return_value=state
        return self.a.step(SimpleNamespace(id=self.i if frame_id is None else frame_id,
                                           started_ns=1,hwnd=hwnd),cancelled)

    def enter(self):
        self.on("HOME")
        self.on("ATTACK_MENU");self.on("ATTACK_MENU")
        self.on("ARMY_CONFIRM");self.on("ARMY_CONFIRM")
        self.on("SEARCHING")

    def test_never_repeats_unverified_click(self):
        self.on("HOME")
        self.on("HOME",frame_id=1,advance=10)
        self.input.click.assert_called_once()
        with self.assertRaisesRegex(RuntimeError,"không gửi lại"):
            self.on("UNKNOWN")
        self.input.click.assert_called_once()

    def test_menu_retries_once_only_after_stable_home(self):
        self.on("HOME")
        self.on("UNKNOWN",advance=5.5)
        self.input.click.assert_called_once()
        self.on("HOME",advance=0.2)
        self.input.click.assert_called_once()
        self.on("HOME",advance=.6)
        self.on("HOME")
        self.assertEqual(self.input.click.call_count,2)
        with self.assertRaises(RuntimeError):
            self.on("HOME",advance=5.5)
        self.v.save_reward_stall.assert_called_once_with("battle-menu")
        self.assertEqual(self.a.started,0)
        self.assertEqual(self.input.click.call_count,2)

    def test_one_retry_on_another_point_after_unchanged_counts(self):
        self.a.active=True
        self.a.points=[(160,220),(190,260)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.known.return_value=self.v.selected.return_value=True
        self.v.troop_count.return_value=9
        self.on("IN_BATTLE")
        self.on("IN_BATTLE")
        self.on("IN_BATTLE",advance=3)
        self.on("IN_BATTLE")
        self.assertEqual([call.args for call in self.input.click.call_args_list],[(160,220),(190,260)])
        self.on("IN_BATTLE")
        self.on("IN_BATTLE",advance=3)
        self.assertEqual(self.input.click.call_count,2)
        self.assertIn(("troops","dragon"),self.a.unresolved_cards)

    def test_counts_only_after_home_and_starts_next_in_same_feature(self):
        self.enter()
        for _ in range(2):
            self.a.deck=[(0,"troops","dragon")]
            self.a.card=self.a.verified_troops=1
            self.a.army_scanned=True
            self.on("BATTLE_RESULT")
            self.assertTrue(self.a.results)
            old=self.a.completed
            self.on("HOME")
            self.assertEqual(self.a.completed,old)
            self.on("HOME")
            self.assertEqual(self.a.completed,old+1)
            self.assertEqual(self.a.drops,0)
            self.on("ATTACK_MENU");self.on("ATTACK_MENU")
            self.on("ARMY_CONFIRM");self.on("ARMY_CONFIRM")
            self.on("SEARCHING")
        self.assertEqual((self.a.started,self.a.completed),(3,2))

    def test_limit_does_not_reopen_menu(self):
        self.a.limit=1;self.enter()
        self.on("BATTLE_RESULT")
        self.on("HOME")
        self.assertTrue(self.on("HOME"))
        self.assertEqual(self.input.click.call_count,4)

    def test_cancel_does_not_send_and_recaptures_after_resume(self):
        self.on("HOME",cancelled=lambda:True)
        self.input.click.assert_not_called()
        self.enter()
        self.a.points=[(180,220)]; self.a.drops=3
        self.a.fresh()
        self.assertIsNone(self.a.points)
        self.assertEqual(self.a.drops,3)
        self.on("UNKNOWN", hwnd=2)
        self.assertEqual(self.a.hwnd, 2)
        self.assertEqual(self.input.click.call_count,3)
        self.a.deck = [(0,"troops","dragon")]
        self.a.card = self.a.verified_troops = 1
        self.a.army_scanned = True
        self.on("BATTLE_RESULT", hwnd=2)
        self.on("HOME", hwnd=2)
        self.on("HOME", hwnd=2)
        self.assertEqual(self.a.completed, 1)

    def test_unknown_and_missing_deployment_cluster_do_not_click(self):
        self.on("UNKNOWN")
        self.input.click.assert_not_called()
        self.enter()
        self.v.deck.return_value=[(0,"troops","dragon")]
        self.v.drop_points.side_effect=RuntimeError("Không xác minh kho")
        with self.assertRaisesRegex(RuntimeError,"Không xác minh kho"):
            self.on("OPPONENT_FOUND")
        self.assertEqual(self.input.click.call_count,3)

    def test_rage_attempt_is_not_verified_until_quantity_decrements(self):
        self.enter()
        self.a.points = [(200,250)]
        self.a.deck = [(4,"spells","rage")]
        self.v.rage_points = [(350,300),(450,300),(510,300)]
        self.v.selected.return_value = self.v.known.return_value = True
        self.v.troop_count.return_value = 3
        self.on("IN_BATTLE")
        self.assertEqual(len(self.a.rage_attempted),1)
        self.assertEqual(self.a.rage_used,[])
        self.v.troop_count.return_value = 2
        self.on("IN_BATTLE")
        self.assertEqual(self.a.rage_used,self.a.rage_attempted)
        self.on("IN_BATTLE")
        self.assertEqual(len(set(self.a.rage_attempted)),2)
        self.assertEqual(len(self.a.rage_used),1)

    def test_spells_use_inner_points_and_verify_count_decrement(self):
        self.enter()
        self.a.points = [(200,250)]
        self.a.deck = [(4,"spells","rage"), (5,"spells","freeze")]
        self.v.spell_points = [(400,350)]
        self.v.rage_points = [(350,300)]
        self.v.troop_count.return_value = 4
        self.v.known.return_value = True
        self.v.selected.return_value = True
        self.on("IN_BATTLE")
        self.input.click.assert_called_with(350,300,cancelled=unittest.mock.ANY)
        self.assertEqual(self.a.card,0)
        self.v.troop_count.return_value = 3
        self.on("IN_BATTLE")
        self.assertIsNone(self.a.pending)
        self.v.troop_count.return_value = 0
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,1)

    def test_zoom_precedes_onnx_and_waits_for_fresh_scout(self):
        self.a.zoom_out = Mock()
        import numpy as np
        self.v.camera_stamp.return_value = np.zeros((5,5),dtype=np.uint8)
        self.enter()
        self.v.drop_points.return_value = [(230,260)]
        self.on("OPPONENT_FOUND")
        self.a.zoom_out.assert_called_once()
        self.v.drop_points.assert_not_called()
        self.on("OPPONENT_FOUND",advance=.1)
        self.v.drop_points.assert_not_called()
        self.on("OPPONENT_FOUND",advance=.3)
        self.v.drop_points.assert_not_called()
        self.on("OPPONENT_FOUND")
        self.v.drop_points.assert_called_once()
        self.a.zoom_out.assert_called_once()

    def test_reward_click_once_does_not_reset_troops(self):
        self.enter()
        self.a.reward_currency=True
        self.a.drops=5
        self.v.popup="reward";self.v.reward_target.return_value=((200,469),None)
        self.on("POPUP");self.on("POPUP",advance=1.7);self.on("POPUP");self.on("POPUP",advance=10);self.on("IN_BATTLE");self.on("POPUP")
        self.assertEqual(self.input.click.call_count,4)
        self.assertEqual(self.a.drops,5)
        self.on("IN_BATTLE");self.on("IN_BATTLE")
        self.assertIsNone(self.a.reward_wait)

    def test_reward_waits_for_animation_and_stable_target(self):
        self.a.active=self.a.reward_currency=True
        self.v.popup="reward"
        self.v.reward_target.side_effect=[((665,358),"event_yeti"),
                                          ((665,346),"event_yeti"),
                                          ((665,346),"event_yeti")]
        self.on("POPUP");self.on("POPUP",advance=1.2)
        self.v.reward_target.assert_not_called()
        self.on("POPUP",advance=.5);self.on("POPUP")
        self.input.click.assert_not_called()
        self.on("POPUP")
        self.input.click.assert_called_once_with(665,346,cancelled=unittest.mock.ANY)
        self.assertEqual(self.a.reward_troop,"event_yeti")

    def test_granted_event_troop_rescans_shifted_slot_and_deploys(self):
        self.a.active=self.a.reward_currency=True
        self.a.deck=[(0,"troops","dragon"),(3,"heroes","warden_live")]
        self.a.card=2
        self.a.drops=9
        self.a.points=[(160,220)]
        self.v.popup="reward"
        self.v.reward_target.return_value=((662,348),"event_cookie")
        self.v.event_slots.side_effect=[(),(5,),(5,)]
        self.v.remaining_cards.return_value=[(5,"troops","event_cookie",2)]
        self.v.troop_count.return_value=2
        self.v.known.return_value=True
        self.v.selected.return_value=False
        self.on("POPUP");self.on("POPUP",advance=1.7);self.on("POPUP")
        self.on("IN_BATTLE");self.on("IN_BATTLE")
        self.on("IN_BATTLE");self.on("IN_BATTLE")
        self.input.click.assert_called_once()
        self.on("IN_BATTLE")
        self.on("IN_BATTLE");self.on("IN_BATTLE")
        self.assertEqual(self.a.deck,[(5,"troops","event_cookie")])
        self.on("IN_BATTLE")
        self.input.click.assert_called_with(437,670,cancelled=unittest.mock.ANY)
        self.v.selected.return_value=True
        self.on("IN_BATTLE")
        self.on("IN_BATTLE")
        self.input.click.assert_called_with(160,220,cancelled=unittest.mock.ANY)
        self.assertEqual(self.a.drops,10)

    def test_confirmed_reward_missing_from_final_scan_is_not_a_pass(self):
        self.a.active = True
        self.a.deck = []
        self.a.points = [(160,220)]
        self.a.verified_troops = 1
        self.a.event_reward = ("event_ice_wizard", self.clock + 2.5, (0,))
        self.v.event_slots.return_value = (0,)
        self.v.remaining_cards.return_value = []
        self.on("IN_BATTLE")
        self.on("IN_BATTLE")
        self.on("IN_BATTLE")
        self.assertTrue(self.a.army_scanned)
        self.assertIn(("troops","event_ice_wizard"),self.a.unresolved_cards)
        self.on("BATTLE_RESULT")
        self.on("HOME")
        self.on("HOME")
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_final_scan_uses_new_slot_and_does_not_repeat_sent_drop(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","event_ramrider")]
        self.a.card=1
        self.a.unresolved_cards.add(("troops","event_ramrider"))
        self.v.remaining_cards.return_value=[(1,"troops","event_ramrider",6)]
        self.v.troop_count.return_value=6
        self.v.known.return_value=True
        self.v.selected.return_value=False
        self.on("IN_BATTLE")
        self.input.click.assert_not_called()
        self.on("IN_BATTLE")
        self.assertEqual(self.a.deck,[(1,"troops","event_ramrider")])
        self.on("IN_BATTLE")
        self.v.select_position.assert_called_once_with(1,"troops","event_ramrider")

    def test_unconfirmed_event_troop_does_not_click(self):
        self.a.active=True;self.a.deck=[];self.a.points=[(160,220)]
        self.a.event_reward=("event_cookie",2.5,())
        self.v.event_slots.return_value=(4,5)
        self.on("IN_BATTLE");self.on("IN_BATTLE",advance=3)
        self.assertIsNone(self.a.event_reward)
        self.assertTrue(self.a.degraded)
        self.assertEqual(self.a.deck,[])
        self.input.click.assert_not_called()

    def test_timed_unknown_reward_waits_without_click_and_returns_partial(self):
        self.a.limit=1
        self.a.reward_currency=True
        self.enter()
        self.a.deck=[(0,"troops","dragon")]
        self.a.card=self.a.verified_troops=1
        self.v.popup="reward"
        self.v.reward_target.return_value=None
        self.input.click.reset_mock()
        self.on("POPUP")
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.on("POPUP",advance=9)
        self.on("POPUP",advance=9)
        self.input.click.assert_not_called()
        self.v.save_reward_stall.assert_called_once()
        self.on("BATTLE_RESULT");self.on("HOME")
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_result_with_unverified_drop_returns_home_but_is_partial(self):
        self.a.limit=1
        self.enter()
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.selected.return_value=self.v.known.return_value=True
        self.v.troop_count.return_value=1
        self.on("IN_BATTLE")
        self.assertIsNotNone(self.a.pending)
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.on("BATTLE_RESULT")
            self.on("HOME")
            self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(0,1))
        self.input.click.assert_called_with(430,592,cancelled=unittest.mock.ANY)

    def test_result_before_event_grant_verification_is_partial(self):
        self.a.limit=1
        self.enter()
        self.a.deck=[(0,"troops","dragon")]
        self.a.card=1
        self.a.event_reward=("event_cookie",self.clock+2.5,())
        self.on("BATTLE_RESULT")
        self.on("HOME")
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_end_reward_does_not_expect_a_deployable_troop(self):
        self.a.limit=1
        self.a.reward_currency=True
        self.enter()
        self.a.deck=[(0,"troops","dragon")]
        self.a.card=1
        self.a.verified_troops=1
        self.v.popup="reward_end"
        self.v.reward_target.return_value=((665,346),"event_yeti")
        self.on("POPUP");self.on("POPUP",advance=1.7);self.on("POPUP")
        self.input.click.assert_called_with(665,346,cancelled=unittest.mock.ANY)
        self.a.army_scanned=True
        for _ in range(3):
            self.on("BATTLE_RESULT")
        self.on("HOME")
        self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(1,0))

    def test_deploy_requires_exact_ocr_decrement(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.known.return_value=self.v.selected.return_value=True
        self.v.troop_count.return_value=5
        self.on("IN_BATTLE")
        self.input.click.assert_called_once_with(160,220,cancelled=unittest.mock.ANY)
        for value in (None,5,3):
            self.v.troop_count.return_value=value
            self.on("IN_BATTLE")
            self.assertIsNotNone(self.a.pending)
        self.v.troop_count.return_value=4
        self.on("IN_BATTLE")
        self.assertIsNone(self.a.pending)
        self.input.click.assert_called_once()

    def test_unknown_after_delivered_drop_waits_for_fresh_verification(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.known.return_value=self.v.selected.return_value=True
        self.v.troop_count.return_value=9
        self.on("OPPONENT_FOUND")
        pending=self.a.pending
        self.on("UNKNOWN",advance=3.5)
        self.assertIs(self.a.pending,pending)
        self.v.troop_count.return_value=8
        self.on("IN_BATTLE")
        self.assertIsNone(self.a.pending)
        self.assertEqual(self.a.verified_troops,1)
        self.input.click.assert_called_once()

    def test_persistent_unknown_after_drop_saves_frame_and_does_not_retry(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.known.return_value=self.v.selected.return_value=True
        self.v.troop_count.return_value=9
        self.on("OPPONENT_FOUND")
        pending = self.a.pending
        self.on("UNKNOWN", advance=9.1)
        self.on("UNKNOWN", advance=15)
        self.assertIs(self.a.pending, pending)
        self.assertIsNone(pending.can_retry)
        self.input.click.assert_called_once()
        with self.assertRaisesRegex(RuntimeError,"Battle recovery deadline"):
            self.on("UNKNOWN", advance=225)
        self.v.save_reward_stall.assert_called_once_with("unknown-battle")
        self.input.click.assert_called_once()

    def test_recovery_home_without_result_is_partial_then_next(self):
        self.enter()
        self.a.engaged_at = self.clock
        self.on("UNKNOWN", advance=12)
        self.on("UNKNOWN", advance=12)
        self.on("HOME")
        self.assertEqual(self.a.partial, 0)
        self.assertEqual(self.input.click.call_count, 3)
        self.on("HOME", advance=.6)
        self.assertEqual((self.a.completed,self.a.partial),(0,1))
        self.assertFalse(self.a.active)
        self.assertEqual(self.input.click.call_count, 4)
        self.on("ATTACK_MENU")
        self.assertIsNone(self.a.pending)

    def test_recovery_result_releases_unverified_drop_without_retry(self):
        self.a.active = True
        self.a.points = [(160,220)]
        self.a.deck = [(0,"troops","dragon")]
        self.v.known.return_value = self.v.selected.return_value = True
        self.v.troop_count.return_value = 9
        self.on("OPPONENT_FOUND")
        self.on("UNKNOWN", advance=12)
        self.on("UNKNOWN", advance=12)
        self.on("BATTLE_RESULT")
        self.assertEqual([call.args for call in self.input.click.call_args_list],[(160,220),(430,592)])
        self.on("HOME")
        self.on("HOME")
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_verified_slot_stays_identified_when_selected_art_changes(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.v.select_position.return_value=(70,675)
        self.v.troop_count.return_value=8
        self.v.selected.return_value=False
        self.on("OPPONENT_FOUND")
        self.input.click.assert_called_once_with(70,675,cancelled=unittest.mock.ANY)
        self.v.selected.return_value=True
        self.v.known.return_value=False
        self.on("OPPONENT_FOUND")
        self.on("OPPONENT_FOUND")
        self.input.click.assert_called_with(160,220,cancelled=unittest.mock.ANY)
        self.assertFalse(self.a.degraded)

    def test_unreadable_troop_continues_and_marks_partial(self):
        self.a.limit=1
        self.enter()
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon"),(1,"troops","edragon")]
        self.input.click.reset_mock()
        self.v.troop_count.side_effect=lambda i: None if i==0 else 1
        self.v.known.return_value=self.v.selected.return_value=True
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,0)
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.on("IN_BATTLE",advance=3)
        self.input.click.assert_not_called()
        self.on("IN_BATTLE")
        self.input.click.assert_called_once_with(160,220,cancelled=unittest.mock.ANY)
        self.v.troop_count.side_effect=None
        self.v.troop_count.return_value=0
        self.on("IN_BATTLE")
        self.on("IN_BATTLE")
        self.on("BATTLE_RESULT")
        self.on("HOME")
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_ambiguous_slot_does_not_prevent_known_army(self):
        self.enter()
        self.a.points=[(160,220)]
        self.v.deck.return_value=[(0,"unknown","slot 1"),(1,"troops","dragon")]
        self.v.troop_count.return_value=1
        self.v.known.return_value=self.v.selected.return_value=True
        self.input.click.reset_mock()
        self.on("IN_BATTLE")
        with self.assertLogs("coc.ATTACK","WARNING"):
            self.on("IN_BATTLE")
        self.input.click.assert_called_once_with(160,220,cancelled=unittest.mock.ANY)
        self.v.known.assert_called_once_with(1,"troops","dragon")

    def test_home_event_dismisses_without_claiming_or_searching(self):
        self.on("HOME_EVENT_DISMISS")  # Also clear this with manual rewards enabled.
        self.on("HOME_EVENT_DISMISS")
        self.input.click.assert_called_once_with(430,535,cancelled=unittest.mock.ANY)
        self.assertEqual(self.a.started,0)
        self.on("HOME"); self.on("HOME")
        self.input.click.assert_called_with(64,675,cancelled=unittest.mock.ANY)

    def test_clear_star_bonus_before_opening_battle(self):
        self.a.reward_currency=True
        self.on("STAR_BONUS_CLAIM")
        self.on("STAR_BONUS_CLAIM")
        self.on("HOME")  # Briefly visible while the chest scene loads.
        self.input.click.assert_called_once_with(430,540,cancelled=unittest.mock.ANY)
        self.on("CHEST_WAIT_SKIP");self.on("CHEST_WAIT_SKIP",advance=40)
        self.input.click.assert_called_once()
        self.on("CHEST_OPENING");self.on("CHEST_OPENING")
        self.input.click.assert_called_with(804,560,cancelled=unittest.mock.ANY)

    def test_star_bonus_overlay_takes_priority_over_home(self):
        v=Screen()
        b=np.zeros((732,860,4),np.uint8)
        for name in ("home","build","star_bonus_title","star_bonus_claim"):
            x,y,x2,y2=MARKS[name]
            b[y:y2,x:x2,:3]=v.templates[name][:,:,None]
        frame=SimpleNamespace(width=860,height=732,stride=3440,pixels=b.tobytes())
        self.assertEqual(v.read(frame),"STAR_BONUS_CLAIM")

    def test_chest_can_interrupt_opening_battle_menu_without_spending_a_start(self):
        self.a.reward_currency=True
        self.on("HOME")
        self.on("CHEST_WAIT_SKIP",advance=6)
        self.assertIsNone(self.a.pending)
        self.assertEqual(self.a.started,0)
        self.on("CHEST_OPENING")
        self.input.click.assert_called_with(804,560,cancelled=unittest.mock.ANY)

    def test_clear_chest_before_opening_battle(self):
        self.a.reward_currency=True
        self.on("CHEST_OPENING")
        self.on("CHEST_OPENING", frame_id=1)
        self.on("CHEST_OPENING")
        self.input.click.assert_called_once_with(804,560,cancelled=unittest.mock.ANY)
        self.on("CHEST_SKIP_CONFIRM")
        self.on("CHEST_SKIP_CONFIRM")
        self.on("CHEST_SKIP_CONFIRM")
        self.assertEqual(self.input.click.call_count,2)
        self.input.click.assert_called_with(534,443,cancelled=unittest.mock.ANY)
        self.on("HOME");self.on("HOME")
        self.input.click.assert_called_with(64,675,cancelled=unittest.mock.ANY)
        self.assertEqual(self.a.started,0)

    def test_return_home_can_wait_for_chest_before_finishing_last_battle(self):
        self.a.limit=1
        self.a.reward_currency=True
        self.enter()
        self.a.deck=[(0,"troops","dragon")]
        self.a.card=self.a.verified_troops=1
        self.a.army_scanned=True
        self.on("BATTLE_RESULT")
        self.on("CHEST_OPENING");self.on("CHEST_OPENING")
        self.on("CHEST_SKIP_CONFIRM");self.on("CHEST_SKIP_CONFIRM")
        self.assertEqual(self.a.completed,0)
        self.on("HOME")
        self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.started,self.a.completed), (1,1))
        self.assertEqual(self.input.click.call_count,6)

    def test_wait_for_skip_times_out_without_clicking(self):
        self.a.reward_currency=True
        self.on("CHEST_WAIT_SKIP")
        with self.assertRaises(RuntimeError):
            self.on("CHEST_WAIT_SKIP",advance=76)
        self.input.click.assert_not_called()
        self.v.save_reward_stall.assert_called_once_with()

    def test_chest_timeout_saves_frame_and_does_not_repeat(self):
        self.a.reward_currency=True
        self.on("CHEST_SKIP_CONFIRM")
        with self.assertRaises(RuntimeError):
            self.on("CHEST_SKIP_CONFIRM", advance=13)
        self.input.click.assert_called_once()
        self.v.save_reward_stall.assert_called_once_with()

    def test_chest_clear_respects_manual_rewards_and_active_battle(self):
        self.on("CHEST_OPENING")
        self.on("CHEST_SKIP_CONFIRM")
        self.input.click.assert_not_called()
        self.a.reward_currency=True
        self.enter()
        with self.assertRaises(RuntimeError):
            self.on("CHEST_SKIP_CONFIRM")
        self.assertEqual(self.input.click.call_count,3)

    def test_chest_confirmation_requires_title_and_yes_and_takes_priority(self):
        v=Screen()
        b=np.zeros((732,860,4),np.uint8)
        def put(name):
            x,y,x2,y2=MARKS[name]
            b[y:y2,x:x2,:3]=v.templates[name][:,:,None]
        def read():
            return v.read(SimpleNamespace(width=860,height=732,stride=3440,pixels=b.tobytes()))
        put("chest_yes")
        self.assertEqual(read(),"UNKNOWN")
        put("chest_skip")
        self.assertEqual(read(),"UNKNOWN")
        put("chest_taps")
        self.assertEqual(read(),"CHEST_OPENING")
        put("chest_title")
        self.assertEqual(read(),"CHEST_SKIP_CONFIRM")

    def test_battle_variant_requires_timer_and_damage_anchors(self):
        v=Screen()
        b=np.zeros((732,860,4),np.uint8)
        for name,expected in (("battle_timer_compact","UNKNOWN"),("battle_damage","IN_BATTLE")):
            x,y,x2,y2=MARKS[name]
            b[y:y2,x:x2,:3]=v.templates[name][:,:,None]
            frame=SimpleNamespace(width=860,height=732,stride=3440,pixels=b.tobytes())
            self.assertEqual(v.read(frame),expected)

    def test_troop_ocr_distinguishes_zero_from_unreadable(self):
        v=Screen()
        v.ocr_text=Mock(return_value="")
        v.selected=Mock(return_value=False)
        v.remaining=Mock(return_value=False)
        self.assertIsNone(v.troop_count(0))
        v.ocr_text.return_value="0"
        self.assertEqual(v.troop_count(0),0)
        v.remaining.return_value=True
        v.ocr_text.side_effect=["7","1",""]
        self.assertIsNone(v.troop_count(0))
        v.ocr_text.side_effect=["72","72"]
        self.assertEqual(v.troop_count(0),72)

    def test_recognizes_two_home_anchors_but_not_one(self):
        v=Screen()
        b=np.zeros((732,860,4), np.uint8)
        for name in ("home","build"):
            x,y,x2,y2=MARKS[name]
            b[y:y2,x:x2,:3]=v.templates[name][:,:,None]
            self.assertEqual(v.read(SimpleNamespace(width=860,height=732,stride=3440,pixels=b.tobytes())),
                             "HOME" if name=="build" else "UNKNOWN")

    def test_catalog_names_do_not_pin_troops_to_fixed_slots(self):
        v=Screen();v.gray=np.zeros((732,860),np.uint8);v.bgr=np.zeros((732,860,3),np.uint8)
        for name,role,x in [("barbarian_king","heroes",64),("dragon","troops",143)]:
            t=v.catalog[role,name];h,w=t.shape
            v.gray[663:663+h,x-w//2:x-w//2+w]=t
        self.assertEqual(v.deck(),[(1,"troops","dragon"),(0,"heroes","barbarian_king")])


    def test_reward_prefers_recognized_troop_then_available_currency(self):
        v=Screen()
        v.gray=np.zeros((732,860),np.uint8)
        def put(name,x,y):
            t=v.templates[name]
            h,w=t.shape
            v.gray[y:y+h,x:x+w]=t
            return x+w//2,y+h//2
        wood=put("currency",120,465)
        troop=put("battle_reward_troop_frost_yeti",570,443)
        self.assertEqual(v.reward_target(),((troop[0],troop[1]-100),"event_yeti"))
        v.gray[430:520,550:775]=0
        self.assertEqual(v.reward_target(),((wood[0],wood[1]-55),None))
        put("full",130,265)
        self.assertIsNone(v.reward_target())

    def test_reward_skips_troop_without_a_deployment_portrait(self):
        v=Screen()
        v.gray=np.zeros((732,860),np.uint8)
        for name,x,y in (("currency_compact",146,445),("full",122,272),
                         ("battle_reward_troop_ramrider",580,435)):
            t=v.templates[name];h,w=t.shape
            v.gray[y:y+h,x:x+w]=t
        self.assertEqual(v.reward_target()[1],"event_ramrider")
        del v.catalog["troops","event_ramrider"]
        self.assertIsNone(v.reward_target())

    def test_full_compact_event_currency_falls_back_to_cookie(self):
        v=Screen()
        v.gray=np.zeros((732,860),np.uint8)
        for name,x,y in (("currency_compact",146,445),("full",122,272),("battle_reward_troop_cookie",593,433)):
            t=v.templates[name]; h,w=t.shape
            v.gray[y:y+h,x:x+w]=t
        self.assertEqual(v.reward_target(),((662,348),"event_cookie"))

    def test_clouded_scout_does_not_lock_in_partial_deck(self):
        self.a.active=True
        self.v.drop_points.return_value=[(160,220)]
        partial=[(0,"troops","dragon")]
        complete=partial+[(3,"heroes","warden_live")]
        self.v.deck.side_effect=[partial,complete,complete]
        self.v.troop_count.return_value=2
        self.v.known.return_value=True
        self.v.selected.return_value=False
        self.on("OPPONENT_FOUND")
        self.v.deck.assert_not_called()
        self.on("OPPONENT_FOUND");self.on("OPPONENT_FOUND")
        self.assertIsNone(self.a.deck)
        self.input.click.assert_not_called()
        self.on("OPPONENT_FOUND")
        self.assertEqual(self.a.deck,complete)
        self.input.click.assert_called_once_with(437,670,cancelled=unittest.mock.ANY)

    def test_warden_selection_uses_measured_portrait_position(self):
        self.a.active=True;self.a.points=[(160,220)]
        self.a.deck=[(3,"heroes","warden")]
        self.v.hero_health.return_value=False
        self.v.known.return_value=True
        self.v.selected.return_value=False
        self.on("IN_BATTLE")
        self.input.click.assert_called_once_with(437,670,cancelled=unittest.mock.ANY)
        self.v.select_position.assert_called_once_with(3,"heroes","warden")

    def test_hero_requires_health_on_two_fresh_battle_frames(self):
        self.enter()
        self.a.points = [(200,250)]
        self.a.deck = [(3,"heroes","warden")]
        self.v.known.return_value = self.v.selected.return_value = True
        self.v.hero_health.return_value = False
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,0)
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,0)
        self.v.hero_health.return_value = True
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,0)
        self.on("IN_BATTLE")
        self.assertEqual(self.a.card,1)
        self.input.click.assert_called_with(200,250,cancelled=unittest.mock.ANY)

    def test_rage_spreads_over_both_ends_before_filling_center(self):
        from vision.deployment import spread_spell_point
        points = [(x,250) for x in (200,225,250,275,300)]
        placed = []
        for _ in range(3):
            placed.append(spread_spell_point(points,placed))
        self.assertEqual(placed,[(200,250),(300,250),(250,250)])

    def test_no_collector_uses_one_safe_side(self):
        from vision.deployment import choose_side
        left=[(220,220),(235,204),(260,190),(286,172)]
        right=[(650,250),(675,270)]
        self.assertEqual(choose_side(left+right,430,360,[]),left)

    def test_no_safe_edge_rechecks_once_and_does_not_next(self):
        self.a.limit=2
        self.enter()
        self.v.drop_points.return_value=[]
        self.on("OPPONENT_FOUND"); self.on("IN_BATTLE")
        with self.assertRaisesRegex(RuntimeError,"No verified ONNX"):
            self.on("IN_BATTLE")
        self.assertEqual(self.a.started,1)
        self.assertEqual(self.v.drop_points.call_count,2)
        self.assertEqual(self.input.click.call_count,3)

    def test_completed_deck_without_verified_troop_is_partial(self):
        self.a.limit=1
        self.enter()
        self.a.deck=[(0,"troops","dragon")]
        self.a.card=1
        self.on("BATTLE_RESULT"); self.on("HOME")
        self.assertTrue(self.on("HOME"))
        self.assertEqual((self.a.completed,self.a.partial),(0,1))

    def test_verified_deployment_continues_after_sixtieth_tap(self):
        self.a.active=True
        self.a.points=[(160,220)]
        self.a.deck=[(0,"troops","dragon")]
        self.a.drops=60
        self.v.selected.return_value=self.v.known.return_value=True
        self.v.troop_count.return_value=1
        self.on("IN_BATTLE")
        self.input.click.assert_called_once_with(160,220,cancelled=unittest.mock.ANY)
        self.v.troop_count.return_value=0
        self.on("IN_BATTLE")
        self.assertEqual((self.a.card,self.a.verified_troops),(1,1))


class InactivityScreenTests(unittest.TestCase):
    def test_android_inactivity_blocks_home(self):
        import cv2
        from vision.screen import ASSETS
        screen = Screen()
        pixels = np.zeros((732, 860, 4), np.uint8)
        for key, (x,y) in (("home", (21,695)), ("build", (759,695))):
            crop = screen.templates[key]
            h,w = crop.shape
            pixels[y:y+h,x:x+w,:3] = crop[...,None]
        frame = SimpleNamespace(width=860, height=732, stride=3440, pixels=pixels)
        self.assertEqual(screen.read(frame), "HOME")
        title = cv2.imread(str(ASSETS / "popups" / "inactivity_android.png"))
        pixels[305:332,184:333,:3] = title
        self.assertEqual(screen.read(frame), "POPUP")
        self.assertEqual(screen.popup, "inactivity")

class SpellGeometryTests(unittest.TestCase):
    def test_rage_points_expand_inside_mask_when_lane_is_too_narrow(self):
        from itertools import combinations
        from math import dist
        import cv2
        from vision.deployment import inner_points, spread_spell_point
        cls = np.zeros((732,860), np.uint8)
        cls[180:510,300:535] = 1
        cls[235:260,470:530] = 2
        candidates = inner_points(cv2.erode((cls == 1).astype(np.uint8), np.ones((29,29),np.uint8)), [(568,330),(574,345),(566,365)], 445,350)
        used = []
        for _ in range(4):
            point = spread_spell_point(candidates,used)
            self.assertIsNotNone(point)
            x,y = point
            self.assertTrue(np.all(cls[y-14:y+15,x-14:x+15] == 1))
            used.append(point)
        self.assertGreaterEqual(min(dist(a,b) for a,b in combinations(used,2)),55)

    def test_rage_targets_follow_one_parallel_row_inside_the_base(self):
        import numpy as np
        from vision.deployment import rage_line, spread_spell_point

        safe = np.zeros((732, 860), dtype=np.uint8)
        safe[240:440, 230:660] = 1
        safe[:, 400:415] = 0
        for troops in ([(210, 180), (660, 180)], [(210, 180), (620, 360)], [(180, 220), (180, 430)]):
            row = rage_line(safe, troops, 440, 350)
            placed = []
            for _ in range(4):
                point = spread_spell_point(row, placed)
                self.assertIsNotNone(point)
                self.assertTrue(safe[point[1], point[0]])
                placed.append(point)
            x, y = placed[0]
            dx = troops[1][0] - troops[0][0]
            dy = troops[1][1] - troops[0][1]
            self.assertEqual(len(set(placed)), 4)
            for a, b in placed:
                self.assertLess(abs((a-x)*dy - (b-y)*dx), 2 * (dx**2 + dy**2)**.5)
        self.assertEqual(rage_line(np.zeros_like(safe), troops, 440, 350), [])

    def test_spell_points_are_inside_and_clear_of_ui(self):
        cls = np.zeros((732,860), np.uint8)
        cls[200:460,280:590] = 1
        cls[295:325,328:360] = 2
        import cv2
        from vision.deployment import inner_points
        pts = inner_points(cv2.erode((cls == 1).astype(np.uint8), np.ones((29,29),np.uint8)), [(200,250),(220,320),(200,400)], 435,330)
        self.assertGreaterEqual(len(pts),2)
        for x,y in pts:
            self.assertTrue(np.all(cls[y-14:y+15,x-14:x+15] == 1))


class SelectedDragonTests(unittest.TestCase):
    def test_selected_border_is_not_counted_as_a_digit(self):
        from pathlib import Path
        import cv2
        screen = Screen()
        screen.bgr = np.zeros((732,860,3),np.uint8)
        screen.bgr[625:732,92:172] = cv2.imread(str(
            Path(__file__).with_name("fixtures") / "dragon_selected.png"))
        self.assertTrue(screen.selected(1))
        self.assertFalse(screen.selected(0))
        self.assertEqual(screen.troop_count(1),1)
        screen.gray = cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
        self.assertTrue(screen.known(1,"troops","dragon"))

class ScoutPriceTests(unittest.TestCase):
    def test_next_with_price_and_end_button_without_timer(self):
        screen = Screen()
        b = np.zeros((732,860,4), np.uint8)
        frame = SimpleNamespace(width=860,height=732,stride=3440,pixels=b)
        for name,x,y,expected in (
            ("r4_next",760,550,"UNKNOWN"),
            ("r412_end",20,580,"OPPONENT_FOUND"),
        ):
            t = screen.templates[name]
            h,w = t.shape
            b[y:y+h,x:x+w,:3] = t[...,None]
            self.assertEqual(screen.read(frame),expected)


class EventZeroTests(unittest.TestCase):
    def test_dimmed_event_yeti_keeps_verifiable_zero(self):
        from pathlib import Path
        import cv2
        screen=Screen()
        screen.bgr=np.zeros((732,860,3),np.uint8)
        screen.bgr[627:729,:96]=cv2.imread(str(
            Path(__file__).with_name("fixtures")/"event_yeti_zero.png"))
        screen.gray=cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
        self.assertFalse(screen.remaining(0))
        self.assertEqual(screen.troop_count(0),0)
        self.assertIsNone(screen.troop_count(1))


class VictoryScreenTests(unittest.TestCase):
    def test_victory_label_lower_on_three_star_result(self):
        screen=Screen()
        pixels=np.zeros((732,860,4),np.uint8)
        frame=SimpleNamespace(width=860,height=732,stride=3440,pixels=pixels)
        for name,x,y,state in (("return",365,566,"UNKNOWN"),
                               ("r5_victory",368,222,"BATTLE_RESULT")):
            t=screen.templates[name]
            h,w=t.shape
            pixels[y:y+h,x:x+w,:3]=t[...,None]
            self.assertEqual(screen.read(frame),state)
        self.assertEqual(screen.return_button,(365+screen.templates["return"].shape[1]//2,
                                                566+screen.templates["return"].shape[0]//2))


class WardenVariantsTests(unittest.TestCase):
    def test_same_hero_variants_do_not_make_slot_ambiguous(self):
        screen=Screen()
        screen.bgr=np.zeros((732,860,3),np.uint8)
        dragon,warden,warden_live,other=object(),object(),object(),object()
        screen.catalog={("troops","dragon"):dragon,("heroes","warden"):warden,
                        ("heroes","warden_live"):warden_live,("heroes","other"):other}
        def score(i,t):
            return {(0,dragon):.95,(3,warden_live):.947,(3,warden):.934}.get((i,t),.54)
        screen._portrait=score
        screen.bgr[638:644,269:305]=(220,70,40)
        self.assertIn((3,"heroes","warden"),screen.deck())
        screen._portrait=lambda i,t: .94 if i==3 and t is other else score(i,t)
        self.assertIn((3,"unknown","slot 4"),screen.deck())


class ImgXmlCardTests(unittest.TestCase):
    def test_small_imgxml_match_on_empty_slot_does_not_create_hero(self):
        screen=Screen()
        screen.bgr=np.zeros((732,860,3),np.uint8)
        dragon,warden=object(),object()
        screen.catalog={("troops","dragon"):dragon,("heroes","warden__imgxml"):warden}
        screen._portrait=lambda i,t:{(0,dragon):.95,(4,warden):.842}.get((i,t),.3)
        self.assertEqual(screen.deck(),[(0,"troops","dragon")])
        screen.bgr[638:644,347:383]=(220,70,40)
        self.assertIn((4,"heroes","warden"),screen.deck())

class P53AttackBarReplayTests(unittest.TestCase):
    def test_compact_zero_recognizes_balloon_even_after_event_shifts_bar(self):
        from pathlib import Path
        import cv2
        screen=Screen()
        folder=Path(__file__).resolve().parents[1]/"docs/evidence/p5_3_1/battle_01"
        for file,slot,count in (("army_classified.png",2,2),("army_final_visible.png",3,0)):
            bar=cv2.imread(str(folder/file))
            self.assertIsNotNone(bar)
            screen.bgr=np.pad(bar,((629,5),(0,0),(0,0)))
            screen.gray=cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
            self.assertEqual(screen.troop_count(slot),count)
            self.assertIn((slot,"troops","balloon",count),screen.remaining_cards({}))
        self.assertEqual(screen.troop_count(2),0)  # Dragon also has the compact x0.

    def test_shifted_deployed_warden_is_not_an_unknown_remaining_card(self):
        from pathlib import Path
        import cv2
        screen=Screen()
        path=Path(__file__).resolve().parents[1]/"docs/evidence/p5_3_1/retest_zero/final_army_with_health.png"
        bar=cv2.imread(str(path))
        self.assertIsNotNone(bar)
        screen.bgr=np.pad(bar,((619,5),(0,0),(0,0)))
        screen.gray=cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
        self.assertIn((5,"unknown","slot 6",None),screen.remaining_cards({}))
        cards=screen.remaining_cards(dict.fromkeys(("warden","minion_prince")))
        self.assertIn((3,"troops","balloon",0),cards)
        self.assertTrue(all(card[3] == 0 for card in cards))

    def test_debug_images_off_bypasses_all_writers(self):
        screen = Screen()
        with patch.object(screen, "_save_crop") as save, patch.object(screen, "remaining") as remaining:
            screen.evidence(1, "army", (0, 619, 860, 727), points=[(20,630)])
            screen.save_reward_stall()
            screen.save_army_sample(0)
        save.assert_not_called()
        remaining.assert_not_called()

    def test_evidence_write_failure_is_only_warning(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        screen = Screen()
        screen.bgr = np.zeros((732,860,3),np.uint8)
        with TemporaryDirectory() as folder:
            screen.evidence_dir = Path(folder) / "existing-file"
            screen.evidence_dir.touch()
            with self.assertLogs("coc.SCREEN", level="WARNING") as logs:
                screen.evidence(1, "army_before", (0, 619, 860, 727))
        self.assertIn("Debug image unavailable", logs.output[0])

    def test_verified_portrait_survives_dead_warden_and_slot_shift(self):
        from pathlib import Path
        import cv2
        screen = Screen()
        root = Path(__file__).resolve().parents[1]/"docs/evidence/p5_3_2"
        for battle,slot,last in ((5,5,2789),(6,5,3416),(7,4,4565)):
            with self.subTest(battle=battle):
                folder = root/f"battle_{battle:02}"
                def load(name):
                    crop = cv2.imread(str(folder/name))
                    self.assertIsNotNone(crop)
                    screen.bgr = np.pad(crop, ((619,5),(0,0),(0,0)))
                    screen.gray = cv2.cvtColor(screen.bgr, cv2.COLOR_BGR2GRAY)
                load("hero_warden.png")
                portrait = screen.deployed_portrait(4)
                load(f"final_army_{last}.png")
                self.assertFalse(screen.hero_health(slot))
                self.assertIn((slot,"unknown",f"slot {slot+1}",None), screen.remaining_cards({}))
                cards = screen.remaining_cards({"warden":portrait,"minion_prince":None})
                self.assertTrue(cards)
                self.assertTrue(all(count == 0 for _,_,_,count in cards), cards)
                naive = screen.remaining_cards({"warden":portrait,"duke":portrait})
                self.assertIn((slot,"unknown",f"slot {slot+1}",None), naive)

    def test_live_battle_hud_surrender_text_can_shift_down(self):
        from pathlib import Path
        import cv2
        screen = Screen()
        folder = Path(__file__).resolve().parents[1]/"docs/evidence/p5_3_2/battle_08"
        pixels = np.zeros((732,860,4), np.uint8)
        pixels[520:730,:,:3] = cv2.imread(str(folder/"unknown_battle_hud.png"))
        pixels[:64,340:510,:3] = cv2.imread(str(folder/"unknown_battle_timer.png"))
        frame = SimpleNamespace(width=860, height=732, stride=3440, pixels=pixels)
        self.assertEqual(screen.read(frame), "IN_BATTLE")
        pixels[565:590,720:846,:3] = 0
        self.assertEqual(screen.read(frame), "UNKNOWN")

    def test_live_ice_wizard_with_pale_top_is_not_dropped_from_final_scan(self):
        from pathlib import Path
        import cv2
        screen = Screen()
        folder = Path(__file__).resolve().parents[1]/"docs/evidence/p5_4_1"
        for path,count in ((folder/"battle_03_army_final.png",17),
                           (folder/"battle_05_army_final.png",18),
                           (folder.parent/"p5_4/live/battle_03/final_army_2012.png",19)):
            with self.subTest(path=path):
                bar = cv2.imread(str(path))
                self.assertIsNotNone(bar)
                screen.bgr = np.pad(bar, ((619,5),(0,0),(0,0)))
                screen.gray = cv2.cvtColor(screen.bgr, cv2.COLOR_BGR2GRAY)
                self.assertEqual(screen.event_slots("event_ice_wizard"), (0,))
                self.assertIn((0,"troops","event_ice_wizard",count), screen.remaining_cards({}))
                self.assertEqual(screen.select_position(0,"troops","event_ice_wizard"), (64,670))

    def test_live_ram_rider_x6_is_still_available_at_final_scan(self):
        from pathlib import Path
        import cv2
        screen=Screen()
        path=Path(__file__).resolve().parents[1]/"docs/evidence/p5_3/battle_08/army_final_visible.png"
        bar=cv2.imread(str(path))
        self.assertIsNotNone(bar)
        screen.bgr=np.pad(bar,((629,5),(0,0),(0,0)))
        screen.gray=cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
        self.assertIn((1,"troops","event_ramrider",6),screen.remaining_cards({}))

    def test_bright_map_under_empty_slots_is_not_an_unknown_card(self):
        from pathlib import Path
        import cv2
        screen=Screen()
        path=Path(__file__).resolve().parents[1]/"docs/evidence/p5_2/battle_07/army_classified.png"
        bar=cv2.imread(str(path))
        self.assertIsNotNone(bar)
        screen.bgr=np.pad(bar,((629,5),(0,0),(0,0)))
        screen.gray=cv2.cvtColor(screen.bgr,cv2.COLOR_BGR2GRAY)
        self.assertTrue(screen.empty_slot(726))
        self.assertFalse(screen.empty_slot(508))
