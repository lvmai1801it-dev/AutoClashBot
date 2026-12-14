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

    def test_counts_only_after_home_and_starts_next_in_same_feature(self):
        self.enter()
        for _ in range(2):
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
        with self.assertRaisesRegex(RuntimeError,"HWND"):
            self.on("IN_BATTLE",hwnd=2)
        self.assertEqual(self.input.click.call_count,3)

    def test_unknown_and_missing_deployment_cluster_do_not_click(self):
        self.on("UNKNOWN")
        self.input.click.assert_not_called()
        self.enter()
        self.v.deck.return_value=[(0,"troops","dragon")]
        self.v.drop_points.side_effect=RuntimeError("Không xác minh kho")
        with self.assertRaisesRegex(RuntimeError,"Không xác minh kho"):
            self.on("OPPONENT_FOUND")
        self.assertEqual(self.input.click.call_count,3)

    def test_reward_click_once_does_not_reset_troops(self):
        self.enter()
        self.a.reward_currency=True
        self.a.drops=5
        self.v.popup="reward";self.v.reward_target.return_value=(200,469)
        self.v.reward_progress.return_value=120
        self.on("POPUP");self.on("POPUP",advance=10);self.on("IN_BATTLE");self.on("POPUP")
        self.assertEqual(self.input.click.call_count,4)
        self.assertEqual(self.a.drops,5)
        self.on("IN_BATTLE");self.on("IN_BATTLE")
        self.assertIsNone(self.a.reward_wait)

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


    def test_reward_prefers_currency_then_uses_recognized_troop_if_full(self):
        v=Screen()
        v.gray=np.zeros((732,860),np.uint8)
        def put(name,x,y):
            t=v.templates[name]
            h,w=t.shape
            v.gray[y:y+h,x:x+w]=t
            return x+w//2,y+h//2
        wood=put("currency",120,465)
        troop=put("battle_reward_troop_frost_yeti",570,443)
        self.assertEqual(v.reward_target(),(wood[0],wood[1]-55))
        put("full",130,265)
        self.assertEqual(v.reward_target(),(troop[0],troop[1]-78))
        v.gray[430:520,550:775]=0
        self.assertIsNone(v.reward_target())

    def test_no_collector_skips_only_from_fresh_scout_and_counts_budget(self):
        self.a.limit=2
        self.enter()
        self.v.deck.return_value=[(0,"troops","dragon")]
        self.v.drop_points.return_value=[]
        self.v.scout_stamp.return_value=np.zeros((20,50),np.uint8)
        self.on("OPPONENT_FOUND")
        self.assertEqual(self.input.click.call_count,3)
        self.on("OPPONENT_FOUND");self.on("OPPONENT_FOUND")
        self.input.click.assert_called_with(778,568,cancelled=unittest.mock.ANY)
        self.on("OPPONENT_FOUND")
        self.assertEqual(self.input.click.call_count,4)
        self.on("SEARCHING");self.on("OPPONENT_FOUND");self.on("OPPONENT_FOUND")
        with self.assertRaisesRegex(RuntimeError,"giới hạn"):
            self.on("OPPONENT_FOUND")
        self.assertEqual((self.a.started,self.a.completed,self.a.skipped),(2,0,1))

    def test_no_collector_after_countdown_never_clicks_next_or_surrender(self):
        self.enter()
        self.v.deck.return_value=[(0,"troops","dragon")]
        self.v.drop_points.return_value=[]
        self.on("OPPONENT_FOUND");self.on("IN_BATTLE")
        with self.assertRaisesRegex(RuntimeError,"màn trinh sát"):
            self.on("IN_BATTLE")
        self.assertEqual(self.input.click.call_count,3)
