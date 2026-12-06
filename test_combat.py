import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pygame

from combat import (
    ATTACK_COOLDOWN,
    CONTACT_MONSTER_COOLDOWN,
    MAX_HP,
    CombatSystem,
)


class FakeMonster:
    def __init__(self, rect, hp=2):
        self.rect = rect
        self.max_hp = hp
        self.hp = hp

    def take_damage(self, amount):
        self.hp = max(0, self.hp - amount)

    def reset(self):
        self.hp = self.max_hp


class CombatSystemTests(unittest.TestCase):
    def setUp(self):
        self.combat = CombatSystem()
        self.player = pygame.Rect(100, 100, 26, 26)

    def test_attack_hits_only_monsters_in_facing_range(self):
        in_range = FakeMonster(pygame.Rect(145, 105, 20, 20))
        behind = FakeMonster(pygame.Rect(65, 105, 20, 20))

        self.assertTrue(self.combat.attack(self.player, [in_range, behind]))
        self.assertEqual(in_range.hp, 1)
        self.assertEqual(behind.hp, 2)

    def test_attack_follows_last_facing_direction(self):
        targets = [
            (pygame.Vector2(0, -1), pygame.Rect(105, 55, 16, 16)),
            (pygame.Vector2(-1, 0), pygame.Rect(55, 105, 16, 16)),
            (pygame.Vector2(0, 1), pygame.Rect(105, 155, 16, 16)),
        ]

        for direction, target_rect in targets:
            with self.subTest(direction=tuple(direction)):
                combat_system = CombatSystem()
                combat_system.face_direction(direction)
                monster = FakeMonster(target_rect)

                self.assertTrue(combat_system.attack(self.player, [monster]))
                self.assertEqual(monster.hp, 1)

    def test_attack_cooldown_prevents_repeated_hits(self):
        monster = FakeMonster(pygame.Rect(145, 105, 20, 20))

        self.combat.attack(self.player, [monster])
        self.assertFalse(self.combat.attack(self.player, [monster]))
        self.assertEqual(monster.hp, 1)

        self.combat.update(ATTACK_COOLDOWN)
        self.assertTrue(self.combat.attack(self.player, [monster]))
        self.assertEqual(monster.hp, 0)

    def test_contact_damage_is_one_hp_and_has_cooldown(self):
        monster = FakeMonster(self.player.copy())

        self.assertTrue(self.combat.take_contact_damage(self.player, [monster]))
        self.assertEqual(self.combat.hp, MAX_HP - 1)
        self.assertFalse(self.combat.take_contact_damage(self.player, [monster]))

        self.combat.update(CONTACT_MONSTER_COOLDOWN)
        self.assertTrue(self.combat.take_contact_damage(self.player, [monster]))
        self.assertEqual(self.combat.hp, MAX_HP - 2)

    def test_zero_hp_enters_game_over(self):
        monster = FakeMonster(self.player.copy())

        for _ in range(MAX_HP):
            self.combat.take_contact_damage(self.player, [monster])
            self.combat.update(CONTACT_MONSTER_COOLDOWN)

        self.assertEqual(self.combat.hp, 0)
        self.assertTrue(self.combat.game_over)
        self.assertFalse(self.combat.attack(self.player, [monster]))

    def test_reset_restores_player_and_monster_combat_state(self):
        monster = FakeMonster(pygame.Rect(145, 105, 20, 20))
        self.combat.attack(self.player, [monster])
        self.combat.take_contact_damage(self.player, [FakeMonster(self.player.copy())])
        self.combat.face_direction(pygame.Vector2(0, -1))

        self.combat.reset([monster])

        self.assertEqual(self.combat.hp, MAX_HP)
        self.assertEqual(tuple(self.combat.facing), (1.0, 0.0))
        self.assertEqual(self.combat.attack_cooldown, 0.0)
        self.assertEqual(self.combat.hit_cooldown, 0.0)
        self.assertEqual(monster.hp, monster.max_hp)

    def test_heal_respects_max_hp(self):
        self.combat.hp = 1
        self.assertTrue(self.combat.heal())
        self.assertEqual(self.combat.hp, 2)
        self.assertTrue(self.combat.heal())
        self.assertEqual(self.combat.hp, MAX_HP)
        self.assertFalse(self.combat.heal())

    def test_shield_blocks_contact_damage_for_duration(self):
        monster = FakeMonster(self.player.copy())
        self.combat.activate_shield(8.0)

        self.assertFalse(self.combat.take_contact_damage(self.player, [monster]))
        self.assertEqual(self.combat.hp, MAX_HP)

        self.combat.update(8.0)
        self.assertTrue(self.combat.take_contact_damage(self.player, [monster]))
        self.assertEqual(self.combat.hp, MAX_HP - 1)


if __name__ == "__main__":
    unittest.main()
