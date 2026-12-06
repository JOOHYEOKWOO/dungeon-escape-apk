import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pygame

import combat
import dungeon_map
from monsters import (
    ARCHER_ATTACK_COOLDOWN,
    CHARGER_RECOVERY_DURATION,
    CHARGER_WINDUP_DURATION,
    MELEE_AGGRO_RANGE,
    STATE_ATTACK,
    STATE_APPROACH,
    STATE_CHARGE,
    STATE_CHASE,
    STATE_IDLE,
    STATE_PATROL,
    STATE_RECOVERY,
    STATE_RETREAT,
    STATE_RETURN,
    STATE_WINDUP,
    Charger,
    EnemyProjectile,
    Goblin,
    Orc,
    SkeletonArcher,
    SkeletonMage,
)


class MonsterTests(unittest.TestCase):
    def test_monster_outline_and_shadow_render_without_changing_hitbox(self):
        monster = Goblin(pygame.Rect(40, 40, 24, 24))
        original_rect = monster.rect.copy()
        screen = pygame.Surface((100, 100))
        screen.fill((0, 0, 0))

        monster.draw(screen)

        self.assertEqual(monster.rect, original_rect)
        self.assertEqual(screen.get_at((38, 52))[:3], (25, 23, 31))
        self.assertNotEqual(screen.get_at((52, 67))[:3], (0, 0, 0))

    def test_goblin_is_fast_and_fragile(self):
        goblin = Goblin(pygame.Rect(10, 10, 40, 40))
        orc = Orc(pygame.Rect(60, 10, 40, 40))
        self.assertLess(goblin.max_hp, orc.max_hp)
        self.assertGreater(goblin.speed, orc.speed)

    def test_orc_contact_takes_two_hearts_and_same_orc_waits_one_second(self):
        system = combat.CombatSystem()
        player = pygame.Rect(100, 100, 26, 26)
        orc = Orc(player.copy())
        self.assertTrue(system.take_contact_damage(player, [orc]))
        self.assertEqual(system.hp, combat.MAX_HP - 2)
        self.assertFalse(system.take_contact_damage(player, [orc]))
        system.update(0.99)
        self.assertFalse(system.take_contact_damage(player, [orc]))
        system.update(0.02)
        self.assertTrue(system.take_contact_damage(player, [orc]))
        self.assertEqual(system.hp, combat.MAX_HP - 3)

    def test_a_second_monster_has_its_own_contact_cooldown(self):
        system = combat.CombatSystem()
        player = pygame.Rect(100, 100, 26, 26)
        first = Goblin(player.copy())
        second = Orc(player.copy())
        self.assertTrue(system.take_contact_damage(player, [first]))
        self.assertTrue(system.take_contact_damage(player, [first, second]))
        self.assertEqual(system.hp, combat.MAX_HP - 3)

    def test_monster_follows_path_around_a_wall(self):
        bounds = pygame.Rect(0, 0, 200, 200)
        walls = [
            pygame.Rect(column * 40, row * 40, 40, 40)
            for row in range(5)
            for column in range(5)
            if row in (0, 4) or column in (0, 4)
        ]
        walls.append(pygame.Rect(80, 80, 40, 40))
        monster = Goblin(pygame.Rect(50, 90, 20, 20))
        target = pygame.Rect(130, 90, 20, 20)
        for _ in range(240):
            monster.update(0.05, target, walls, bounds)
        self.assertNotEqual(monster.rect.center, (60, 100))
        self.assertFalse(any(monster.rect.colliderect(wall) for wall in walls))

    def test_goblin_does_not_move_through_player_collision_boundary(self):
        bounds = pygame.Rect(0, 0, 300, 200)
        goblin = Goblin(pygame.Rect(70, 90, 20, 20))
        player = pygame.Rect(110, 87, 26, 26)
        player_collision = player.inflate(-4, -4)

        goblin.update(
            0.3,
            player,
            [],
            bounds,
            other_monsters=[player_collision],
        )

        self.assertFalse(goblin.rect.colliderect(player_collision))
        self.assertTrue(goblin.rect.colliderect(player))

    def test_goblin_patrols_chases_slower_than_player_and_returns_to_spawn(self):
        bounds = pygame.Rect(0, 0, 500, 300)
        goblin = Goblin(pygame.Rect(90, 90, 20, 20))
        spawn = pygame.Vector2(goblin.spawn_center)
        distant_player = pygame.Rect(420, 220, 26, 26)
        goblin._state_timer = 0
        farthest_from_spawn = 0

        for _ in range(100):
            goblin.update(0.05, distant_player, [], bounds)
            farthest_from_spawn = max(
                farthest_from_spawn,
                goblin.position.distance_to(spawn),
            )

        self.assertGreater(farthest_from_spawn, 10)
        self.assertIn(goblin.state, (STATE_IDLE, STATE_PATROL))
        self.assertLess(goblin.speed, 190)

        nearby_player = pygame.Rect(180, 90, 26, 26)
        for _ in range(10):
            goblin.update(0.1, nearby_player, [], bounds)
        self.assertIn(goblin.state, (STATE_ATTACK, STATE_CHASE))
        self.assertGreater(goblin.position.x, spawn.x)

        goblin.update(0.1, distant_player, [], bounds)
        self.assertEqual(goblin.state, STATE_RETURN)
        for _ in range(100):
            goblin.update(0.05, distant_player, [], bounds)
            if goblin.state == STATE_IDLE:
                break
        self.assertLessEqual(goblin.position.distance_to(spawn), 5)

    def test_goblin_does_not_chase_through_an_unreachable_wall(self):
        bounds = pygame.Rect(0, 0, 200, 120)
        walls = [
            pygame.Rect(column * 40, row * 40, 40, 40)
            for row in range(3)
            for column in range(5)
            if row in (0, 2) or column in (0, 4) or column == 2
        ]
        goblin = Goblin(pygame.Rect(50, 50, 20, 20))
        player = pygame.Rect(130, 50, 26, 26)

        for _ in range(20):
            goblin.update(0.05, player, walls, bounds)

        self.assertNotEqual(goblin.state, STATE_CHASE)
        self.assertLess(goblin.rect.centerx, 80)

    def test_archer_retreats_fires_and_projectiles_stop_at_walls(self):
        bounds = pygame.Rect(0, 0, 400, 240)
        archer = SkeletonArcher(pygame.Rect(90, 100, 26, 26))
        close_player = pygame.Rect(130, 100, 26, 26)
        archer.update(0.2, close_player, [], bounds)
        self.assertEqual(archer.state, STATE_RETREAT)
        self.assertGreater(archer.position.distance_to(close_player.center), 40)

        player = pygame.Rect(240, 100, 26, 26)
        archer.attack_cooldown = 0
        archer.update(0.05, player, [], bounds)
        self.assertEqual(archer.state, STATE_ATTACK)
        shots = archer.drain_projectiles()
        self.assertEqual(len(shots), 1)
        self.assertAlmostEqual(shots[0].speed, 190)
        self.assertGreater(shots[0].direction.x, 0)
        self.assertEqual(archer.attack_cooldown, ARCHER_ATTACK_COOLDOWN)

        shot = EnemyProjectile((80, 120), (1, 0), speed=200)
        wall = pygame.Rect(100, 80, 20, 80)
        shot.update(0.5, [wall], bounds)
        self.assertFalse(shot.active)
        self.assertLess(shot.rect.left, wall.right)

    def test_archer_does_not_fire_through_walls(self):
        bounds = pygame.Rect(0, 0, 300, 200)
        archer = SkeletonArcher(pygame.Rect(70, 80, 26, 26))
        player = pygame.Rect(180, 80, 26, 26)
        walls = [
            pygame.Rect(column * 20, row * 20, 20, 20)
            for row in range(10)
            for column in range(15)
            if row in (0, 9) or column in (0, 14)
        ]
        walls.extend(
            pygame.Rect(120, row * 20, 20, 20)
            for row in range(1, 9)
            if row not in (5, 6, 7, 8)
        )

        archer.update(0.1, player, walls, bounds)

        self.assertEqual(archer.state, STATE_APPROACH)
        self.assertEqual(archer.drain_projectiles(), [])
        self.assertFalse(any(archer.rect.colliderect(wall) for wall in walls))

    def test_enemy_projectiles_respect_player_hit_cooldown(self):
        system = combat.CombatSystem()
        player = pygame.Rect(100, 100, 26, 26)
        first = EnemyProjectile(player.center, (1, 0))
        second = EnemyProjectile(player.center, (-1, 0))

        self.assertTrue(first.collides_with(player))
        self.assertTrue(system.take_area_damage(first.damage))
        self.assertFalse(system.take_area_damage(second.damage))
        self.assertEqual(system.hp, combat.MAX_HP - 1)

        system.update(combat.HIT_COOLDOWN)
        self.assertTrue(system.take_area_damage(second.damage))
        self.assertEqual(system.hp, combat.MAX_HP - 2)

    def test_monsters_do_not_overlap_when_chasing_the_same_player(self):
        bounds = pygame.Rect(0, 0, 300, 200)
        player = pygame.Rect(120, 90, 26, 26)
        monsters = [
            Goblin(pygame.Rect(90, 90, 24, 24)),
            Goblin(pygame.Rect(140, 90, 24, 24)),
        ]

        for _ in range(60):
            for monster in monsters:
                monster.update(0.05, player, [], bounds, 190, monsters)

        self.assertFalse(monsters[0].rect.colliderect(monsters[1].rect))

    def test_charger_winds_up_warns_charges_and_recovers(self):
        bounds = pygame.Rect(0, 0, 400, 240)
        charger = Charger(pygame.Rect(80, 100, 28, 28))
        player = pygame.Rect(180, 100, 26, 26)

        charger.update(0.1, player, [], bounds)
        self.assertEqual(charger.state, STATE_WINDUP)
        self.assertTrue(charger.telegraphing)
        charger.draw_telegraph(pygame.Surface(bounds.size), (3, 4))
        charger.update(CHARGER_WINDUP_DURATION, player, [], bounds)
        self.assertEqual(charger.state, STATE_CHARGE)

        initial_x = charger.position.x
        charger.update(0.2, player, [], bounds)
        self.assertGreater(charger.position.x, initial_x)
        for _ in range(20):
            charger.update(0.1, player, [], bounds)
            if charger.state == STATE_RECOVERY:
                break
        self.assertEqual(charger.state, STATE_RECOVERY)
        charger.update(CHARGER_RECOVERY_DURATION, player, [], bounds)
        self.assertEqual(charger.state, STATE_IDLE)

    def test_charger_telegraph_disappears_when_killed_during_windup(self):
        bounds = pygame.Rect(0, 0, 400, 240)
        charger = Charger(pygame.Rect(80, 100, 28, 28))
        player = pygame.Rect(180, 100, 26, 26)
        screen = pygame.Surface(bounds.size)
        screen.fill((0, 0, 0))

        charger.update(0.1, player, [], bounds)
        self.assertTrue(charger.telegraphing)
        charger.take_damage(charger.hp)

        self.assertFalse(charger.telegraphing)
        center_color = screen.get_at(charger.rect.center)
        charger.draw_telegraph(screen)
        self.assertEqual(screen.get_at(charger.rect.center), center_color)

    def test_mage_has_three_delayed_attack_zones_and_cooldown(self):
        mage = SkeletonMage(pygame.Rect(10, 10, 40, 40))
        player = pygame.Rect(300, 300, 26, 26)
        bounds = pygame.Rect(0, 0, 800, 600)
        self.assertFalse(mage.update(2.0, player, [], bounds))
        self.assertEqual(len(mage.attack_zones), 3)
        mage.draw_telegraph(pygame.Surface(bounds.size), (3, 4))
        self.assertFalse(mage.update(0.5, player, [], bounds))
        self.assertTrue(mage.update(0.5, player, [], bounds))
        self.assertFalse(mage.attack_zones)
        self.assertFalse(mage.update(1.98, player, [], bounds))
        self.assertEqual(len(mage.attack_zones), 0)
        self.assertFalse(mage.update(0.03, player, [], bounds))
        self.assertEqual(len(mage.attack_zones), 3)

    def test_all_stages_have_their_configured_monsters_and_separate_boss_stage(self):
        floor = pygame.Rect(0, 0, 728, 446)
        spawns = [dungeon_map.get_monster_spawns(floor, i)
                  for i in range(dungeon_map.get_stage_count())]
        self.assertEqual([kind for kind, _ in spawns[0]], ["goblin", "goblin"])
        self.assertCountEqual(
            [kind for kind, _ in spawns[1]],
            ["goblin", "skeleton_archer"],
        )
        self.assertCountEqual(
            [kind for kind, _ in spawns[2]],
            ["goblin", "skeleton_archer", "charger"],
        )
        self.assertFalse(
            any(kind == "skeleton_mage" for stage in spawns[:-1] for kind, _ in stage)
        )
        self.assertEqual([kind for kind, _ in spawns[-1]], ["skeleton_mage"])

    def test_stage_one_monsters_start_outside_player_aggro_range(self):
        room = pygame.Rect(36, 96, 728, 438)
        floor = room.inflate(-18, -18)
        start_rect, _ = dungeon_map.get_special_tiles(floor, 0)
        start = pygame.Vector2(start_rect.center)

        for kind, spawn_rect in dungeon_map.get_monster_spawns(floor, 0):
            with self.subTest(monster=kind, spawn=spawn_rect.center):
                distance = start.distance_to(spawn_rect.center)
                self.assertGreater(distance, MELEE_AGGRO_RANGE)


if __name__ == "__main__":
    unittest.main()
