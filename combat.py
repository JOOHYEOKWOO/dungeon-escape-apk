from typing import Iterable, Protocol

import pygame


MAX_HP = 3
ATTACK_DAMAGE = 1
ATTACK_RANGE = 48
ATTACK_COOLDOWN = 0.35
HIT_COOLDOWN = 0.75
CONTACT_MONSTER_COOLDOWN = 1.0


class Monster(Protocol):
    rect: pygame.Rect
    hp: int
    contact_damage: int

    def take_damage(self, amount: int) -> None: ...

    def reset(self) -> None: ...


class CombatSystem:
    def __init__(self):
        self.max_hp = MAX_HP
        self.hp = MAX_HP
        self.world_scale = 1.0
        self.facing = pygame.Vector2(1, 0)
        self.attack_cooldown = 0.0
        self.hit_cooldown = 0.0
        self.shield_remaining = 0.0
        # 각 몬스터가 플레이어와 접촉한 뒤 다시 공격할 때까지의 개별 대기 시간.
        self.contact_cooldowns = {}

    @property
    def game_over(self):
        return self.hp <= 0

    def update(self, delta_time):
        self.attack_cooldown = max(0.0, self.attack_cooldown - delta_time)
        self.hit_cooldown = max(0.0, self.hit_cooldown - delta_time)
        self.shield_remaining = max(0.0, self.shield_remaining - delta_time)
        for monster in list(self.contact_cooldowns):
            remaining = self.contact_cooldowns[monster] - delta_time
            if remaining <= 0:
                del self.contact_cooldowns[monster]
            else:
                self.contact_cooldowns[monster] = remaining

    def heal(self, amount=1):
        previous_hp = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp > previous_hp

    def activate_shield(self, duration):
        self.shield_remaining = duration

    def face_direction(self, direction):
        if direction.length_squared() > 0:
            self.facing = direction.normalize()

    def set_world_scale(self, scale):
        self.world_scale = max(0.1, scale)

    def get_attack_rect(self, player_rect):
        attack_range = max(8, round(ATTACK_RANGE * self.world_scale))
        reach = player_rect.width / 2 + attack_range / 2
        center = pygame.Vector2(player_rect.center) + self.facing * reach
        return pygame.Rect(
            round(center.x - attack_range / 2),
            round(center.y - attack_range / 2),
            attack_range,
            attack_range,
        )

    def attack(self, player_rect, monsters: Iterable[Monster]):
        if self.game_over or self.attack_cooldown > 0:
            return False
        self.attack_cooldown = ATTACK_COOLDOWN
        attack_rect = self.get_attack_rect(player_rect)
        for monster in monsters:
            if monster.hp > 0 and attack_rect.colliderect(monster.rect):
                monster.take_damage(ATTACK_DAMAGE)
        return True

    def take_contact_damage(self, player_rect, monsters: Iterable[Monster]):
        if self.game_over or self.shield_remaining > 0:
            return False
        for monster in monsters:
            if monster.hp <= 0 or not player_rect.colliderect(monster.rect):
                continue
            if self.contact_cooldowns.get(monster, 0.0) > 0:
                continue
            damage = getattr(monster, "contact_damage", 1)
            self.hp = max(0, self.hp - damage)
            self.contact_cooldowns[monster] = CONTACT_MONSTER_COOLDOWN
            return True
        return False

    def take_area_damage(self, amount):
        if self.game_over or self.hit_cooldown > 0 or self.shield_remaining > 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.hit_cooldown = HIT_COOLDOWN
        return True

    def reset(self, monsters: Iterable[Monster] = ()):
        self.hp = self.max_hp
        self.facing.update(1, 0)
        self.attack_cooldown = 0.0
        self.hit_cooldown = 0.0
        self.shield_remaining = 0.0
        self.contact_cooldowns.clear()
        for monster in monsters:
            monster.reset()
